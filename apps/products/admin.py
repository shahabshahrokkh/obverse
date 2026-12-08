"""
Product and Lookbook admin configuration for OBVERSE.

Provides full admin interface with inlines for variants, images, and look hotspots.
Uses select_related/prefetch_related to prevent N+1 queries.
"""

from django.contrib import admin
from django.db.models import Count
from django.utils.html import format_html

from .models import (
    BrandCollab,
    Category,
    Look,
    LookHotspot,
    Product,
    ProductImage,
    ProductVariant,
    Season,
)

# ─── Inlines ───────────────────────────────────────────────────────────


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1
    fields = (
        "image",
        "image_preview",
        "color_name",
        "variant",
        "alt_text",
        "is_main",
        "display_order",
    )
    readonly_fields = ("image_preview",)

    @admin.display(description="پیش‌نمایش")
    def image_preview(self, obj):
        if obj.image:
            return format_html(
                '<img src="{}" class="admin-thumbnail" />',
                obj.image.url,
            )
        return "—"

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "variant":
            object_id = (
                request.resolver_match.kwargs.get("object_id") if request.resolver_match else None
            )
            if object_id:
                kwargs["queryset"] = ProductVariant.objects.filter(product_id=object_id)
            else:
                kwargs["queryset"] = ProductVariant.objects.none()
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


class ProductVariantInline(admin.TabularInline):
    model = ProductVariant
    extra = 0
    fields = (
        "name",
        "color_name",
        "color_code",
        "size",
        "sku",
        "price_override",
        "stock",
        "is_default",
        "is_active",
    )
    min_num = 1


class LookHotspotInline(admin.TabularInline):
    model = LookHotspot
    extra = 1
    autocomplete_fields = ["product"]
    fields = ("product", "x", "y", "preferred_side", "crop_zoom", "display_order")


# ─── Category ──────────────────────────────────────────────────────────


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "parent", "is_active", "display_order")
    list_editable = ("display_order", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name",)
    autocomplete_fields = ["parent"]
    prepopulated_fields = {"slug": ("name",)}


# ─── BrandCollab & Season ──────────────────────────────────────────────


@admin.register(BrandCollab)
class BrandCollabAdmin(admin.ModelAdmin):
    list_display = ("name", "name_en", "wordmark", "is_active", "display_order")
    list_editable = ("display_order", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "name_en", "wordmark")
    prepopulated_fields = {"slug": ("name_en",)}


@admin.register(Season)
class SeasonAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "is_active", "display_order")
    list_editable = ("display_order", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "code")
    prepopulated_fields = {"slug": ("code",)}


# ─── Product ───────────────────────────────────────────────────────────


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "title",
        "category",
        "brand_collab",
        "season",
        "base_retail_price",
        "is_active",
        "is_published",
        "variant_count",
    )
    list_filter = ("is_active", "is_published", "category", "brand_collab", "season")
    search_fields = ("code", "title", "slug", "variants__sku", "variants__color_name")
    list_select_related = ("category", "brand_collab", "season")
    autocomplete_fields = ["category", "brand_collab", "season"]
    prepopulated_fields = {"slug": ("title",)}
    inlines = [ProductVariantInline, ProductImageInline]
    readonly_fields = ("search_text",)

    @admin.display(description="تعداد تنوع")
    def variant_count(self, obj):
        return obj._variant_count if hasattr(obj, "_variant_count") else "—"

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_variant_count=Count("variants"))


# ─── ProductVariant (standalone) ───────────────────────────────────────


@admin.register(ProductVariant)
class ProductVariantAdmin(admin.ModelAdmin):
    list_display = (
        "sku",
        "product",
        "color_name",
        "size",
        "stock",
        "effective_price",
        "is_active",
    )
    list_filter = ("is_active", "is_default", "size", "color_name")
    search_fields = ("sku", "name", "color_name", "size", "product__title", "product__code")
    list_select_related = ("product",)
    autocomplete_fields = ["product"]

    @admin.display(description="قیمت مؤثر (تومان)")
    def effective_price(self, obj):
        return f"{obj.effective_price:,}"


# ─── Look & LookHotspot ────────────────────────────────────────────────


@admin.register(Look)
class LookAdmin(admin.ModelAdmin):
    list_display = ("display_order", "title", "collab", "season", "hotspot_count", "is_active")
    list_editable = ("is_active",)
    list_filter = ("is_active", "season", "collab")
    search_fields = ("title", "collab__name", "collab__name_en")
    list_select_related = ("collab", "season")
    autocomplete_fields = ["collab", "season"]
    prepopulated_fields = {"slug": ("title",)}
    inlines = [LookHotspotInline]

    @admin.display(description="تعداد Hotspot")
    def hotspot_count(self, obj):
        return obj._hotspot_count if hasattr(obj, "_hotspot_count") else "—"

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_hotspot_count=Count("hotspots"))


@admin.register(LookHotspot)
class LookHotspotAdmin(admin.ModelAdmin):
    list_display = ("look", "product", "x", "y", "preferred_side", "crop_zoom", "display_order")
    list_filter = ("preferred_side", "look")
    search_fields = ("look__title", "product__title", "product__code")
    list_select_related = ("look", "product")
    autocomplete_fields = ["look", "product"]
