"""
Cart views for OBVERSE (HTML pages + JSON APIs for interactive Bag Drawer).

All operations are scoped strictly to the user's or guest's cart to prevent IDOR.
"""

import json

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View

from apps.cart.services import CartService
from apps.products.models import ProductVariant
from apps.shipping.services import ShippingService


def _parse_payload(request) -> dict:
    """Parse JSON body or fallback to POST form data."""
    content_type = request.content_type or ""
    if "application/json" in content_type and request.body:
        try:
            data = json.loads(request.body.decode("utf-8"))
            if isinstance(data, dict):
                return data
        except (ValueError, UnicodeDecodeError):
            return {}
    return request.POST


def serialize_cart_summary(cart, user=None, summary=None) -> dict:
    """Serialize CartSummary using single-source image/crop metadata and shipping preview."""
    if summary is None:
        summary = CartService.get_cart_summary(cart, user=user)

    items_data = [
        {
            "item_id": item.item_id,
            "variant_id": item.variant_id,
            "product_id": None,
            "product_slug": item.product_slug,
            "product_title": item.product_title,
            "variant_name": item.variant_name,
            "color_name": item.color_name,
            "size": item.size,
            "collab": item.collab,
            "sku": item.sku,
            "quantity": item.quantity,
            "unit_price": item.unit_price,
            "line_total": item.line_total,
            "retail_unit_price": item.retail_unit_price,
            "in_stock": item.in_stock,
            "available_stock": item.available_stock,
            "image_url": item.image_url,
            "crop": {
                "x": item.crop_x,
                "y": item.crop_y,
                "z": item.crop_zoom,
                "is_look": item.is_look_crop,
            },
        }
        for item in summary.items
    ]

    # Calculate shipping preview using the same ShippingService rule as CheckoutView
    shipping_est = ShippingService.estimate_default_shipping(
        subtotal=summary.subtotal,
        is_empty=summary.is_empty,
    )
    shipping_cost = shipping_est["shipping_cost"]
    base_shipping_cost = shipping_est["base_shipping_cost"]
    free_over_amount = shipping_est["free_over_amount"]

    return {
        "cart_id": summary.cart_id,
        "items": items_data,
        "total_items_count": summary.total_items_count,
        "total_quantity": summary.total_quantity,
        "subtotal": summary.subtotal,
        "total_retail": summary.total_retail,
        "total_discount": summary.total_discount,
        "shipping_cost": shipping_cost,
        "base_shipping_cost": base_shipping_cost,
        "free_over_amount": free_over_amount,
        "has_shipping_method": shipping_est["method"] is not None,
        "total": summary.subtotal + shipping_cost,
        "has_stock_issues": summary.has_stock_issues,
        "is_empty": summary.is_empty,
    }


class CartDetailView(View):
    """Display shopping cart contents and totals."""

    template_name = "cart/cart_detail.html"

    def get(self, request):
        cart = CartService.get_cart_for_request(request)
        summary = CartService.get_cart_summary(cart, user=request.user)
        cart_data = serialize_cart_summary(cart, user=request.user, summary=summary)

        context = {
            "cart": cart,
            "summary": summary,
            "cart_data": cart_data,
        }
        return render(request, self.template_name, context)


class AddToCartView(View):
    """Add a variant to the cart with specified quantity."""

    def post(self, request):
        variant_id = request.POST.get("variant_id")
        try:
            quantity = int(request.POST.get("quantity", 1))
        except (ValueError, TypeError):
            quantity = 1

        if not variant_id:
            messages.error(request, "تنوع کالا مشخص نشده است.")
            return redirect("cart:detail")

        variant = get_object_or_404(ProductVariant, pk=variant_id, is_active=True)
        cart = CartService.get_cart_for_request(request)

        try:
            CartService.add_item(cart=cart, variant=variant, quantity=quantity)
            messages.success(
                request,
                f"«{variant.product.title} ({variant.name})» به سبد خرید شما اضافه شد.",
            )
        except ValidationError as err:
            msg = err.message if hasattr(err, "message") else str(err)
            messages.error(request, msg)

        next_url = request.POST.get("next") or request.META.get("HTTP_REFERER")
        if next_url and next_url.startswith("/"):
            return redirect(next_url)
        return redirect("cart:detail")


class UpdateCartItemView(View):
    """Update item quantity in cart."""

    def post(self, request, item_id):
        try:
            quantity = int(request.POST.get("quantity", 1))
        except (ValueError, TypeError):
            quantity = 1

        cart = CartService.get_cart_for_request(request)

        try:
            CartService.update_item_quantity(cart=cart, item_id=item_id, quantity=quantity)
            if quantity <= 0:
                messages.info(request, "کالا از سبد خرید حذف شد.")
            else:
                messages.success(request, "تعداد کالا در سبد بروزرسانی شد.")
        except ValidationError as err:
            msg = err.message if hasattr(err, "message") else str(err)
            messages.error(request, msg)

        return redirect("cart:detail")


class RemoveCartItemView(View):
    """Remove a single item from the cart."""

    def post(self, request, item_id):
        cart = CartService.get_cart_for_request(request)

        try:
            CartService.remove_item(cart=cart, item_id=item_id)
            messages.info(request, "کالا از سبد خرید حذف شد.")
        except ValidationError as err:
            msg = err.message if hasattr(err, "message") else str(err)
            messages.error(request, msg)

        return redirect("cart:detail")


class ClearCartView(View):
    """Clear all items from the cart."""

    def post(self, request):
        cart = CartService.get_cart_for_request(request)
        CartService.clear_cart(cart=cart)
        messages.info(request, "سبد خرید خالی شد.")
        return redirect("cart:detail")


# ─── JSON APIs for OBVERSE Bag Drawer ──────────────────────────────────────


class CartApiSummaryView(View):
    """Return current cart summary as JSON."""

    def get(self, request):
        cart = CartService.get_cart_for_request(request)
        data = serialize_cart_summary(cart, user=request.user)
        return JsonResponse({"ok": True, "cart": data})


class CartApiAddView(View):
    """Add a variant to cart and return updated JSON summary."""

    def post(self, request):
        payload = _parse_payload(request)
        variant_id = payload.get("variant_id")
        try:
            quantity = int(payload.get("quantity", 1))
        except (ValueError, TypeError):
            quantity = 1

        if not variant_id:
            return JsonResponse(
                {"ok": False, "error": "تنوع کالا مشخص نشده است."},
                status=400,
            )

        variant = ProductVariant.objects.filter(pk=variant_id, is_active=True).first()
        if not variant:
            return JsonResponse(
                {"ok": False, "error": "تنوع کالا یافت نشد یا غیرفعال است."},
                status=404,
            )

        cart = CartService.get_cart_for_request(request)
        try:
            item = CartService.add_item(cart=cart, variant=variant, quantity=quantity)
        except ValidationError as err:
            msg = err.message if hasattr(err, "message") else str(err)
            return JsonResponse({"ok": False, "error": msg}, status=400)

        data = serialize_cart_summary(cart, user=request.user)
        return JsonResponse(
            {
                "ok": True,
                "added_item_id": item.id,
                "message": f"{variant.product.title} ({variant.display_label}) اضافه شد.",
                "cart": data,
            }
        )


class CartApiUpdateView(View):
    """Update item quantity via JSON and return updated summary."""

    def post(self, request, item_id):
        payload = _parse_payload(request)
        try:
            quantity = int(payload.get("quantity", 1))
        except (ValueError, TypeError):
            return JsonResponse(
                {"ok": False, "error": "تعداد نامعتبر است."},
                status=400,
            )

        cart = CartService.get_cart_for_request(request)
        try:
            CartService.update_item_quantity(cart=cart, item_id=item_id, quantity=quantity)
        except ValidationError as err:
            msg = err.message if hasattr(err, "message") else str(err)
            status_code = 404 if err.code == "item_not_found" else 400
            return JsonResponse({"ok": False, "error": msg}, status=status_code)

        data = serialize_cart_summary(cart, user=request.user)
        return JsonResponse({"ok": True, "cart": data})


class CartApiRemoveView(View):
    """Remove an item via JSON and return updated summary."""

    def post(self, request, item_id):
        cart = CartService.get_cart_for_request(request)
        try:
            CartService.remove_item(cart=cart, item_id=item_id)
        except ValidationError as err:
            msg = err.message if hasattr(err, "message") else str(err)
            return JsonResponse({"ok": False, "error": msg}, status=404)

        data = serialize_cart_summary(cart, user=request.user)
        return JsonResponse({"ok": True, "cart": data})
