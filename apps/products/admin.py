"""
Product admin configuration for Mojanebi.

Provides full admin interface with inlines for images, variants,
and compatibility mappings. Uses select_related/prefetch_related
to prevent N+1 queries.
"""

from django.contrib import admin
from django.db.models import Count
from django.utils.html import format_html

from .models import (
    Category,
    PhoneBrand,
    PhoneModel,
    Product,
    ProductCompatibility,
    ProductImage,
    ProductVariant,
)

# ─── Inlines ───────────────────────────────────────────────────────────


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1
    fields = ("image", "image_preview", "variant", "alt_text", "is_main", "display_order")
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
        "sku",
        "price_override",
        "stock",
        "color_code",
        "is_default",
        "is_active",
    )
    readonly_fields = ()
    min_num = 1


class ProductCompatibilityInline(admin.TabularInline):
    model = ProductCompatibility
    extra = 1
    autocomplete_fields = ["phone_model"]


# ─── Category ──────────────────────────────────────────────────────────


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "parent", "is_active", "display_order")
    list_editable = ("display_order", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name",)
    autocomplete_fields = ["parent"]
    prepopulated_fields = {"slug": ("name",)}


# ─── PhoneBrand ────────────────────────────────────────────────────────


@admin.register(PhoneBrand)
class PhoneBrandAdmin(admin.ModelAdmin):
    list_display = ("name", "name_en", "is_active", "display_order")
    list_editable = ("display_order", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "name_en")
    prepopulated_fields = {"slug": ("name_en",)}


# ─── PhoneModel ────────────────────────────────────────────────────────


@admin.register(PhoneModel)
class PhoneModelAdmin(admin.ModelAdmin):
    list_display = ("name", "name_en", "brand", "is_active")
    list_editable = ("is_active",)
    list_filter = ("is_active", "brand")
    search_fields = ("name", "name_en", "brand__name", "brand__name_en")
    list_select_related = ("brand",)
    prepopulated_fields = {"slug": ("name_en",)}
    autocomplete_fields = ["brand"]


# ─── Product ───────────────────────────────────────────────────────────


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "category",
        "base_retail_price",
        "is_active",
        "is_published",
        "variant_count",
    )
    list_filter = ("is_active", "is_published", "category")
    search_fields = ("title", "slug", "variants__sku")
    list_select_related = ("category",)
    autocomplete_fields = ["category"]
    prepopulated_fields = {"slug": ("title",)}
    inlines = [ProductVariantInline, ProductImageInline, ProductCompatibilityInline]
    readonly_fields = ("search_text",)

    @admin.display(description="تعداد تنوع")
    def variant_count(self, obj):
        return obj._variant_count if hasattr(obj, "_variant_count") else "—"

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_variant_count=Count("variants"))


# ─── ProductVariant (standalone) ───────────────────────────────────────


@admin.register(ProductVariant)
class ProductVariantAdmin(admin.ModelAdmin):
    list_display = ("sku", "product", "name", "stock", "effective_price", "is_active")
    list_filter = ("is_active", "is_default")
    search_fields = ("sku", "name", "product__title")
    list_select_related = ("product",)
    autocomplete_fields = ["product"]

    @admin.display(description="قیمت مؤثر (تومان)")
    def effective_price(self, obj):
        return f"{obj.effective_price:,}"
