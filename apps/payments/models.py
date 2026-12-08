"""
Payment domain models for Mojanebi (Section 8).

Includes:
- PaymentStatus: State machine choices for payment lifecycle
- Payment: Main payment record linked to Order via ForeignKey
  with conditional UniqueConstraint ensuring max 1 active payment per order.
"""

from django.db import models
from django.db.models import Q

from apps.core.models import TimeStampedModel


class PaymentStatus(models.TextChoices):
    """Payment transaction statuses (Section 8)."""

    INITIATED = "initiated", "ایجاد شده"
    REDIRECTED = "redirected", "هدایت شده به درگاه"
    VERIFYING = "verifying", "در حال بررسی"
    VERIFIED = "verified", "تأیید شده"
    FAILED = "failed", "ناموفق"
    CANCELLED = "cancelled", "لغو شده"
    UNKNOWN = "unknown", "نتیجه نامعلوم"


# Active payment statuses: only one active payment allowed per order at any time
ACTIVE_PAYMENT_STATUSES = frozenset(
    {
        PaymentStatus.INITIATED,
        PaymentStatus.REDIRECTED,
        PaymentStatus.VERIFYING,
        PaymentStatus.UNKNOWN,
    }
)


class Payment(TimeStampedModel):
    """
    Payment record for order transactions via payment gateways (e.g. ZarinPal).

    - order is a ForeignKey (not OneToOne) to allow retrying failed/cancelled payments.
    - Conditional UniqueConstraint guarantees at most one active payment per order.
    - authority is unique and nullable until gateway request succeeds.
    - raw_request and raw_response store sanitized JSON logs (without merchant_id).
    """

    order = models.ForeignKey(
        "orders.Order",
        on_delete=models.PROTECT,
        related_name="payments",
        verbose_name="سفارش",
    )
    authority = models.CharField(
        "شناسه پیگیری درگاه (Authority)",
        max_length=100,
        unique=True,
        null=True,
        blank=True,
        db_index=True,
    )
    ref_id = models.CharField(
        "کد پیگیری مرجع (Ref ID)",
        max_length=100,
        blank=True,
        db_index=True,
    )
    amount_toman = models.PositiveBigIntegerField(
        "مبلغ (تومان)",
        help_text="مبلغ تراکنش به تومان",
    )
    status = models.CharField(
        "وضعیت پرداخت",
        max_length=20,
        choices=PaymentStatus.choices,
        default=PaymentStatus.INITIATED,
        db_index=True,
    )
    verify_started_at = models.DateTimeField(
        "زمان شروع بررسی",
        null=True,
        blank=True,
    )
    card_pan = models.CharField(
        "شماره کارت ماسک‌شده",
        max_length=25,
        blank=True,
    )
    card_hash = models.CharField(
        "هش کارت",
        max_length=100,
        blank=True,
    )
    error_code = models.IntegerField(
        "کد خطا",
        null=True,
        blank=True,
    )
    error_message = models.TextField(
        "پیام خطا",
        blank=True,
    )
    verified_at = models.DateTimeField(
        "زمان تأیید پرداخت",
        null=True,
        blank=True,
    )
    raw_request = models.JSONField(
        "داده‌های ارسالی به درگاه",
        default=dict,
        blank=True,
        help_text="لاگ درخواست بدون اطلاعات حساس مانند merchant_id",
    )
    raw_response = models.JSONField(
        "پاسخ دریافتی از درگاه",
        default=dict,
        blank=True,
    )

    class Meta:
        verbose_name = "تراکنش پرداخت"
        verbose_name_plural = "تراکنش‌های پرداخت"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["order"],
                condition=Q(
                    status__in=[
                        PaymentStatus.INITIATED,
                        PaymentStatus.REDIRECTED,
                        PaymentStatus.VERIFYING,
                        PaymentStatus.UNKNOWN,
                    ]
                ),
                name="unique_active_payment_per_order",
            ),
            models.CheckConstraint(
                condition=Q(amount_toman__gte=0),
                name="payment_amount_non_negative",
            ),
        ]
        indexes = [
            models.Index(fields=["status", "verify_started_at"]),
            models.Index(fields=["order", "status"]),
        ]

    def __str__(self):
        return f"پرداخت {self.pk} — {self.order.order_number} ({self.get_status_display()})"

    @property
    def amount_rial(self) -> int:
        """Convert internal Toman to Rial for gateway communication."""
        return self.amount_toman * 10
