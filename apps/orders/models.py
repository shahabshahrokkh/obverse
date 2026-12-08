"""
Orders domain models for Mojanebi (Section 7-6).

Includes:
- OrderStatus: State machine with allowed transitions
- Order: Main order record with address snapshot, totals, and reservation
- OrderLine: Immutable line item with price/title/SKU snapshots
- StockMovement: Idempotent inventory tracking with unique constraint
"""

import secrets
import string

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.core.models import TimeStampedModel


def _generate_order_number() -> str:
    """
    Generate a non-guessable order number with prefix + random part.

    Format: MJ-YYMMDD-XXXXXX (e.g. MJ-260802-A7K3P9)
    """
    now = timezone.now()
    date_part = now.strftime("%y%m%d")
    chars = string.ascii_uppercase + string.digits
    random_part = "".join(secrets.choice(chars) for _ in range(6))
    return f"MJ-{date_part}-{random_part}"


class OrderStatus(models.TextChoices):
    """
    Order lifecycle states with a strict state machine.

    Allowed transitions are defined in OrderService.ALLOWED_TRANSITIONS.
    """

    PENDING_PAYMENT = "pending_payment", "در انتظار پرداخت"
    PAID = "paid", "پرداخت شده"
    PROCESSING = "processing", "در حال پردازش"
    SHIPPED = "shipped", "ارسال شده"
    DELIVERED = "delivered", "تحویل داده شده"
    EXPIRED = "expired", "منقضی شده"
    CANCELLED = "cancelled", "لغو شده"
    PAYMENT_REVIEW = "payment_review_required", "نیازمند بررسی پرداخت"


# Terminal states: no transitions allowed from these
TERMINAL_STATUSES = frozenset(
    {
        OrderStatus.DELIVERED,
        OrderStatus.CANCELLED,
    }
)


class Order(TimeStampedModel):
    """
    Main order record.

    - order_number: Non-guessable, human-readable ID for display.
    - checkout_token: Idempotency key — prevents double submission.
    - Address fields are snapshots (no FK, immutable after creation).
    - reserved_until: Stock is reserved for 30 minutes pending payment.
    """

    order_number = models.CharField(
        "شماره سفارش",
        max_length=25,
        unique=True,
        default=_generate_order_number,
        editable=False,
        db_index=True,
    )
    checkout_token = models.CharField(
        "توکن تسویه‌حساب",
        max_length=64,
        unique=True,
        editable=False,
        help_text="توکن یکبارمصرف برای جلوگیری از ثبت تکراری سفارش",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="orders",
        verbose_name="کاربر",
    )
    status = models.CharField(
        "وضعیت سفارش",
        max_length=30,
        choices=OrderStatus.choices,
        default=OrderStatus.PENDING_PAYMENT,
        db_index=True,
    )

    # ── Address snapshot (immutable) ──────────────────────────────
    recipient_name = models.CharField("نام تحویل‌گیرنده", max_length=150)
    recipient_phone = models.CharField("شماره موبایل تحویل‌گیرنده", max_length=11)
    province_name = models.CharField("نام استان", max_length=100)
    city_name = models.CharField("نام شهر", max_length=100)
    postal_code = models.CharField("کد پستی", max_length=10)
    address_line = models.TextField("نشانی دقیق پستی")

    # ── Financial fields ─────────────────────────────────────────
    subtotal = models.PositiveBigIntegerField("جمع اقلام (تومان)")
    shipping_cost = models.PositiveBigIntegerField("هزینه ارسال (تومان)", default=0)
    total = models.PositiveBigIntegerField("جمع کل (تومان)")

    shipping_method_code = models.CharField(
        "کد روش ارسال",
        max_length=50,
        blank=True,
    )
    shipping_method_name = models.CharField(
        "نام روش ارسال",
        max_length=150,
        blank=True,
    )

    # ── Reservation & timing ─────────────────────────────────────
    reserved_until = models.DateTimeField(
        "رزرو تا",
        null=True,
        blank=True,
        db_index=True,
        help_text="موجودی تا این زمان رزرو شده است (۳۰ دقیقه پس از ثبت)",
    )

    admin_notes = models.TextField("یادداشت مدیریت", blank=True)

    class Meta:
        verbose_name = "سفارش"
        verbose_name_plural = "سفارشات"
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["status", "reserved_until"],
                name="order_status_reserved_idx",
            ),
            models.Index(fields=["user", "status"]),
        ]

    def __str__(self):
        return f"سفارش {self.order_number}"

    @property
    def is_expired(self) -> bool:
        """Check if the reservation has expired."""
        if self.reserved_until is None:
            return False
        return timezone.now() > self.reserved_until

    @property
    def can_be_paid(self) -> bool:
        """Check if this order is in pending_payment status and not expired."""
        return self.status == OrderStatus.PENDING_PAYMENT and not self.is_expired


class PriceSource(models.TextChoices):
    """Source of the price used in an OrderLine (matches PricingService labels)."""

    RETAIL = "retail", "خرده‌فروشی"
    CUSTOMER = "customer", "اختصاصی مشتری"
    GROUP_TIER = "group_tier", "پلکانی گروه"
    SALE = "sale", "فروش شگفت‌انگیز"


class OrderLine(TimeStampedModel):
    """
    Immutable order line item with full price and product snapshots.

    After creation, product_title_snapshot, sku_snapshot, variant_name_snapshot,
    color_snapshot, unit_price, and price_source must never change.
    """

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="lines",
        verbose_name="سفارش",
    )
    variant = models.ForeignKey(
        "products.ProductVariant",
        on_delete=models.PROTECT,
        related_name="order_lines",
        verbose_name="تنوع کالا",
    )

    # ── Snapshots (immutable after creation) ──────────────────────
    product_title_snapshot = models.CharField(
        "عنوان محصول (اسنپ‌شات)",
        max_length=255,
    )
    variant_name_snapshot = models.CharField(
        "نام تنوع (اسنپ‌شات)",
        max_length=100,
    )
    sku_snapshot = models.CharField(
        "SKU (اسنپ‌شات)",
        max_length=64,
    )
    color_snapshot = models.CharField(
        "رنگ (اسنپ‌شات)",
        max_length=20,
        blank=True,
    )
    color_name_snapshot = models.CharField(
        "نام رنگ (اسنپ‌شات)",
        max_length=60,
        blank=True,
        default="",
    )
    size_snapshot = models.CharField(
        "سایز (اسنپ‌شات)",
        max_length=20,
        blank=True,
        default="",
    )

    quantity = models.PositiveIntegerField("تعداد")
    unit_price = models.PositiveBigIntegerField("قیمت واحد (تومان)")
    price_source = models.CharField(
        "منبع قیمت",
        max_length=20,
        choices=PriceSource.choices,
    )
    line_total = models.PositiveBigIntegerField("جمع ردیف (تومان)")

    class Meta:
        verbose_name = "قلم سفارش"
        verbose_name_plural = "اقلام سفارش"
        ordering = ["created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gte=1),
                name="orderline_qty_gte_1",
            ),
            models.CheckConstraint(
                condition=Q(unit_price__gte=0),
                name="orderline_price_non_negative",
            ),
        ]

    def __str__(self):
        return f"{self.product_title_snapshot} — {self.variant_name_snapshot} × {self.quantity}"


class StockMovementReason(models.TextChoices):
    """Reasons for stock changes."""

    RESERVE = "reserve", "رزرو سفارش"
    RELEASE = "release", "آزادسازی (انقضا/لغو)"
    ADMIN_ADJUST = "admin_adjust", "تنظیم دستی توسط مدیر"


class StockMovement(TimeStampedModel):
    """
    Auditable inventory change log.

    UniqueConstraint on (order, variant, reason) guarantees that
    a reserve or release for a given order+variant happens exactly once
    (idempotency for retries and concurrent expire commands).
    """

    variant = models.ForeignKey(
        "products.ProductVariant",
        on_delete=models.PROTECT,
        related_name="stock_movements",
        verbose_name="تنوع کالا",
    )
    delta = models.IntegerField(
        "تغییر موجودی",
        help_text="مثبت = افزایش، منفی = کاهش",
    )
    reason = models.CharField(
        "دلیل",
        max_length=30,
        choices=StockMovementReason.choices,
    )
    order = models.ForeignKey(
        Order,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="stock_movements",
        verbose_name="سفارش مرتبط",
    )
    note = models.CharField("توضیحات", max_length=255, blank=True)

    class Meta:
        verbose_name = "حرکت موجودی"
        verbose_name_plural = "حرکات موجودی"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["order", "variant", "reason"],
                name="unique_stock_movement_per_order_variant_reason",
            ),
        ]
        indexes = [
            models.Index(fields=["variant", "reason"]),
        ]

    def __str__(self):
        direction = "+" if self.delta > 0 else ""
        return f"{self.get_reason_display()}: {direction}{self.delta} — {self.variant}"
