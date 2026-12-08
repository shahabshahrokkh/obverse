"""
Pricing models for Mojanebi.

All pricing is defined at the ProductVariant level (D3, D10):
- GroupPrice: Tiered pricing per customer group with min_quantity thresholds
- CustomerPrice: Custom pricing for specific users with time range
- SalePrice: Public sale pricing with time range

Fundamental rule (D3): No price may ever exceed the variant's retail price.
"""

import logging

from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.accounts.models import CustomerGroup
from apps.core.models import TimeStampedModel

logger = logging.getLogger(__name__)


class GroupPrice(TimeStampedModel):
    """
    Tiered pricing per customer group.

    Supports quantity-based pricing: e.g. wholesale_1 buying ≥10 units
    gets a different price than buying ≥50 units.
    """

    variant = models.ForeignKey(
        "products.ProductVariant",
        on_delete=models.CASCADE,
        related_name="group_prices",
        verbose_name="تنوع کالا",
    )
    group = models.CharField(
        "گروه مشتری",
        max_length=20,
        choices=CustomerGroup.choices,
    )
    min_quantity = models.PositiveIntegerField(
        "حداقل تعداد",
        default=1,
        help_text="حداقل تعداد خرید برای فعال شدن این قیمت پله‌ای",
    )
    price = models.PositiveBigIntegerField("قیمت واحد (تومان)")

    class Meta:
        verbose_name = "قیمت گروهی"
        verbose_name_plural = "قیمت‌های گروهی"
        ordering = ["variant", "group", "min_quantity"]
        constraints = [
            models.UniqueConstraint(
                fields=["variant", "group", "min_quantity"],
                name="unique_variant_group_min_qty_price",
            ),
            models.CheckConstraint(
                condition=models.Q(min_quantity__gte=1),
                name="groupprice_min_qty_gte_1",
            ),
            models.CheckConstraint(
                condition=models.Q(price__gte=0),
                name="groupprice_positive_price",
            ),
        ]

    def __str__(self):
        return (
            f"{self.variant} — {self.get_group_display()} "
            f"(≥{self.min_quantity}): {self.price:,} تومان"
        )

    def clean(self):
        """Validate price does not exceed variant's retail price."""
        super().clean()
        self._validate_price_not_above_retail()

    def _validate_price_not_above_retail(self):
        if not self.variant_id:
            return
        retail = self.variant.effective_price
        if self.price > retail:
            raise ValidationError(
                {
                    "price": (
                        f"قیمت گروهی ({self.price:,} تومان) نمی‌تواند "
                        f"بیشتر از قیمت خرده‌فروشی ({retail:,} تومان) باشد."
                    )
                },
                code="price_exceeds_retail",
            )


class CustomerPrice(TimeStampedModel):
    """
    Custom pricing for a specific user on a specific variant.

    Takes absolute priority over GroupPrice and SalePrice (D3 algorithm step 1).
    Supports optional time range with is_active toggle.
    """

    variant = models.ForeignKey(
        "products.ProductVariant",
        on_delete=models.CASCADE,
        related_name="customer_prices",
        verbose_name="تنوع کالا",
    )
    user = models.ForeignKey(
        "accounts.User",
        on_delete=models.CASCADE,
        related_name="custom_prices",
        verbose_name="مشتری",
    )
    price = models.PositiveBigIntegerField("قیمت واحد (تومان)")
    starts_at = models.DateTimeField(
        "شروع اعتبار",
        null=True,
        blank=True,
    )
    ends_at = models.DateTimeField(
        "پایان اعتبار",
        null=True,
        blank=True,
    )
    is_active = models.BooleanField("فعال", default=True)

    class Meta:
        verbose_name = "قیمت اختصاصی مشتری"
        verbose_name_plural = "قیمت‌های اختصاصی مشتریان"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(price__gte=0),
                name="customerprice_positive_price",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "variant", "is_active"]),
        ]

    def __str__(self):
        return f"{self.variant} — {self.user}: {self.price:,} تومان"

    def clean(self):
        """Validate price does not exceed variant's retail price."""
        super().clean()
        self._validate_price_not_above_retail()

    def _validate_price_not_above_retail(self):
        if not self.variant_id:
            return
        retail = self.variant.effective_price
        if self.price > retail:
            raise ValidationError(
                {
                    "price": (
                        f"قیمت اختصاصی ({self.price:,} تومان) نمی‌تواند "
                        f"بیشتر از قیمت خرده‌فروشی ({retail:,} تومان) باشد."
                    )
                },
                code="price_exceeds_retail",
            )

    def is_currently_valid(self):
        """Check if this price is active and within its time range."""
        if not self.is_active:
            return False
        now = timezone.now()
        if self.starts_at and now < self.starts_at:
            return False
        if self.ends_at and now > self.ends_at:
            return False
        return True


class SalePrice(TimeStampedModel):
    """
    Public sale / flash discount on a variant.

    Applies to all users regardless of their group.
    """

    variant = models.ForeignKey(
        "products.ProductVariant",
        on_delete=models.CASCADE,
        related_name="sale_prices",
        verbose_name="تنوع کالا",
    )
    price = models.PositiveBigIntegerField("قیمت حراجی (تومان)")
    starts_at = models.DateTimeField("شروع حراج")
    ends_at = models.DateTimeField("پایان حراج")
    is_active = models.BooleanField("فعال", default=True)

    class Meta:
        verbose_name = "قیمت حراجی"
        verbose_name_plural = "قیمت‌های حراجی"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(price__gte=0),
                name="saleprice_positive_price",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    ends_at__gt=models.F("starts_at"),
                ),
                name="saleprice_valid_range",
            ),
        ]
        indexes = [
            models.Index(
                fields=["variant", "is_active", "starts_at", "ends_at"],
            ),
        ]

    def __str__(self):
        return f"{self.variant} — حراج: {self.price:,} تومان"

    def clean(self):
        """Validate price and date range."""
        super().clean()
        self._validate_price_not_above_retail()
        self._validate_date_range()

    def _validate_price_not_above_retail(self):
        if not self.variant_id:
            return
        retail = self.variant.effective_price
        if self.price > retail:
            raise ValidationError(
                {
                    "price": (
                        f"قیمت حراجی ({self.price:,} تومان) نمی‌تواند "
                        f"بیشتر از قیمت خرده‌فروشی ({retail:,} تومان) باشد."
                    )
                },
                code="price_exceeds_retail",
            )

    def _validate_date_range(self):
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            raise ValidationError(
                {"ends_at": "تاریخ پایان باید بعد از تاریخ شروع باشد."},
                code="invalid_date_range",
            )

    def is_currently_active(self):
        """Check if this sale is active and within its time range."""
        if not self.is_active:
            return False
        now = timezone.now()
        return self.starts_at <= now <= self.ends_at
