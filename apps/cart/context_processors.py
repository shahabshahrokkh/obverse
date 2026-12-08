"""Context processor to make cart item count globally available in templates."""

from apps.cart.services import CartService


def cart(request):
    """Inject cart_items_count and cart into context."""
    # Don't run on admin or static URLs
    if request.path.startswith("/admin/") or request.path.startswith("/secret-admin/"):
        return {}

    try:
        current_cart = CartService.get_cart_for_request(request)
        return {
            "cart_items_count": current_cart.total_quantity,
            "cart_id": current_cart.id,
        }
    except Exception:
        return {
            "cart_items_count": 0,
            "cart_id": None,
        }
