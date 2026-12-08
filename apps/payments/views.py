"""
Payment views for Mojanebi (Section 8).

Handles:
- PaymentStartView: Initiate ZarinPal payment (LoginRequired).
- PaymentCallbackView: Handle return redirect from ZarinPal (No login required).
"""

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View

from apps.orders.models import Order
from apps.payments.services import PaymentService


class PaymentStartView(LoginRequiredMixin, View):
    """Initiate payment for an order and redirect to ZarinPal StartPay."""

    def post(self, request, order_number):
        order = get_object_or_404(Order, order_number=order_number, user=request.user)

        try:
            result = PaymentService.start(order=order, user=request.user)
            return redirect(result.payment_url)
        except ValidationError as err:
            msg = err.message if hasattr(err, "message") else str(err)
            messages.error(request, msg)
            return redirect("orders:detail", order_number=order.order_number)


class PaymentCallbackView(View):
    """
    Handle return redirect from ZarinPal payment gateway.

    Parameters in GET:
    - Authority: Unique payment identifier
    - Status: "OK" or "NOK"
    """

    template_name = "payments/callback.html"

    def get(self, request):
        authority = request.GET.get("Authority", "").strip()
        status_param = request.GET.get("Status", "").strip()

        if not authority:
            return render(
                request,
                self.template_name,
                {
                    "is_success": False,
                    "error_message": "شناسه پیگیری درگاه (Authority) ارسال نشده است.",
                },
                status=400,
            )

        try:
            result = PaymentService.verify_callback(
                authority=authority,
                status_param=status_param,
            )
            return render(
                request,
                self.template_name,
                {
                    "result": result,
                    "payment": result.payment,
                    "order": result.payment.order,
                    "is_success": result.is_success,
                    "message": result.message,
                    "ref_id": result.ref_id,
                },
                status=200 if result.is_success else 400,
            )
        except ValidationError as err:
            msg = err.message if hasattr(err, "message") else str(err)
            return render(
                request,
                self.template_name,
                {
                    "is_success": False,
                    "error_message": msg,
                },
                status=400,
            )
