"""
Cart domain services (Section 7-4).

- Shopping cart operations (get_or_create, add, update, remove, clear)
- Strict IDOR prevention: all operations are scoped to the cart owner
- Dynamic pricing via PricingService (prices are NEVER stored on CartItem)
- Guest cart merge into authenticated user cart upon login
- Display stock availability validation
"""

import logging
from dataclasses import dataclass

from django.contrib import messages
from django.contrib.messages.api import MessageFailure
from django.core.exceptions import ValidationError
from django.db import transaction

from apps.cart.models import Cart, CartItem, CartStatus
from apps.pricing.services import PricingService
from apps.products.services import build_product_image_maps

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CartItemSummary:
    """Summary of a single cart item with dynamically calculated price."""

    item_id: int
    variant_id: int
    product_title: str
    variant_name: str
    sku: str
    quantity: int
    unit_price: int
    price_source: str
    line_total: int
    retail_unit_price: int
    retail_line_total: int
    line_discount: int
    in_stock: bool
    available_stock: int
    product_slug: str = ""
    product_code: str = ""
    color_name: str = ""
    size: str = ""
    collab: str = ""
    image_url: str = ""
    crop_x: float = 0.5
    crop_y: float = 0.5
    crop_zoom: float = 1.0
    crop_width_pct: float = 100.0
    crop_tx_pct: float = -50.0
    crop_ty_pct: float = -50.0
    is_look_crop: bool = False


@dataclass(frozen=True)
class CartSummary:
    """Aggregated cart summary."""

    cart_id: int
    items: list[CartItemSummary]
    total_items_count: int
    total_quantity: int
    subtotal: int
    total_retail: int
    total_discount: int
    has_stock_issues: bool
    is_empty: bool


class CartService:
    """Service handling all shopping cart business logic."""

    @classmethod
    def get_or_create_cart(
        cls,
        user=None,
        session_key: str | None = None,
    ) -> Cart:
        """
        Get or create an active (open) cart for a user or guest session.

        Raises:
            ValueError: If neither authenticated user nor session_key is provided.
        """
        if user and user.is_authenticated:
            cart, _ = Cart.objects.get_or_create(
                user=user,
                status=CartStatus.OPEN,
                defaults={"session_key": session_key},
            )
            return cart

        if not session_key:
            raise ValueError("شناسه کاربر یا سشن مهمان الزامی است.")

        cart, _ = Cart.objects.get_or_create(
            session_key=session_key,
            status=CartStatus.OPEN,
            defaults={"user": None},
        )
        return cart

    @classmethod
    def get_cart_for_request(cls, request) -> Cart:
        """
        Convenience method to retrieve or initialize the cart for an HttpRequest.

        Ensures session is created for guest users and handles cart retrieval.
        """
        user = getattr(request, "user", None)
        if user and user.is_authenticated:
            user_cart = cls.get_or_create_cart(user=user)
            # If there was a guest cart in the session before logging in, merge it
            guest_cart_id = request.session.get("cart_id")
            if guest_cart_id:
                guest_cart = Cart.objects.filter(
                    id=guest_cart_id,
                    status=CartStatus.OPEN,
                    user__isnull=True,
                ).first()
                if guest_cart and guest_cart.id != user_cart.id:
                    cls.merge_carts(guest_cart, user_cart)
                    request.session.pop("cart_id", None)
                    request.session.pop("guest_session_key", None)
                    for msg in getattr(user_cart, "_merge_warnings", []):
                        try:
                            messages.warning(request, msg)
                        except MessageFailure:
                            break
            return user_cart

        if not request.session.session_key:
            request.session.save()
        cart = cls.get_or_create_cart(session_key=request.session.session_key)
        request.session["cart_id"] = cart.id
        request.session["guest_session_key"] = request.session.session_key
        return cart

    @classmethod
    def add_item(
        cls,
        cart: Cart,
        variant,
        quantity: int = 1,
        check_stock: bool = True,
    ) -> CartItem:
        """
        Add a variant to the cart or increase its quantity if already present.

        Args:
            cart: The Cart instance.
            variant: ProductVariant instance.
            quantity: Number of units to add (must be >= 1).
            check_stock: Whether to validate display stock availability.
        """
        if quantity < 1:
            raise ValidationError(
                "تعداد باید حداقل ۱ باشد.",
                code="invalid_quantity",
            )

        if (
            not variant.is_active
            or not variant.product.is_active
            or not variant.product.is_published
        ):
            raise ValidationError(
                "این کالا در حال حاضر غیرفعال است.",
                code="inactive_product",
            )

        with transaction.atomic():
            item = CartItem.objects.filter(cart=cart, variant=variant).first()
            if item:
                new_quantity = item.quantity + quantity
                if check_stock and variant.stock < new_quantity:
                    raise ValidationError(
                        f"موجودی کافی نیست (موجودی انبار: {variant.stock} عدد).",
                        code="insufficient_stock",
                    )
                item.quantity = new_quantity
                item.save(update_fields=["quantity", "updated_at"])
                return item

            if check_stock and variant.stock < quantity:
                raise ValidationError(
                    f"موجودی کافی نیست (موجودی انبار: {variant.stock} عدد).",
                    code="insufficient_stock",
                )

            item = CartItem.objects.create(
                cart=cart,
                variant=variant,
                quantity=quantity,
            )
            return item

    @classmethod
    def update_item_quantity(
        cls,
        cart: Cart,
        item_id: int,
        quantity: int,
        check_stock: bool = True,
    ) -> CartItem | None:
        """
        Update the quantity of a cart item.

        If quantity is 0 or negative, the item is removed.
        Guarantees IDOR prevention by filtering on cart=cart.
        """
        item = CartItem.objects.filter(cart=cart, id=item_id).select_related("variant").first()
        if not item:
            raise ValidationError(
                "آیتم مورد نظر در این سبد خرید یافت نشد.",
                code="item_not_found",
            )

        if quantity <= 0:
            item.delete()
            return None

        if check_stock and item.variant.stock < quantity:
            raise ValidationError(
                f"موجودی کافی نیست (موجودی انبار: {item.variant.stock} عدد).",
                code="insufficient_stock",
            )

        item.quantity = quantity
        item.save(update_fields=["quantity", "updated_at"])
        return item

    @classmethod
    def remove_item(cls, cart: Cart, item_id: int) -> bool:
        """
        Remove an item from the cart.

        Guarantees IDOR prevention by scoping to cart=cart.
        """
        item = CartItem.objects.filter(cart=cart, id=item_id).first()
        if not item:
            raise ValidationError(
                "آیتم مورد نظر در این سبد خرید یافت نشد.",
                code="item_not_found",
            )
        item.delete()
        return True

    @classmethod
    def clear_cart(cls, cart: Cart) -> int:
        """Remove all items from the cart."""
        count, _ = cart.items.all().delete()
        return count

    @classmethod
    def merge_carts(cls, guest_cart: Cart, user_cart: Cart) -> Cart:
        """
        Merge all items from a guest cart into a user's authenticated cart.

        If a variant exists in both, quantities are summed and capped at available
        stock (recording clear Persian warnings on ``user_cart._merge_warnings``).
        The guest cart is then marked as ABANDONED.
        """
        if guest_cart.id == user_cart.id:
            user_cart._merge_warnings = []
            return user_cart

        warnings: list[str] = []
        with transaction.atomic():
            guest_items = guest_cart.items.select_related("variant__product").all()
            for guest_item in guest_items:
                variant = guest_item.variant
                available_stock = max(0, int(variant.stock or 0))
                user_item = CartItem.objects.filter(
                    cart=user_cart,
                    variant=variant,
                ).first()

                existing_qty = user_item.quantity if user_item else 0
                desired_qty = existing_qty + guest_item.quantity

                if available_stock <= 0:
                    if user_item:
                        user_item.delete()
                    guest_item.delete()
                    warnings.append(
                        f"کالای «{variant.product.title} ({variant.display_label})» "
                        "به دلیل اتمام موجودی از سبد خرید حذف شد."
                    )
                    continue

                if desired_qty > available_stock:
                    final_qty = available_stock
                    warnings.append(
                        f"تعداد «{variant.product.title} ({variant.display_label})» "
                        "هنگام ادغام سبد به دلیل محدودیت موجودی انبار "
                        f"از {desired_qty} به {final_qty} عدد کاهش یافت."
                    )
                else:
                    final_qty = desired_qty

                if user_item:
                    user_item.quantity = final_qty
                    user_item.save(update_fields=["quantity", "updated_at"])
                    guest_item.delete()
                else:
                    guest_item.cart = user_cart
                    guest_item.quantity = final_qty
                    guest_item.save(update_fields=["cart", "quantity", "updated_at"])

            guest_cart.status = CartStatus.ABANDONED
            guest_cart.save(update_fields=["status", "updated_at"])

        user_cart._merge_warnings = warnings
        return user_cart

    @classmethod
    def get_cart_summary(cls, cart: Cart, user=None) -> CartSummary:
        """
        Compute full pricing and stock summary for a cart.

        Prices are calculated dynamically via PricingService using user or cart.user.
        """
        effective_user = user or cart.user
        items = (
            cart.items.select_related("variant__product__brand_collab")
            .prefetch_related("variant__product__images", "variant__product__look_hotspots__look")
            .order_by("created_at")
            .all()
        )

        item_summaries = []
        subtotal = 0
        total_retail = 0
        total_quantity = 0
        has_stock_issues = False

        for item in items:
            variant = item.variant
            qty = item.quantity
            total_quantity += qty

            price_result = PricingService.get_unit_price(
                variant=variant,
                user=effective_user,
                quantity=qty,
            )

            unit_price = price_result.unit_price
            price_source = price_result.source
            line_total = unit_price * qty
            retail_unit_price = variant.effective_price
            retail_line_total = retail_unit_price * qty
            line_discount = max(0, retail_line_total - line_total)

            in_stock = variant.stock >= qty
            if not in_stock:
                has_stock_issues = True

            subtotal += line_total
            total_retail += retail_line_total

            product = variant.product
            image_url = ""
            crop_x = 0.5
            crop_y = 0.5
            crop_zoom = 1.0
            crop_width_pct = 100.0
            crop_tx_pct = -50.0
            crop_ty_pct = -50.0
            is_look_crop = False

            uploaded_imgs = list(product.images.all())
            variant_image_map, color_image_map, fallback_img_url, has_general_img = (
                build_product_image_maps(uploaded_imgs)
            )
            explicit_img_url = variant_image_map.get(variant.id) or color_image_map.get(
                (variant.color_name or "").strip(), ""
            )

            if explicit_img_url:
                image_url = explicit_img_url
            elif has_general_img:
                image_url = fallback_img_url
            else:
                hs = next(
                    (h for h in product.look_hotspots.all() if h.look and h.look.is_active),
                    None,
                )
                if hs:
                    image_url = hs.look.resolved_image_url
                    crop_x = hs.x
                    crop_y = hs.y
                    crop_zoom = hs.crop_zoom
                    crop_width_pct = round(hs.crop_zoom * 85, 1)
                    crop_tx_pct = round(-hs.x * 100, 2)
                    crop_ty_pct = round(-hs.y * 100, 2)
                    is_look_crop = True
                elif fallback_img_url:
                    image_url = fallback_img_url

            collab_name = ""
            if product.brand_collab:
                collab_name = product.brand_collab.name_en or product.brand_collab.name

            item_summaries.append(
                CartItemSummary(
                    item_id=item.id,
                    variant_id=variant.id,
                    product_title=product.title,
                    variant_name=variant.name,
                    sku=variant.sku,
                    quantity=qty,
                    unit_price=unit_price,
                    price_source=price_source,
                    line_total=line_total,
                    retail_unit_price=retail_unit_price,
                    retail_line_total=retail_line_total,
                    line_discount=line_discount,
                    in_stock=in_stock,
                    available_stock=variant.stock,
                    product_slug=product.slug,
                    product_code=product.code,
                    color_name=variant.color_name,
                    size=variant.size,
                    collab=collab_name,
                    image_url=image_url,
                    crop_x=crop_x,
                    crop_y=crop_y,
                    crop_zoom=crop_zoom,
                    crop_width_pct=crop_width_pct,
                    crop_tx_pct=crop_tx_pct,
                    crop_ty_pct=crop_ty_pct,
                    is_look_crop=is_look_crop,
                )
            )

        total_discount = max(0, total_retail - subtotal)

        return CartSummary(
            cart_id=cart.id,
            items=item_summaries,
            total_items_count=len(item_summaries),
            total_quantity=total_quantity,
            subtotal=subtotal,
            total_retail=total_retail,
            total_discount=total_discount,
            has_stock_issues=has_stock_issues,
            is_empty=len(item_summaries) == 0,
        )
