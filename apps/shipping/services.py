"""
Shipping domain services (Section 7-5).

- Retrieve active shipping methods
- Calculate effective shipping cost for a given subtotal
"""

from apps.shipping.models import ShippingMethod


class ShippingService:
    """Service handling shipping method queries and cost calculation."""

    @classmethod
    def get_available_methods(cls) -> list[ShippingMethod]:
        """
        Return all active shipping methods, ordered by display_order then name.

        Returns:
            list[ShippingMethod]: Active methods in display order.
        """
        return list(
            ShippingMethod.objects.filter(is_active=True).order_by(
                "display_order",
                "name",
            )
        )

    @classmethod
    def calculate_shipping_cost(cls, method: ShippingMethod, subtotal: int) -> int:
        """
        Calculate the effective shipping cost for a given method and subtotal.

        Uses the method's `free_over_amount` logic (D7):
        - If subtotal >= free_over_amount, cost is 0.
        - Otherwise, cost is the method's base cost.

        Args:
            method: A ShippingMethod instance.
            subtotal: Cart subtotal in Toman (server-calculated).

        Returns:
            int: Effective shipping cost in Toman.

        Raises:
            ValueError: If method is not active.
        """
        if not method.is_active:
            raise ValueError("روش ارسال غیرفعال است.")
        return method.get_cost_for_subtotal(subtotal)

    @classmethod
    def estimate_default_shipping(cls, subtotal: int, is_empty: bool = False) -> dict:
        """
        Single source of truth for default shipping estimation (shared by Cart & Checkout).

        Uses the primary active ShippingMethod (lowest display_order, then name),
        matching the initially selected method in CheckoutView.
        """
        methods = cls.get_available_methods()
        if not methods:
            return {
                "method": None,
                "shipping_cost": 0,
                "base_shipping_cost": 0,
                "free_over_amount": 0,
            }

        primary_method = methods[0]
        shipping_cost = 0 if is_empty else cls.calculate_shipping_cost(primary_method, subtotal)
        return {
            "method": primary_method,
            "shipping_cost": shipping_cost,
            "base_shipping_cost": primary_method.cost,
            "free_over_amount": primary_method.free_over_amount or 0,
        }
