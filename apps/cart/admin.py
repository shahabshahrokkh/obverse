"""
Cart admin configuration for Mojanebi.

Provides full admin interface with CartItem inline.
Uses list_select_related and annotations to prevent N+1 queries.
"""

from django.contrib import admin
from django.db.models import Count, Sum

from .models import Cart, CartItem


class CartItemInline(admin.TabularInline):
    model = CartItem
    extra = 0
    fields = ("variant", "quantity", "created_at")
    readonly_fields = ("created_at",)
    autocomplete_fields = ["variant"]


@admin.register(Cart)
class CartAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "owner_display",
        "status",
        "items_count",
        "total_quantity",
        "created_at",
        "updated_at",
    )
    list_filter = ("status",)
    search_fields = ("user__phone_number", "session_key")
    list_select_related = ("user",)
    inlines = [CartItemInline]

    @admin.display(description="مالک سبد")
    def owner_display(self, obj):
        if obj.user:
            return f"کاربر: {obj.user.phone_number}"
        return f"مهمان: {obj.session_key[:12]}..." if obj.session_key else "نامشخص"

    @admin.display(description="تعداد اقلام یکتا")
    def items_count(self, obj):
        return getattr(obj, "_items_count", obj.items.count())

    @admin.display(description="مجموع تعداد کالاها")
    def total_quantity(self, obj):
        return getattr(obj, "_total_quantity", obj.total_quantity) or 0

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .annotate(
                _items_count=Count("items", distinct=True),
                _total_quantity=Sum("items__quantity"),
            )
        )
