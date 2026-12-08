"""
Shipping models: Province, City, and ShippingMethod.

Section 7-5 of MOJANEBI_MASTER_PROMPT.md / Decision D7.
"""

from django.core.validators import MinValueValidator
from django.db import models

from apps.core.models import TimeStampedModel


class Province(TimeStampedModel):
    """Iranian Province (31 official provinces)."""

    name = models.CharField("نام استان", max_length=100, unique=True)
    code = models.CharField("کد استان", max_length=10, unique=True)
    is_active = models.BooleanField("فعال", default=True)

    class Meta:
        verbose_name = "استان"
        verbose_name_plural = "استان‌ها"
        ordering = ["name"]

    def __str__(self):
        return self.name


class City(TimeStampedModel):
    """Iranian City belonging to a Province."""

    province = models.ForeignKey(
        Province,
        on_delete=models.PROTECT,
        related_name="cities",
        verbose_name="استان",
    )
    name = models.CharField("نام شهر", max_length=100)
    is_active = models.BooleanField("فعال", default=True)

    class Meta:
        verbose_name = "شهر"
        verbose_name_plural = "شهرها"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["province", "name"],
                name="unique_province_city",
            ),
        ]

    def __str__(self):
        return f"{self.province.name} - {self.name}"


class ShippingMethod(TimeStampedModel):
    """
    Configurable shipping method (Section 7-5, Decision D7).

    Rules:
    - `cost` is base shipping cost in Toman (0 = always free).
    - `free_over_amount` (nullable): if cart subtotal >= this amount,
      shipping is free (cost becomes 0).
    - `delivery_min_days` / `delivery_max_days`: estimated delivery range.
    - Active methods are presented to users ordered by `display_order`.
    """

    code = models.CharField(
        "کد روش ارسال",
        max_length=50,
        unique=True,
        help_text="شناسه یکتا برای استفاده در سیستم (مثلاً post_express)",
    )
    name = models.CharField(
        "نام روش ارسال",
        max_length=150,
        help_text="نام نمایشی (مثلاً پست پیشتاز)",
    )
    cost = models.PositiveBigIntegerField(
        "هزینه ارسال (تومان)",
        default=0,
        validators=[MinValueValidator(0)],
        help_text="هزینه پایه ارسال به تومان. ۰ = همیشه رایگان.",
    )
    delivery_min_days = models.PositiveSmallIntegerField(
        "حداقل روز تحویل",
        default=1,
        validators=[MinValueValidator(1)],
    )
    delivery_max_days = models.PositiveSmallIntegerField(
        "حداکثر روز تحویل",
        default=5,
        validators=[MinValueValidator(1)],
    )
    free_over_amount = models.PositiveBigIntegerField(
        "ارسال رایگان بالای (تومان)",
        null=True,
        blank=True,
        help_text=(
            "اگر مبلغ سبد خرید بیشتر از این مقدار باشد، ارسال رایگان می‌شود."
            " خالی = بدون ارسال رایگان."
        ),
    )
    is_active = models.BooleanField("فعال", default=True)
    display_order = models.PositiveSmallIntegerField(
        "ترتیب نمایش",
        default=0,
        db_index=True,
        help_text="روش‌ها بر اساس این مقدار مرتب می‌شوند (کوچکتر = اول).",
    )

    class Meta:
        verbose_name = "روش ارسال"
        verbose_name_plural = "روش‌های ارسال"
        ordering = ["display_order", "name"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(delivery_max_days__gte=models.F("delivery_min_days")),
                name="shipping_max_gte_min_days",
            ),
            models.CheckConstraint(
                condition=models.Q(cost__gte=0),
                name="shipping_cost_non_negative",
            ),
        ]

    def __str__(self):
        return self.name

    def get_cost_for_subtotal(self, subtotal: int) -> int:
        """
        Return effective shipping cost given a cart subtotal.

        If `free_over_amount` is set and subtotal >= that threshold,
        shipping is free (returns 0). Otherwise returns `self.cost`.
        """
        if self.free_over_amount is not None and subtotal >= self.free_over_amount:
            return 0
        return self.cost
