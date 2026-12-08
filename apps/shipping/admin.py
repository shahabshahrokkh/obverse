from django.contrib import admin

from .models import City, Province, ShippingMethod


@admin.register(Province)
class ProvinceAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "is_active")
    search_fields = ("name", "code")


@admin.register(City)
class CityAdmin(admin.ModelAdmin):
    list_display = ("name", "province", "is_active")
    list_filter = ("province", "is_active")
    search_fields = ("name", "province__name")
    list_select_related = ("province",)


@admin.register(ShippingMethod)
class ShippingMethodAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "code",
        "cost",
        "delivery_min_days",
        "delivery_max_days",
        "free_over_amount",
        "is_active",
        "display_order",
    )
    list_filter = ("is_active",)
    list_editable = ("cost", "free_over_amount", "is_active", "display_order")
    search_fields = ("name", "code")
    ordering = ("display_order", "name")
    fieldsets = (
        (
            "اطلاعات پایه",
            {
                "fields": ("code", "name", "is_active", "display_order"),
            },
        ),
        (
            "هزینه و زمان تحویل",
            {
                "fields": (
                    "cost",
                    "free_over_amount",
                    "delivery_min_days",
                    "delivery_max_days",
                ),
            },
        ),
    )
