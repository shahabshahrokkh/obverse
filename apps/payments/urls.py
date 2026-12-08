"""URLs for payments app."""

from django.urls import path

from .views import PaymentCallbackView, PaymentStartView

app_name = "payments"

urlpatterns = [
    path("start/<str:order_number>/", PaymentStartView.as_view(), name="start"),
    path("callback/", PaymentCallbackView.as_view(), name="callback"),
]
