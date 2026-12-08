"""
Cart views for Mojanebi (Section 7-4, Section 12).

All operations are scoped strictly to the user's or guest's cart to prevent IDOR.
"""

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View

from apps.cart.services import CartService
from apps.products.models import ProductVariant


class CartDetailView(View):
    """Display shopping cart contents and totals."""

    template_name = "cart/cart_detail.html"

    def get(self, request):
        cart = CartService.get_cart_for_request(request)
        summary = CartService.get_cart_summary(cart, user=request.user)

        context = {
            "cart": cart,
            "summary": summary,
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
