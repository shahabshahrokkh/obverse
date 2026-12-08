"""
Pricing admin configuration.

All pricing models enforce clean() validation that
price ≤ variant's retail price.
"""

from django.contrib import admin

from apps.products.admin import ProductVariantAdmin

from .models import CustomerPrice, GroupPrice, SalePrice

# ─── Inlines for ProductVariantAdmin ─────────────────────────────────────


class GroupPriceInline(admin.TabularInline):
    model = GroupPrice
    extra = 1
    fields = ("group", "min_quantity", "price")


class CustomerPriceInline(admin.TabularInline):
    model = CustomerPrice
    extra = 0
    fields = ("user", "price", "is_active", "starts_at", "ends_at")
    autocomplete_fields = ["user"]


class SalePriceInline(admin.TabularInline):
    model = SalePrice
    extra = 0
    fields = ("price", "is_active", "starts_at", "ends_at")


# Attach pricing inlines to ProductVariantAdmin
ProductVariantAdmin.inlines = list(ProductVariantAdmin.inlines or []) + [
    GroupPriceInline,
    SalePriceInline,
    CustomerPriceInline,
]


# ─── Standalone ModelAdmins ──────────────────────────────────────────────


@admin.register(GroupPrice)
class GroupPriceAdmin(admin.ModelAdmin):
    list_display = (
        "variant",
        "group",
        "min_quantity",
        "price",
    )
    list_filter = ("group",)
    search_fields = (
        "variant__sku",
        "variant__product__title",
    )
    list_select_related = ("variant__product",)
    autocomplete_fields = ["variant"]


@admin.register(CustomerPrice)
class CustomerPriceAdmin(admin.ModelAdmin):
    list_display = (
        "variant",
        "user",
        "price",
        "is_active",
        "starts_at",
        "ends_at",
    )
    list_filter = ("is_active",)
    search_fields = (
        "variant__sku",
        "variant__product__title",
        "user__phone_number",
    )
    list_select_related = ("variant__product", "user")
    autocomplete_fields = ["variant", "user"]


@admin.register(SalePrice)
class SalePriceAdmin(admin.ModelAdmin):
    list_display = (
        "variant",
        "price",
        "is_active",
        "starts_at",
        "ends_at",
    )
    list_filter = ("is_active",)
    search_fields = (
        "variant__sku",
        "variant__product__title",
    )
    list_select_related = ("variant__product",)
    autocomplete_fields = ["variant"]
