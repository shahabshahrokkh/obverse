"""
Payment domain services for Mojanebi (Section 8).

Features:
- PaymentService.start: Initiates payment for a valid pending order.
- PaymentService.verify_callback: 3-phase verification flow.
  Phase A: Short transaction to set verifying status.
  Phase B: HTTP verify outside transaction with 10s timeout.
  Phase C: New transaction to update Payment and Order atomically.
- PaymentService.reverify_payment: Idempotent re-verification for unknown/stalled payments.
- Safe handling of race conditions between payment and order expiration (Section 8-6).
"""

import logging
from dataclasses import dataclass

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django.urls import reverse
from django.utils import timezone

from apps.core.ratelimit import RateLimiter
from apps.orders.models import Order, OrderStatus, StockMovement, StockMovementReason
from apps.orders.services import OrderService
from apps.payments.adapters.zarinpal import (
    ZarinPalAdapter,
    ZarinPalError,
    ZarinPalNetworkError,
)
from apps.payments.models import (
    ACTIVE_PAYMENT_STATUSES,
    Payment,
    PaymentStatus,
)
from apps.products.models import ProductVariant

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PaymentStartResult:
    """Result of initiating a payment."""

    payment: Payment
    payment_url: str


@dataclass(frozen=True)
class PaymentVerifyResult:
    """Result of verifying a payment callback."""

    payment: Payment
    status: str
    message: str
    is_success: bool
    ref_id: str = ""


class PaymentService:
    """Central payment processing service."""

    @classmethod
    def start(
        cls,
        *,
        order: Order,
        user,
        callback_url: str | None = None,
    ) -> PaymentStartResult:
        """
        Start payment flow for an order.

        1. Check order status (must be pending_payment and not expired).
        2. Check rate limit for user (Section 9-1).
        3. Check no active payment exists for order (UniqueConstraint enforced in DB too).
        4. Create Payment record in DB and commit.
        5. Contact ZarinPal to get authority.
        6. On success: update Payment to redirected, return StartPay URL.
        7. On failure: mark Payment as failed, raise ValidationError.
        """
        if order.status != OrderStatus.PENDING_PAYMENT:
            raise ValidationError(
                f"سفارش در وضعیت «{order.get_status_display()}» قابل پرداخت نیست.",
                code="order_not_payable",
            )

        if order.is_expired:
            raise ValidationError(
                "مهلت پرداخت این سفارش به پایان رسیده و رزرو موجودی منقضی شده است.",
                code="order_expired",
            )

        # Rate limiting per user (Section 9-1)
        if user and user.is_authenticated:
            rl = RateLimiter.check_payment_rate_limit(user.id)
            if not rl.allowed:
                raise ValidationError(
                    "تعداد درخواست‌های پرداخت شما بیش از حد مجاز است. لطفاً کمی بعد تلاش کنید.",
                    code="payment_rate_limited",
                )

        # Check existing active payment
        has_active = Payment.objects.filter(
            order=order,
            status__in=ACTIVE_PAYMENT_STATUSES,
        ).exists()
        if has_active:
            raise ValidationError(
                "یک پرداخت فعال برای این سفارش در حال پردازش است.",
                code="active_payment_exists",
            )

        if not callback_url:
            base_url = getattr(
                settings,
                "ZARINPAL_CALLBACK_BASE_URL",
                "http://localhost:8000",
            ).rstrip("/")
            path = reverse("payments:callback")
            callback_url = f"{base_url}{path}"

        # Step 4: Create Payment record in DB and commit
        payment = Payment.objects.create(
            order=order,
            amount_toman=order.total,
            status=PaymentStatus.INITIATED,
        )

        description = f"خرید از فروشگاه {settings.STORE_NAME_FA} — سفارش {order.order_number}"
        mobile = order.recipient_phone or (user.phone_number if user else "")
        email = user.email if (user and user.email) else ""

        # Step 5: Call gateway HTTP
        try:
            req_result = ZarinPalAdapter.request_payment(
                amount_toman=order.total,
                description=description,
                callback_url=callback_url,
                mobile=mobile,
                email=email,
            )
        except ZarinPalNetworkError as err:
            payment.status = PaymentStatus.FAILED
            payment.error_message = str(err)
            payment.save(update_fields=["status", "error_message", "updated_at"])
            raise ValidationError(
                "خطای موقت در ارتباط با درگاه پرداخت. لطفاً مجدداً تلاش کنید.",
                code="gateway_network_error",
            ) from err

        if req_result.success:
            payment.authority = req_result.authority
            payment.status = PaymentStatus.REDIRECTED
            payment.raw_request = req_result.raw_request or {}
            payment.raw_response = req_result.raw_response or {}
            payment.save(
                update_fields=[
                    "authority",
                    "status",
                    "raw_request",
                    "raw_response",
                    "updated_at",
                ]
            )
            logger.info(
                "Payment %s initiated for order %s with authority %s",
                payment.pk,
                order.order_number,
                payment.authority,
            )
            return PaymentStartResult(
                payment=payment,
                payment_url=req_result.payment_url,
            )

        # Gateway returned an error
        payment.status = PaymentStatus.FAILED
        payment.error_code = req_result.error_code
        payment.error_message = req_result.error_message
        payment.raw_request = req_result.raw_request or {}
        payment.raw_response = req_result.raw_response or {}
        payment.save(
            update_fields=[
                "status",
                "error_code",
                "error_message",
                "raw_request",
                "raw_response",
                "updated_at",
            ]
        )
        logger.warning(
            "Payment request failed for order %s: code=%s msg=%s",
            order.order_number,
            req_result.error_code,
            req_result.error_message,
        )
        raise ValidationError(
            f"خطا در ایجاد تراکنش پرداخت: {req_result.error_message}",
            code="gateway_rejected",
        )

    @classmethod
    def verify_callback(
        cls,
        *,
        authority: str,
        status_param: str,
    ) -> PaymentVerifyResult:
        """
        Handle callback from payment gateway (Section 8).

        Does NOT require user login (session could be lost in gateway redirect).
        Executes strict 3-phase verification without holding DB locks during HTTP.
        """
        if not authority:
            raise ValidationError("شناسه پیگیری (Authority) ارسال نشده است.")

        payment = Payment.objects.select_related("order").filter(authority=authority).first()
        if not payment:
            raise ValidationError("تراکنش پرداخت با این شناسه یافت نشد.")

        # If user cancelled on the gateway
        if status_param != "OK":
            if payment.status in (PaymentStatus.INITIATED, PaymentStatus.REDIRECTED):
                payment.status = PaymentStatus.CANCELLED
                payment.error_message = "پرداخت توسط کاربر در درگاه لغو شد."
                payment.save(update_fields=["status", "error_message", "updated_at"])
                logger.info(
                    "Payment %s cancelled by user for order %s",
                    payment.pk,
                    payment.order.order_number,
                )

            return PaymentVerifyResult(
                payment=payment,
                status=PaymentStatus.CANCELLED,
                message="پرداخت لغو شد. می‌توانید مجدداً اقدام به پرداخت نمایید.",
                is_success=False,
            )

        # ── 3-Phase Verification ──
        return cls._execute_three_phase_verify(payment)

    @classmethod
    def reverify_payment(cls, payment: Payment) -> PaymentVerifyResult:
        """
        Re-verify an unknown or stalled payment.
        Used by management commands and admin action.
        """
        return cls._execute_three_phase_verify(payment, is_reverify=True)

    @classmethod
    def _execute_three_phase_verify(
        cls,
        payment: Payment,
        *,
        is_reverify: bool = False,
    ) -> PaymentVerifyResult:
        """
        Execute the 3-phase verification protocol (Section 8-4).

        Phase A: Short transaction to set status to 'verifying'.
        Phase B: HTTP verify outside transaction (no DB lock, 10s timeout).
        Phase C: New transaction to update Payment and Order atomically.
        """
        # ── Phase A (Short transaction) ─────────────────────────
        with transaction.atomic():
            locked_payment = Payment.objects.select_for_update().get(pk=payment.pk)

            # Idempotency: already verified
            if locked_payment.status == PaymentStatus.VERIFIED:
                logger.info("Payment %s is already verified (idempotent).", locked_payment.pk)
                return PaymentVerifyResult(
                    payment=locked_payment,
                    status=PaymentStatus.VERIFIED,
                    message="پرداخت قبلاً با موفقیت تأیید شده است.",
                    is_success=True,
                    ref_id=locked_payment.ref_id,
                )

            # Another process is verifying right now
            if locked_payment.status == PaymentStatus.VERIFYING and not is_reverify:
                now = timezone.now()
                # If started within the last 5 minutes, consider it in progress
                if (
                    locked_payment.verify_started_at
                    and (now - locked_payment.verify_started_at).total_seconds() < 300
                ):
                    return PaymentVerifyResult(
                        payment=locked_payment,
                        status=PaymentStatus.VERIFYING,
                        message="تراکنش در حال بررسی است. لطفاً شکیبا باشید.",
                        is_success=False,
                    )

            if locked_payment.status in (
                PaymentStatus.INITIATED,
                PaymentStatus.REDIRECTED,
                PaymentStatus.UNKNOWN,
                PaymentStatus.VERIFYING,
            ):
                locked_payment.status = PaymentStatus.VERIFYING
                locked_payment.verify_started_at = timezone.now()
                locked_payment.save(update_fields=["status", "verify_started_at", "updated_at"])
            else:
                raise ValidationError(
                    f"وضعیت تراکنش «{locked_payment.get_status_display()}» قابل تأیید نیست.",
                    code="payment_closed",
                )

        # ── Phase B (Outside transaction, NO DB LOCK) ───────────
        network_error = None
        verify_result = None

        try:
            verify_result = ZarinPalAdapter.verify_payment(
                amount_toman=locked_payment.amount_toman,
                authority=locked_payment.authority,
            )
        except ZarinPalNetworkError as err:
            network_error = str(err)
            logger.error("Phase B network error for payment %s: %s", locked_payment.pk, err)
        except ZarinPalError as err:
            logger.error("Phase B gateway error for payment %s: %s", locked_payment.pk, err)
            network_error = str(err)

        # ── Phase C (New transaction) ───────────────────────────
        with transaction.atomic():
            payment_c = (
                Payment.objects.select_for_update()
                .select_related("order")
                .get(pk=locked_payment.pk)
            )

            # Race check: verified concurrently while B ran
            if payment_c.status == PaymentStatus.VERIFIED:
                return PaymentVerifyResult(
                    payment=payment_c,
                    status=PaymentStatus.VERIFIED,
                    message="پرداخت با موفقیت تأیید شد.",
                    is_success=True,
                    ref_id=payment_c.ref_id,
                )

            # Case 1: Network error or timeout -> UNKNOWN (Section 8-4)
            if network_error is not None or verify_result is None:
                payment_c.status = PaymentStatus.UNKNOWN
                payment_c.error_message = (
                    f"خطای شبکه در تأیید: {network_error or 'عدم دریافت پاسخ'}"
                )
                payment_c.save(update_fields=["status", "error_message", "updated_at"])
                logger.warning(
                    "Payment %s marked as UNKNOWN due to network error.",
                    payment_c.pk,
                )
                return PaymentVerifyResult(
                    payment=payment_c,
                    status=PaymentStatus.UNKNOWN,
                    message=(
                        "نتیجه تراکنش به دلیل اختلال شبکه نامعلوم است. "
                        "سامانه به صورت خودکار وضعیت را بررسی خواهد کرد."
                    ),
                    is_success=False,
                )

            # Case 2: Gateway Success (code 100 or 101)
            if verify_result.success:
                payment_c.status = PaymentStatus.VERIFIED
                payment_c.ref_id = verify_result.ref_id
                payment_c.card_pan = verify_result.card_pan
                payment_c.card_hash = verify_result.card_hash
                payment_c.verified_at = timezone.now()
                payment_c.error_code = None
                payment_c.error_message = ""
                payment_c.raw_request = verify_result.raw_request or {}
                payment_c.raw_response = verify_result.raw_response or {}
                payment_c.save(
                    update_fields=[
                        "status",
                        "ref_id",
                        "card_pan",
                        "card_hash",
                        "verified_at",
                        "error_code",
                        "error_message",
                        "raw_request",
                        "raw_response",
                        "updated_at",
                    ]
                )

                # Order state transition (Section 8-5 & 8-6)
                order = Order.objects.select_for_update().get(pk=payment_c.order_id)
                cls._handle_order_on_payment_success(order, payment_c)

                return PaymentVerifyResult(
                    payment=payment_c,
                    status=PaymentStatus.VERIFIED,
                    message="پرداخت با موفقیت انجام شد.",
                    is_success=True,
                    ref_id=payment_c.ref_id,
                )

            # Case 3: Gateway Failure (code != 100 and != 101)
            payment_c.status = PaymentStatus.FAILED
            payment_c.error_code = verify_result.error_code
            payment_c.error_message = verify_result.error_message
            payment_c.raw_request = verify_result.raw_request or {}
            payment_c.raw_response = verify_result.raw_response or {}
            payment_c.save(
                update_fields=[
                    "status",
                    "error_code",
                    "error_message",
                    "raw_request",
                    "raw_response",
                    "updated_at",
                ]
            )
            logger.info(
                "Payment %s failed verification: code=%s msg=%s",
                payment_c.pk,
                verify_result.error_code,
                verify_result.error_message,
            )
            return PaymentVerifyResult(
                payment=payment_c,
                status=PaymentStatus.FAILED,
                message=f"تأیید پرداخت ناموفق بود: {verify_result.error_message}",
                is_success=False,
            )

    @classmethod
    def _handle_order_on_payment_success(
        cls,
        order: Order,
        payment: Payment,
    ) -> None:
        """
        Transition order upon verified payment (Section 8-5 & 8-6).

        Handles the race condition where the order expired while payment was in progress.
        """
        # Normal path: order is still pending_payment and not expired
        if order.status == OrderStatus.PENDING_PAYMENT and not order.is_expired:
            OrderService.transition(order, OrderStatus.PAID)
            logger.info("Order %s transitioned to PAID.", order.order_number)
            return

        # Race condition (Section 8-6):
        # Order expired or reservation ended, but payment succeeded!
        # Try to re-reserve stock:
        lines = list(order.lines.select_related("variant").all())
        variant_ids = [line.variant_id for line in lines]

        locked_variants = {
            v.id: v
            for v in ProductVariant.objects.select_for_update()
            .filter(id__in=variant_ids)
            .order_by("id")
        }

        can_fulfill = all(
            locked_variants[line.variant_id].stock >= line.quantity for line in lines
        )

        if can_fulfill:
            # Re-deduct stock and transition order
            for line in lines:
                ProductVariant.objects.filter(pk=line.variant_id).update(
                    stock=F("stock") - line.quantity
                )
                StockMovement.objects.create(
                    variant=line.variant,
                    delta=-line.quantity,
                    reason=StockMovementReason.RESERVE,
                    order=order,
                    note=f"تخصیص مجدد پس از تأخیر پرداخت سفارش {order.order_number}",
                )

            if order.status == OrderStatus.PENDING_PAYMENT:
                OrderService.transition(order, OrderStatus.PAID)
            elif order.status == OrderStatus.EXPIRED:
                # Expired -> payment_review -> processing
                OrderService.transition(
                    order,
                    OrderStatus.PAYMENT_REVIEW,
                    admin_notes="پرداخت پس از انقضا انجام شد و کالا با موفقیت مجدداً تخصیص یافت.",
                )
                OrderService.transition(
                    order,
                    OrderStatus.PROCESSING,
                    admin_notes="کالا تأمین و سفارش در حال پردازش است.",
                )
            logger.info(
                "Order %s stock re-allocated successfully after payment.",
                order.order_number,
            )
        else:
            # Cannot fulfill stock! Order MUST become payment_review_required (Section 7-6, 8-6)
            logger.critical(
                "Order %s payment verified but stock cannot be fulfilled. "
                "Moving to PAYMENT_REVIEW.",
                order.order_number,
            )
            OrderService.transition(
                order,
                OrderStatus.PAYMENT_REVIEW,
                admin_notes=(
                    f"پرداخت با کد رهگیری {payment.ref_id} تأیید شد "
                    "اما به دلیل انقضای سفارش و اتمام موجودی، کالا قابل تخصیص نیست. "
                    "نیازمند تأمین کالا یا استرداد وجه."
                ),
            )
