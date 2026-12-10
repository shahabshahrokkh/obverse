"""
Cart models for SHABSHAH.

Includes:
- Cart (open/ordered/abandoned cart owned by user or guest session)
- CartItem (items inside cart linked directly to ProductVariant - D10)

Prices are NOT stored in CartItem (Section 7-2, 7-4); they are calculated
dynamically via PricingService.
"""

from django.db import models
from django.db.models import Q

from apps.core.models import TimeStampedModel


class CartStatus(models.TextChoices):
    """Cart lifecycle statuses."""

    OPEN = "open", "باز"
    ORDERED = "ordered", "سفارش شده"
    ABANDONED = "abandoned", "رها شده"


class Cart(TimeStampedModel):
    """
    Shopping cart for authenticated or guest users.

    A cart is identified either by user (if logged in) or by session_key (for guests).
    """

    user = models.ForeignKey(
        "accounts.User",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="carts",
        verbose_name="کاربر",
    )
    session_key = models.CharField(  # noqa: DJ001
        "شناسه سشن مهمان",
        max_length=40,
        null=True,
        blank=True,
        db_index=True,
    )
    status = models.CharField(
        "وضعیت",
        max_length=20,
        choices=CartStatus.choices,
        default=CartStatus.OPEN,
    )

    class Meta:
        verbose_name = "سبد خرید"
        verbose_name_plural = "سبدهای خرید"
        ordering = ["-updated_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(user__isnull=False) | Q(session_key__isnull=False),
                name="cart_owner_present",
            ),
            models.UniqueConstraint(
                fields=["user"],
                condition=Q(status=CartStatus.OPEN),
                name="unique_open_cart_per_user",
            ),
            models.UniqueConstraint(
                fields=["session_key"],
                condition=Q(status=CartStatus.OPEN),
                name="unique_open_cart_per_session",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "status"]),
            models.Index(fields=["session_key", "status"]),
        ]

    def __str__(self):
        owner = self.user.phone_number if self.user else f"مهمان ({self.session_key})"
        return f"سبد {owner} - {self.get_status_display()}"

    @property
    def is_empty(self) -> bool:
        return not self.items.exists()

    @property
    def total_quantity(self) -> int:
        return sum(self.items.values_list("quantity", flat=True))


class CartItem(TimeStampedModel):
    """
    Individual line item in a shopping cart.

    Points directly to ProductVariant (D10). Unit price is intentionally
    NOT stored here; it is calculated dynamically on display/checkout.
    """

    cart = models.ForeignKey(
        Cart,
        on_delete=models.CASCADE,
        related_name="items",
        verbose_name="سبد خرید",
    )
    variant = models.ForeignKey(
        "products.ProductVariant",
        on_delete=models.PROTECT,
        related_name="cart_items",
        verbose_name="تنوع کالا",
    )
    quantity = models.PositiveIntegerField(
        "تعداد",
        default=1,
    )

    class Meta:
        verbose_name = "آیتم سبد خرید"
        verbose_name_plural = "آیتم‌های سبد خرید"
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["cart", "variant"],
                name="unique_cart_variant",
            ),
            models.CheckConstraint(
                condition=Q(quantity__gte=1),
                name="cart_item_qty_gte_1",
            ),
        ]

    def __str__(self):
        return f"{self.variant} × {self.quantity}"
