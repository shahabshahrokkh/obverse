"""
Order and checkout views for SHABSHAH (Section 7-6, Section 12).

- CheckoutView: Multi-step unified checkout (address selection, shipping, review, order creation).
- OrderListView: List of user's past and active orders.
- OrderDetailView: Order details with lines, snapshots, and payment trigger.
"""

import uuid

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.http import HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View

from apps.accounts.models import Address
from apps.cart.services import CartService
from apps.orders.models import Order, OrderStatus
from apps.orders.services import OrderService
from apps.payments.models import PaymentStatus
from apps.shipping.models import ShippingMethod
from apps.shipping.services import ShippingService


class CheckoutView(LoginRequiredMixin, View):
    """
    Checkout view: Address selection, shipping method, and atomic order creation.
    """

    template_name = "orders/checkout.html"

    def handle_no_permission(self):
        if self.request.method == "GET":
            messages.info(
                self.request,
                "برای نهایی‌سازی خرید و ثبت آدرس ارسال، وارد حساب خود شوید یا ثبت‌نام کنید. "
                "سبد خرید شما حفظ می‌شود.",
            )
        return super().handle_no_permission()

    def get(self, request):
        cart = CartService.get_cart_for_request(request)
        summary = CartService.get_cart_summary(cart, user=request.user)

        if summary.is_empty:
            messages.warning(request, "سبد خرید شما خالی است.")
            return redirect("cart:detail")

        if summary.has_stock_issues:
            messages.error(
                request,
                "برخی از اقلام سبد خرید موجودی کافی ندارند. لطفاً سبد خرید خود را ویرایش کنید.",
            )
            return redirect("cart:detail")

        addresses = request.user.addresses.select_related("province", "city").order_by(
            "-is_default", "-created_at"
        )
        shipping_methods = ShippingService.get_available_methods()

        # Calculate shipping costs for each method
        methods_with_cost = []
        for method in shipping_methods:
            cost = ShippingService.calculate_shipping_cost(method, summary.subtotal)
            methods_with_cost.append(
                {
                    "method": method,
                    "cost": cost,
                    "is_free": cost == 0 and method.cost > 0,
                    "total": summary.subtotal + cost,
                }
            )

        # Generate unique token for idempotency
        checkout_token = uuid.uuid4().hex
        request.session["checkout_token"] = checkout_token

        context = {
            "summary": summary,
            "addresses": addresses,
            "methods_with_cost": methods_with_cost,
            "checkout_token": checkout_token,
        }
        return render(request, self.template_name, context)

    def post(self, request):
        cart = CartService.get_cart_for_request(request)
        address_id = request.POST.get("address_id")
        shipping_method_id = request.POST.get("shipping_method_id")
        checkout_token = request.POST.get("checkout_token") or request.session.get(
            "checkout_token"
        )

        if not address_id:
            messages.error(request, "لطفاً آدرس تحویل را انتخاب کنید.")
            return redirect("orders:checkout")

        if not shipping_method_id:
            messages.error(request, "لطفاً روش ارسال را انتخاب کنید.")
            return redirect("orders:checkout")

        address = get_object_or_404(Address, pk=address_id, user=request.user)
        shipping_method = get_object_or_404(ShippingMethod, pk=shipping_method_id, is_active=True)

        if not checkout_token:
            checkout_token = uuid.uuid4().hex

        try:
            order = OrderService.create_from_cart(
                cart=cart,
                user=request.user,
                address=address,
                shipping_method=shipping_method,
                checkout_token=checkout_token,
            )
            request.session.pop("checkout_token", None)
            messages.success(
                request,
                f"سفارش شماره {order.order_number} با موفقیت ثبت شد."
                " ۳۰ دقیقه برای پرداخت فرصت دارید.",
            )
            return redirect("orders:detail", order_number=order.order_number)
        except ValidationError as err:
            msg = err.message if hasattr(err, "message") else str(err)
            messages.error(request, msg)
            return redirect("orders:checkout")


class OrderListView(LoginRequiredMixin, View):
    """List of orders belonging strictly to the authenticated user."""

    template_name = "orders/order_list.html"
    paginate_by = 10

    def get(self, request):
        orders_qs = (
            Order.objects.filter(user=request.user)
            .prefetch_related("lines")
            .order_by("-created_at")
        )

        paginator = Paginator(orders_qs, self.paginate_by)
        page_number = request.GET.get("page", 1)
        page_obj = paginator.get_page(page_number)

        context = {
            "page_obj": page_obj,
            "paginator": paginator,
            "orders": page_obj.object_list,
        }
        return render(request, self.template_name, context)


class OrderDetailView(LoginRequiredMixin, View):
    """
    Order details with item snapshots, address, status, and payment button.
    Guarantees IDOR prevention by filtering on user=request.user.
    """

    template_name = "orders/order_detail.html"

    def get(self, request, order_number):
        order = get_object_or_404(
            Order.objects.filter(user=request.user).prefetch_related(
                "lines",
                "payments",
            ),
            order_number=order_number,
        )

        lines = order.lines.all()
        payments = order.payments.all().order_by("-created_at")

        context = {
            "order": order,
            "lines": lines,
            "payments": payments,
            "can_pay": order.can_be_paid,
            "can_cancel": order.status == OrderStatus.PENDING_PAYMENT,
        }
        return render(request, self.template_name, context)


class OrderCancelView(LoginRequiredMixin, View):
    """
    Allow order owner to cancel their own PENDING_PAYMENT order via POST.

    Uses ``select_for_update`` inside an atomic transaction so concurrent
    payment verification cannot be overridden by a stale cancel click.
    """

    def get(self, request, order_number):
        return HttpResponseNotAllowed(["POST"], "لغو سفارش فقط با متد POST مجاز است.")

    def post(self, request, order_number):
        with transaction.atomic():
            order = get_object_or_404(
                Order.objects.select_for_update(),
                order_number=order_number,
                user=request.user,
            )

            if order.status != OrderStatus.PENDING_PAYMENT:
                messages.error(
                    request,
                    f"سفارش در وضعیت «{order.get_status_display()}» قابل لغو نیست.",
                )
                return redirect("orders:detail", order_number=order.order_number)

            if order.payments.filter(status=PaymentStatus.VERIFIED).exists():
                messages.error(
                    request,
                    "پرداخت این سفارش قبلاً تأیید شده است و امکان لغو آن وجود ندارد.",
                )
                return redirect("orders:detail", order_number=order.order_number)

            OrderService.transition(
                order,
                OrderStatus.CANCELLED,
                admin_notes="لغو سفارش توسط مشتری پیش از پرداخت.",
            )

        messages.info(
            request,
            f"سفارش {order.order_number} لغو شد و موجودی کالاها آزاد گردید.",
        )
        return redirect("orders:detail", order_number=order.order_number)
