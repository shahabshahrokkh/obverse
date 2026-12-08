from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.shortcuts import render
from django.utils.html import format_html

from .models import Address, CustomerGroup, CustomerGroupConfig, User, WholesaleApplication
from .services import WholesaleService


@admin.register(CustomerGroupConfig)
class CustomerGroupConfigAdmin(admin.ModelAdmin):
    list_display = ("group", "min_order_amount", "updated_at")
    ordering = ("group",)


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    """Custom admin for phone-number-based User model."""

    model = User
    list_display = ("phone_number", "first_name", "last_name", "customer_group", "is_staff")
    list_filter = ("customer_group", "is_staff", "is_superuser", "is_active")
    search_fields = ("phone_number", "first_name", "last_name", "email")
    ordering = ("-date_joined",)

    fieldsets = (
        (None, {"fields": ("phone_number", "password")}),
        ("اطلاعات شخصی", {"fields": ("first_name", "last_name", "email")}),
        ("گروه مشتری", {"fields": ("customer_group",)}),
        (
            "دسترسی‌ها",
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                ),
            },
        ),
        ("تاریخ‌ها", {"fields": ("last_login", "date_joined")}),
    )

    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "phone_number",
                    "first_name",
                    "last_name",
                    "password1",
                    "password2",
                    "customer_group",
                ),
            },
        ),
    )

    def get_fieldsets(self, request, obj=None):
        if not obj:
            if not request.user.has_perm("accounts.change_customer_group"):
                return (
                    (
                        None,
                        {
                            "classes": ("wide",),
                            "fields": (
                                "phone_number",
                                "first_name",
                                "last_name",
                                "password1",
                                "password2",
                            ),
                        },
                    ),
                )
            return self.add_fieldsets
        return super().get_fieldsets(request, obj)

    def get_readonly_fields(self, request, obj=None):
        """Only staff with explicit accounts.change_customer_group permission can edit group."""
        readonly = list(super().get_readonly_fields(request, obj))
        if not request.user.has_perm("accounts.change_customer_group"):
            readonly.append("customer_group")
        return readonly

    def save_model(self, request, obj, form, change):
        """Ensure non-authorized staff cannot escalate customer_group."""
        if not request.user.has_perm("accounts.change_customer_group"):
            if not change:
                obj.customer_group = CustomerGroup.RETAIL
            else:
                old_user = User.objects.get(pk=obj.pk)
                obj.customer_group = old_user.customer_group
        super().save_model(request, obj, form, change)


@admin.register(Address)
class AddressAdmin(admin.ModelAdmin):
    list_display = (
        "recipient_name",
        "user",
        "recipient_phone",
        "province",
        "city",
        "is_default",
        "created_at",
    )
    list_filter = ("province", "is_default")
    search_fields = ("recipient_name", "recipient_phone", "user__phone_number", "postal_code")
    list_select_related = ("user", "province", "city")
    autocomplete_fields = ["user", "province", "city"]


@admin.register(WholesaleApplication)
class WholesaleApplicationAdmin(admin.ModelAdmin):
    list_display = (
        "company_name",
        "user",
        "registration_number",
        "economic_code",
        "status",
        "target_group",
        "document_link",
        "created_at",
    )
    list_filter = ("status", "target_group")
    search_fields = ("company_name", "user__phone_number", "registration_number", "economic_code")
    readonly_fields = (
        "document_preview",
        "created_at",
        "updated_at",
        "reviewed_at",
        "reviewed_by",
    )
    list_select_related = ("user", "reviewed_by")
    autocomplete_fields = ["user"]
    actions = [
        "approve_as_wholesale_1",
        "approve_as_wholesale_2",
        "approve_as_vip",
        "reject_applications",
    ]

    fieldsets = (
        (
            "اطلاعات متقاضی و کسب‌وکار",
            {
                "fields": (
                    "user",
                    "company_name",
                    "registration_number",
                    "economic_code",
                    "phone",
                    "email",
                    "address",
                    "document_preview",
                ),
            },
        ),
        (
            "وضعیت و ارزیابی",
            {
                "fields": (
                    "status",
                    "target_group",
                    "rejection_reason",
                    "reviewed_by",
                    "reviewed_at",
                ),
            },
        ),
        (
            "زمان‌بندی",
            {
                "classes": ("collapse",),
                "fields": ("created_at", "updated_at"),
            },
        ),
    )

    @admin.display(description="مدرک بارگذاری‌شده")
    def document_link(self, obj):
        if obj.document:
            from django.urls import reverse

            url = reverse("accounts:wholesale_document_download", kwargs={"pk": obj.pk})
            return format_html('<a href="{}" target="_blank">دانلود مدرک</a>', url)
        return "بدون مدرک"

    @admin.display(description="مدرک بارگذاری‌شده")
    def document_preview(self, obj):
        return self.document_link(obj)

    @admin.action(description="تأیید درخواست و ارتقا به عمده سطح ۱")
    def approve_as_wholesale_1(self, request, queryset):
        count = 0
        for app in queryset.filter(status=WholesaleApplication.Status.PENDING):
            WholesaleService.approve_application(
                app, target_group=CustomerGroup.WHOLESALE_1, reviewer=request.user
            )
            count += 1
        messages.success(request, f"{count} درخواست به عمده سطح ۱ ارتقا یافتند.")

    @admin.action(description="تأیید درخواست و ارتقا به عمده سطح ۲")
    def approve_as_wholesale_2(self, request, queryset):
        count = 0
        for app in queryset.filter(status=WholesaleApplication.Status.PENDING):
            WholesaleService.approve_application(
                app, target_group=CustomerGroup.WHOLESALE_2, reviewer=request.user
            )
            count += 1
        messages.success(request, f"{count} درخواست به عمده سطح ۲ ارتقا یافتند.")

    @admin.action(description="تأیید درخواست و ارتقا به سطح ویژه (VIP)")
    def approve_as_vip(self, request, queryset):
        count = 0
        for app in queryset.filter(status=WholesaleApplication.Status.PENDING):
            WholesaleService.approve_application(
                app, target_group=CustomerGroup.VIP, reviewer=request.user
            )
            count += 1
        messages.success(request, f"{count} درخواست به سطح ویژه (VIP) ارتقا یافتند.")

    @admin.action(description="رد درخواست‌های انتخاب‌شده با ثبت دلیل")
    def reject_applications(self, request, queryset):
        if "apply" in request.POST:
            reason = request.POST.get("rejection_reason", "").strip()
            if not reason:
                self.message_user(
                    request,
                    "ثبت دلیل رد درخواست الزامی است.",
                    level=messages.ERROR,
                )
                return render(
                    request,
                    "admin/accounts/wholesaleapplication/reject_confirmation.html",
                    context={
                        "title": "رد درخواست‌های عمده",
                        "applications": queryset.filter(
                            status=WholesaleApplication.Status.PENDING
                        ),
                        "selected_ids": request.POST.getlist(admin.helpers.ACTION_CHECKBOX_NAME),
                        "opts": self.model._meta,
                    },
                )

            count = 0
            for app in queryset.filter(status=WholesaleApplication.Status.PENDING):
                WholesaleService.reject_application(
                    app,
                    reason=reason,
                    reviewer=request.user,
                )
                count += 1
            self.message_user(
                request,
                f"{count} درخواست با موفقیت رد شد.",
                level=messages.SUCCESS,
            )
            return None

        pending_apps = queryset.filter(status=WholesaleApplication.Status.PENDING)
        if not pending_apps.exists():
            self.message_user(
                request,
                "هیچ درخواست در انتظار بررسی برای رد کردن انتخاب نشده است.",
                level=messages.WARNING,
            )
            return None

        return render(
            request,
            "admin/accounts/wholesaleapplication/reject_confirmation.html",
            context={
                "title": "رد درخواست‌های عمده",
                "applications": pending_apps,
                "selected_ids": request.POST.getlist(admin.helpers.ACTION_CHECKBOX_NAME),
                "opts": self.model._meta,
            },
        )
