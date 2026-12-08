"""
Admin configuration for Payments domain (Section 8).

Financial audit rules:
- Staff cannot add or delete payment records (immutable audit trail).
- Form fields are read-only to preserve financial integrity.
- Admin action allows re-verifying UNKNOWN or stalled VERIFYING payments.
- Visual badges for distinct payment statuses.
"""

from django.contrib import admin, messages
from django.utils.html import format_html

from .models import Payment, PaymentStatus
from .services import PaymentService


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "order",
        "amount_toman",
        "status_badge",
        "ref_id",
        "authority",
        "card_pan",
        "verified_at",
        "created_at",
    )
    list_filter = ("status", "created_at")
    search_fields = (
        "authority",
        "ref_id",
        "order__order_number",
        "order__user__phone_number",
        "card_pan",
    )
    list_select_related = ("order", "order__user")
    date_hierarchy = "created_at"
    ordering = ("-created_at",)
    actions = ["reverify_payments"]

    readonly_fields = (
        "order",
        "authority",
        "ref_id",
        "amount_toman",
        "status",
        "verify_started_at",
        "card_pan",
        "card_hash",
        "error_code",
        "error_message",
        "verified_at",
        "raw_request",
        "raw_response",
        "created_at",
        "updated_at",
    )

    fieldsets = (
        (
            "اطلاعات تراکنش",
            {
                "fields": (
                    "order",
                    "status",
                    "amount_toman",
                    "authority",
                    "ref_id",
                    "verified_at",
                ),
            },
        ),
        (
            "اطلاعات کارت و بررسی",
            {
                "fields": (
                    "card_pan",
                    "card_hash",
                    "verify_started_at",
                    "error_code",
                    "error_message",
                ),
            },
        ),
        (
            "داده‌های خام درگاه (Sanitized)",
            {
                "classes": ("collapse",),
                "fields": ("raw_request", "raw_response"),
            },
        ),
        (
            "زمان‌بندی",
            {
                "fields": ("created_at", "updated_at"),
            },
        ),
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    @admin.display(description="وضعیت پرداخت", ordering="status")
    def status_badge(self, obj):
        colors = {
            PaymentStatus.VERIFIED: "background:#28a745; color:white;",
            PaymentStatus.FAILED: "background:#dc3545; color:white;",
            PaymentStatus.CANCELLED: "background:#6c757d; color:white;",
            PaymentStatus.UNKNOWN: "background:#fd7e14; color:white;",
            PaymentStatus.VERIFYING: "background:#ffc107; color:#212529;",
            PaymentStatus.REDIRECTED: "background:#17a2b8; color:white;",
            PaymentStatus.INITIATED: "background:#007bff; color:white;",
        }
        style = colors.get(obj.status, "background:#6c757d; color:white;")
        return format_html(
            '<span style="padding:3px 8px; border-radius:4px; font-size:12px; '
            'font-weight:bold; {}">{}</span>',
            style,
            obj.get_status_display(),
        )

    @admin.action(description="بررسی مجدد وضعیت تراکنش‌های نامعلوم در درگاه")
    def reverify_payments(self, request, queryset):
        reverified = 0
        skipped = 0

        for payment in queryset:
            if not payment.authority:
                skipped += 1
                continue
            if payment.status not in (PaymentStatus.UNKNOWN, PaymentStatus.VERIFYING):
                skipped += 1
                continue

            result = PaymentService.reverify_payment(payment)
            if result.is_success:
                reverified += 1
            else:
                skipped += 1

        self.message_user(
            request,
            f"بررسی انجام شد: {reverified} تراکنش با موفقیت تأیید شد و "
            f"{skipped} تراکنش بدون تغییر باقی ماند.",
            messages.SUCCESS if reverified > 0 else messages.INFO,
        )
