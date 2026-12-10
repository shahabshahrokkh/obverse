"""
Orders domain services (Section 7-6).

- State machine with explicit transition table
- OrderService.create_from_cart: Atomic order creation with stock reservation
- OrderService.expire_order: Idempotent expiration with stock release
- OrderService.transition: Validated status transition
"""

import logging
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone

from apps.accounts.models import CustomerGroupConfig
from apps.cart.models import CartStatus
from apps.orders.models import (
    TERMINAL_STATUSES,
    Order,
    OrderLine,
    OrderStatus,
    StockMovement,
    StockMovementReason,
)
from apps.pricing.services import PricingService
from apps.shipping.services import ShippingService

logger = logging.getLogger(__name__)

# ── Reservation duration ─────────────────────────────────────────────────
RESERVATION_MINUTES = 30


# ── State Machine ────────────────────────────────────────────────────────
ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    OrderStatus.PENDING_PAYMENT: frozenset(
        {
            OrderStatus.PAID,
            OrderStatus.EXPIRED,
            OrderStatus.CANCELLED,
            OrderStatus.PAYMENT_REVIEW,
        }
    ),
    OrderStatus.PAID: frozenset(
        {
            OrderStatus.PROCESSING,
            OrderStatus.CANCELLED,
        }
    ),
    OrderStatus.PROCESSING: frozenset(
        {
            OrderStatus.SHIPPED,
            OrderStatus.CANCELLED,
        }
    ),
    OrderStatus.SHIPPED: frozenset(
        {
            OrderStatus.DELIVERED,
        }
    ),
    OrderStatus.EXPIRED: frozenset(
        {
            OrderStatus.PAYMENT_REVIEW,
        }
    ),
    OrderStatus.PAYMENT_REVIEW: frozenset(
        {
            OrderStatus.PROCESSING,
            OrderStatus.CANCELLED,
        }
    ),
    # Terminal states: no transitions allowed
    OrderStatus.DELIVERED: frozenset(),
    OrderStatus.CANCELLED: frozenset(),
}


class OrderService:
    """Service handling all order business logic."""

    @classmethod
    def can_transition(cls, from_status: str, to_status: str) -> bool:
        """Check if a status transition is allowed."""
        allowed = ALLOWED_TRANSITIONS.get(from_status, frozenset())
        return to_status in allowed

    @classmethod
    def transition(
        cls,
        order: Order,
        new_status: str,
        *,
        admin_notes: str = "",
        release_paid_stock: bool = False,
    ) -> Order:
        """
        Transition an order to a new status atomically.

        Reserved stock is released idempotently via ``release_order_stock`` when
        transitioning from ``PENDING_PAYMENT`` to ``CANCELLED``/``EXPIRED``,
        or from ``PAID`` to ``CANCELLED`` when ``release_paid_stock=True`` (admin).
        Orders in ``PROCESSING`` or later never auto-release stock.

        Raises:
            ValidationError: If the transition is not allowed.
        """
        with transaction.atomic():
            locked = Order.objects.select_for_update().get(pk=order.pk)

            if locked.status in TERMINAL_STATUSES:
                raise ValidationError(
                    f"سفارش در وضعیت نهایی «{locked.get_status_display()}» قرار دارد"
                    " و قابل تغییر نیست.",
                    code="terminal_status",
                )

            if not cls.can_transition(locked.status, new_status):
                raise ValidationError(
                    f"انتقال از «{locked.get_status_display()}»"
                    f" به «{OrderStatus(new_status).label}» مجاز نیست.",
                    code="invalid_transition",
                )

            should_release = (
                locked.status == OrderStatus.PENDING_PAYMENT
                and new_status in (OrderStatus.CANCELLED, OrderStatus.EXPIRED)
            ) or (
                release_paid_stock
                and locked.status == OrderStatus.PAID
                and new_status == OrderStatus.CANCELLED
            )
            if should_release:
                reason_word = "لغو" if new_status == OrderStatus.CANCELLED else "انقضای"
                cls.release_order_stock(
                    locked,
                    note=f"آزادسازی {reason_word} سفارش {locked.order_number}",
                )

            locked.status = new_status
            update_fields = ["status", "updated_at"]

            if admin_notes:
                locked.admin_notes = (
                    f"{locked.admin_notes}\n{admin_notes}".strip()
                    if locked.admin_notes
                    else admin_notes
                )
                update_fields.append("admin_notes")

            locked.save(update_fields=update_fields)
            order.status = locked.status
            order.admin_notes = locked.admin_notes
            order.updated_at = locked.updated_at

            logger.info(
                "Order %s transitioned to %s",
                locked.order_number,
                new_status,
            )
            return order

    @classmethod
    def create_from_cart(
        cls,
        *,
        cart,
        user,
        address,
        shipping_method,
        checkout_token: str,
    ) -> Order:
        """
        Create an order from a cart. All in a single atomic transaction.

        Steps (per Section 7-6):
        1. Lock cart (select_for_update), reject empty/non-open.
        2. Check for existing order with same checkout_token (idempotency).
        3. Lock variant rows in ID order (deadlock prevention).
        4. Check stock, deduct with F(), create StockMovement.
        5. Recalculate prices server-side via PricingService.
        6. Check min_order_amount (D9).
        7. Calculate shipping cost.
        8. Create Order + OrderLines, set reserved_until.
        9. Mark cart as ordered.

        Args:
            cart: Cart instance.
            user: Authenticated User instance.
            address: Address instance (used for snapshot).
            shipping_method: ShippingMethod instance.
            checkout_token: Unique idempotency token.

        Returns:
            Order: The created (or existing, if token reused) order.

        Raises:
            ValidationError: On empty cart, insufficient stock, or min amount.
        """
        with transaction.atomic():
            # ── Step 1: Idempotency check (must run BEFORE cart_not_open) ──
            if checkout_token:
                existing_order = Order.objects.filter(
                    checkout_token=checkout_token,
                    user=user,
                ).first()
                if existing_order:
                    return existing_order

            # ── Step 2: Lock cart ─────────────────────────────────
            locked_cart = type(cart).objects.select_for_update().get(pk=cart.pk)

            if locked_cart.status != CartStatus.OPEN:
                raise ValidationError(
                    "این سبد خرید قبلاً ثبت سفارش شده یا رها شده است.",
                    code="cart_not_open",
                )

            # ── Step 3: Load cart items and lock variants ─────────
            cart_items = list(
                locked_cart.items.select_related(
                    "variant__product",
                ).order_by("variant__id")
            )

            if not cart_items:
                raise ValidationError(
                    "سبد خرید خالی است.",
                    code="empty_cart",
                )

            # Lock variants in consistent ID order to prevent deadlock
            variant_ids = [item.variant_id for item in cart_items]
            from apps.products.models import ProductVariant

            locked_variants = {
                v.id: v
                for v in ProductVariant.objects.select_for_update()
                .filter(id__in=variant_ids)
                .order_by("id")
            }

            # ── Step 4 & 5: Stock check, price calc, deduct ─────
            order_lines_data = []
            subtotal = 0

            for item in cart_items:
                variant = locked_variants[item.variant_id]

                # Active / published check
                if (
                    not variant.is_active
                    or not variant.product.is_active
                    or not variant.product.is_published
                ):
                    raise ValidationError(
                        f"کالای «{variant.product.title} — {variant.name}» "
                        "در حال حاضر قابل سفارش نیست.",
                        code="inactive_product",
                    )

                # Stock check
                if variant.stock < item.quantity:
                    raise ValidationError(
                        f"موجودی «{variant.product.title} — {variant.name}»"
                        f" کافی نیست (موجودی: {variant.stock}، درخواست: {item.quantity}).",
                        code="insufficient_stock",
                    )

                # Price calculation (server-side, D3)
                price_result = PricingService.get_unit_price(
                    variant=variant,
                    user=user,
                    quantity=item.quantity,
                )
                line_total = price_result.unit_price * item.quantity
                subtotal += line_total

                order_lines_data.append(
                    {
                        "variant": variant,
                        "product_title_snapshot": variant.product.title,
                        "variant_name_snapshot": variant.name,
                        "sku_snapshot": variant.sku,
                        "color_snapshot": variant.color_code,
                        "color_name_snapshot": variant.color_name,
                        "size_snapshot": variant.size,
                        "quantity": item.quantity,
                        "unit_price": price_result.unit_price,
                        "price_source": price_result.source,
                        "line_total": line_total,
                    }
                )

                # Deduct stock with F()
                ProductVariant.objects.filter(pk=variant.pk).update(
                    stock=F("stock") - item.quantity,
                )

            # ── Step 6: Min order amount check (D9) ──────────────
            min_amount = cls._get_min_order_amount(user.customer_group)
            if min_amount > 0 and subtotal < min_amount:
                raise ValidationError(
                    f"حداقل مبلغ سفارش برای گروه شما {min_amount:,} تومان است"
                    f" (مبلغ فعلی: {subtotal:,} تومان).",
                    code="below_min_order_amount",
                )

            # ── Step 7: Shipping cost ────────────────────────────
            shipping_cost = ShippingService.calculate_shipping_cost(
                shipping_method,
                subtotal,
            )
            total = subtotal + shipping_cost

            # ── Step 8: Create Order ─────────────────────────────
            now = timezone.now()
            order = Order.objects.create(
                checkout_token=checkout_token,
                user=user,
                status=OrderStatus.PENDING_PAYMENT,
                # Address snapshot
                recipient_name=address.recipient_name,
                recipient_phone=address.recipient_phone,
                province_name=address.province.name,
                city_name=address.city.name,
                postal_code=address.postal_code,
                address_line=address.address_line,
                # Financials
                subtotal=subtotal,
                shipping_cost=shipping_cost,
                total=total,
                shipping_method_code=shipping_method.code,
                shipping_method_name=shipping_method.name,
                # Reservation
                reserved_until=now + timedelta(minutes=RESERVATION_MINUTES),
            )

            # Create OrderLines and StockMovements
            for line_data in order_lines_data:
                variant = line_data.pop("variant")
                OrderLine.objects.create(
                    order=order,
                    variant=variant,
                    **line_data,
                )

                StockMovement.objects.create(
                    variant=variant,
                    delta=-line_data["quantity"],
                    reason=StockMovementReason.RESERVE,
                    order=order,
                    note=f"رزرو سفارش {order.order_number}",
                )

            # ── Step 9: Mark cart as ordered ──────────────────────
            locked_cart.status = CartStatus.ORDERED
            locked_cart.save(update_fields=["status", "updated_at"])

            logger.info(
                "Order %s created from cart %s for user %s (total: %s T)",
                order.order_number,
                locked_cart.pk,
                user.phone_number,
                total,
            )

            return order

    @classmethod
    def release_order_stock(cls, locked_order: Order, *, note: str) -> int:
        """
        Idempotently release reserved stock for all lines of an order.

        Caller MUST run inside an active ``transaction.atomic()`` block with
        ``locked_order`` fetched via ``select_for_update()``.
        Returns the number of lines whose stock was released.
        """
        from apps.products.models import ProductVariant

        lines = list(locked_order.lines.select_related("variant").order_by("variant_id"))
        if not lines:
            return 0

        # Lock variants in consistent ID order to prevent deadlocks
        variant_ids = [line.variant_id for line in lines]
        list(ProductVariant.objects.select_for_update().filter(id__in=variant_ids).order_by("id"))

        released = 0
        for line in lines:
            try:
                with transaction.atomic():
                    StockMovement.objects.create(
                        variant=line.variant,
                        delta=line.quantity,
                        reason=StockMovementReason.RELEASE,
                        order=locked_order,
                        note=note,
                    )
                    ProductVariant.objects.filter(
                        pk=line.variant_id,
                    ).update(stock=F("stock") + line.quantity)
                released += 1
            except IntegrityError:
                # UniqueConstraint: already released — idempotent skip
                logger.warning(
                    "StockMovement release already exists for order=%s variant=%s — skipping.",
                    locked_order.order_number,
                    line.variant_id,
                )
        return released

    @classmethod
    def expire_order(cls, order: Order) -> bool:
        """
        Expire a single unpaid order and release reserved stock.

        Idempotent: if already expired, returns False.
        Uses StockMovement UniqueConstraint to prevent double release.

        Args:
            order: Order instance (will be re-fetched with select_for_update).

        Returns:
            bool: True if the order was expired, False if already expired/terminal.
        """
        with transaction.atomic():
            locked = Order.objects.select_for_update().get(pk=order.pk)

            if locked.status in TERMINAL_STATUSES:
                return False

            if locked.status != OrderStatus.PENDING_PAYMENT:
                return False

            cls.release_order_stock(
                locked,
                note=f"آزادسازی انقضای سفارش {locked.order_number}",
            )

            locked.status = OrderStatus.EXPIRED
            locked.save(update_fields=["status", "updated_at"])

            logger.info("Order %s expired.", locked.order_number)
            return True

    @classmethod
    def _get_min_order_amount(cls, customer_group: str) -> int:
        """Get the minimum order amount for a customer group (D9)."""
        try:
            config = CustomerGroupConfig.objects.get(group=customer_group)
            return config.min_order_amount
        except CustomerGroupConfig.DoesNotExist:
            return 0
