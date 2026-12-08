"""Cart URL configuration."""

from django.urls import path

from .views import (
    AddToCartView,
    CartApiAddView,
    CartApiRemoveView,
    CartApiSummaryView,
    CartApiUpdateView,
    CartDetailView,
    ClearCartView,
    RemoveCartItemView,
    UpdateCartItemView,
)

app_name = "cart"

urlpatterns = [
    path("", CartDetailView.as_view(), name="detail"),
    path("add/", AddToCartView.as_view(), name="add"),
    path("update/<int:item_id>/", UpdateCartItemView.as_view(), name="update"),
    path("remove/<int:item_id>/", RemoveCartItemView.as_view(), name="remove"),
    path("clear/", ClearCartView.as_view(), name="clear"),
    # JSON APIs for interactive drawers
    path("api/summary/", CartApiSummaryView.as_view(), name="api_summary"),
    path("api/add/", CartApiAddView.as_view(), name="api_add"),
    path("api/update/<int:item_id>/", CartApiUpdateView.as_view(), name="api_update"),
    path("api/remove/<int:item_id>/", CartApiRemoveView.as_view(), name="api_remove"),
]
