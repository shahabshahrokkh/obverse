"""
Admin configuration for Orders domain.

Rules (Section 7-6 & Section 11):
- Staff cannot create or delete orders.
- Staff cannot edit line items or amounts.
- Only status (via validated state machine transition) and admin notes are editable.
- Terminal order statuses (delivered, cancelled) are strictly immutable.
- payment_review_required orders are highlighted with a filter and badge.
"""

from django import forms
from django.contrib import admin
from django.db import transaction
from django.utils.html import format_html

from .models import TERMINAL_STATUSES, Order, OrderLine, OrderStatus, StockMovement
from .services import OrderService


class OrderLineInline(admin.TabularInline):
    model = OrderLine
    extra = 0
    can_delete = False
    fields = (
        "product_title_snapshot",
        "variant_name_snapshot",
        "sku_snapshot",
        "color_name_snapshot",
        "size_snapshot",
        "color_snapshot",
        "quantity",
        "unit_price",
        "price_source",
        "line_total",
    )
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class StockMovementInline(admin.TabularInline):
    model = StockMovement
    extra = 0
    can_delete = False
    fields = ("variant", "delta", "reason", "note", "created_at")
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class OrderAdminForm(forms.ModelForm):
    """Enforces state machine transitions when editing orders in admin."""

    class Meta:
        model = Order
        fields = ("status", "admin_notes")

    def clean_status(self):
        new_status = self.cleaned_data.get("status")
        if self.instance and self.instance.pk:
            old_status = self.instance.status
            if old_status in TERMINAL_STATUSES and new_status != old_status:
                raise forms.ValidationError(
                    f"سفارش در وضعیت نهایی «{self.instance.get_status_display()}» "
                    "قرار دارد و وضعیت آن قابل تغییر نیست."
                )
            if new_status != old_status and not OrderService.can_transition(
                old_status, new_status
            ):
                new_label = dict(OrderStatus.choices).get(new_status, new_status)
                raise forms.ValidationError(
                    f"انتقال از وضعیت «{self.instance.get_status_display()}» "
                    f"به «{new_label}» مجاز نیست."
                )
        return new_status


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    form = OrderAdminForm
    list_display = (
        "order_number",
        "user",
        "status_badge",
        "subtotal",
        "shipping_cost",
        "total",
        "reserved_until",
        "created_at",
    )
    list_filter = ("status", "created_at")
    search_fields = ("order_number", "user__phone_number", "recipient_name")
    list_select_related = ("user",)
    inlines = [OrderLineInline, StockMovementInline]
    date_hierarchy = "created_at"
    ordering = ("-created_at",)

    # Only status and admin_notes are editable
    readonly_fields = (
        "order_number",
        "checkout_token",
        "user",
        "recipient_name",
        "recipient_phone",
        "province_name",
        "city_name",
        "postal_code",
        "address_line",
        "subtotal",
        "shipping_cost",
        "total",
        "shipping_method_code",
        "shipping_method_name",
        "reserved_until",
        "created_at",
        "updated_at",
    )

    fieldsets = (
        (
            "اطلاعات سفارش",
            {
                "fields": (
                    "order_number",
                    "checkout_token",
                    "user",
                    "status",
                    "reserved_until",
                ),
            },
        ),
        (
            "آدرس تحویل",
            {
                "fields": (
                    "recipient_name",
                    "recipient_phone",
                    "province_name",
                    "city_name",
                    "postal_code",
                    "address_line",
                ),
            },
        ),
        (
            "مبالغ",
            {
                "fields": (
                    "subtotal",
                    "shipping_cost",
                    "total",
                    "shipping_method_code",
                    "shipping_method_name",
                ),
            },
        ),
        (
            "یادداشت مدیریت",
            {
                "fields": ("admin_notes",),
            },
        ),
    )

    def has_add_permission(self, request):
        """Orders can only be created via the checkout flow."""
        return False

    def has_delete_permission(self, request, obj=None):
        """Staff cannot delete orders."""
        return False

    def get_readonly_fields(self, request, obj=None):
        readonly = list(super().get_readonly_fields(request, obj))
        if obj and obj.status in TERMINAL_STATUSES:
            if "status" not in readonly:
                readonly.append("status")
        return readonly

    def save_model(self, request, obj, form, change):
        """Release stock atomically on admin cancel/expire for PENDING or unshipped PAID."""
        with transaction.atomic():
            if change and obj.pk:
                locked = Order.objects.select_for_update().get(pk=obj.pk)
                should_release = (
                    locked.status == OrderStatus.PENDING_PAYMENT
                    and obj.status in (OrderStatus.CANCELLED, OrderStatus.EXPIRED)
                ) or (locked.status == OrderStatus.PAID and obj.status == OrderStatus.CANCELLED)
                if should_release:
                    reason_word = "لغو" if obj.status == OrderStatus.CANCELLED else "انقضای"
                    OrderService.release_order_stock(
                        locked,
                        note=f"آزادسازی {reason_word} سفارش {locked.order_number}",
                    )
            super().save_model(request, obj, form, change)

    @admin.display(description="وضعیت", ordering="status")
    def status_badge(self, obj):
        """Highlight payment_review_required with a distinct badge."""
        if obj.status == OrderStatus.PAYMENT_REVIEW:
            return format_html(
                '<span style="background:#dc3545; color:white;'
                ' padding:3px 8px; border-radius:4px;">'
                "⚠ {}</span>",
                obj.get_status_display(),
            )
        if obj.status == OrderStatus.EXPIRED:
            return format_html(
                '<span style="color:#6c757d;">{}</span>',
                obj.get_status_display(),
            )
        if obj.status == OrderStatus.PAID:
            return format_html(
                '<span style="color:#28a745; font-weight:bold;">{}</span>',
                obj.get_status_display(),
            )
        return obj.get_status_display()


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = ("variant", "delta", "reason", "order", "created_at")
    list_filter = ("reason",)
    search_fields = ("variant__sku", "order__order_number")
    list_select_related = ("variant", "order")
    readonly_fields = ("variant", "delta", "reason", "order", "note", "created_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
