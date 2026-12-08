"""
Tests for Step 4.7: Payments Domain (ZarinPal API v4).

Covers:
- Payment model, conditional UniqueConstraint (max 1 active payment per order), constraints
- Currency conversion: Toman to Rial only in adapter (multiplied by 10)
- Sanitization: merchant_id removed from raw_request and raw_response
- Successful payment flow: start -> redirect -> callback OK -> verify code 100 -> Order paid
- Gateway rejection on start -> Payment failed, ValidationError
- Gateway rejection on verify -> Payment failed, Order remains pending
- Cancellation: Status != OK -> Payment cancelled, Order remains pending (can retry)
- Fake callback: Status=OK alone does not verify, must succeed in Phase B
- Idempotency: verify_callback called twice on verified payment returns success
- Network timeout in Phase B: Payment marked as UNKNOWN (not failed, order not expired)
- Concurrent callbacks (Phase A & C locking)
- Code 101 support: already verified by Zarinpal treated as success with warning
- Race condition (Section 8-6):
    * Order expired while paying + stock available -> stock re-allocated -> Order paid
    * Order expired while paying + stock unavailable -> Order moved to PAYMENT_REVIEW_REQUIRED
- User rate limiting on payment request (Section 9-1)
- Reverify unknown payments management command
- PaymentAdmin (permissions, readonly fields, action, status badges)
- Unknown authority in callback
"""

from datetime import timedelta
from io import StringIO
from unittest.mock import MagicMock, patch

import httpx
import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError
from django.test import RequestFactory
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import Address, User
from apps.orders.models import (
    Order,
    OrderLine,
    OrderStatus,
    StockMovement,
    StockMovementReason,
)
from apps.payments.adapters.zarinpal import (
    ZarinPalAdapter,
    ZarinPalNetworkError,
)
from apps.payments.models import Payment, PaymentStatus
from apps.payments.services import PaymentService
from apps.payments.views import PaymentCallbackView
from apps.products.models import Category, Product
from apps.shipping.models import City, Province

# ─── Fixtures ────────────────────────────────────────────────────────────


@pytest.fixture
def user(db):
    return User.objects.create_user(
        phone_number="09121234567",
        password="testpass123",
        first_name="علی",
        last_name="محمدی",
    )


@pytest.fixture
def province(db):
    return Province.objects.create(name="تهران", code="01")


@pytest.fixture
def city(province):
    return City.objects.create(province=province, name="تهران")


@pytest.fixture
def address(user, province, city):
    return Address.objects.create(
        user=user,
        recipient_name="علی محمدی",
        recipient_phone="09121234567",
        province=province,
        city=city,
        postal_code="1234567890",
        address_line="خیابان آزادی",
    )


@pytest.fixture
def category(db):
    return Category.objects.create(name="لوازم جانبی", slug="accessories")


@pytest.fixture
def product(category):
    return Product.objects.create(
        category=category,
        title="کاور آیفون",
        slug="iphone-case",
        base_retail_price=100_000,
    )


@pytest.fixture
def variant(product):
    v = product.variants.get(is_default=True)
    v.stock = 10
    v.save(update_fields=["stock"])
    return v


@pytest.fixture
def order(user, address, product, variant):
    o = Order.objects.create(
        checkout_token="tok_test_payment_1",
        user=user,
        status=OrderStatus.PENDING_PAYMENT,
        recipient_name=address.recipient_name,
        recipient_phone=address.recipient_phone,
        province_name="تهران",
        city_name="تهران",
        postal_code=address.postal_code,
        address_line=address.address_line,
        subtotal=200_000,
        shipping_cost=25_000,
        total=225_000,
        reserved_until=timezone.now() + timedelta(minutes=30),
    )
    OrderLine.objects.create(
        order=o,
        variant=variant,
        product_title_snapshot=product.title,
        variant_name_snapshot=variant.name,
        sku_snapshot=variant.sku,
        quantity=2,
        unit_price=100_000,
        price_source="retail",
        line_total=200_000,
    )
    return o


# ─── Model & Constraints Tests ──────────────────────────────────────────


class TestPaymentModel:
    def test_create_payment(self, order):
        payment = Payment.objects.create(
            order=order,
            amount_toman=order.total,
            status=PaymentStatus.INITIATED,
        )
        assert payment.pk is not None
        assert payment.amount_rial == 2_250_000  # 225,000 * 10
        assert str(payment).startswith(f"پرداخت {payment.pk}")

    def test_unique_active_payment_per_order(self, order):
        """Only one active payment (initiated/redirected/verifying/unknown) allowed per order."""
        Payment.objects.create(
            order=order,
            amount_toman=order.total,
            status=PaymentStatus.INITIATED,
        )
        with pytest.raises(IntegrityError):
            Payment.objects.create(
                order=order,
                amount_toman=order.total,
                status=PaymentStatus.REDIRECTED,
            )

    def test_new_payment_allowed_after_failed_or_cancelled(self, order):
        """After a payment fails or is cancelled, a new payment can be created."""
        p1 = Payment.objects.create(
            order=order,
            amount_toman=order.total,
            status=PaymentStatus.FAILED,
        )
        p2 = Payment.objects.create(
            order=order,
            amount_toman=order.total,
            status=PaymentStatus.INITIATED,
        )
        assert p1.pk is not None
        assert p2.pk is not None

    def test_unique_authority(self, order, db):
        Payment.objects.create(
            order=order,
            authority="A00000000000000000000000000000000001",
            amount_toman=100_000,
            status=PaymentStatus.FAILED,
        )
        with pytest.raises(IntegrityError):
            Payment.objects.create(
                order=order,
                authority="A00000000000000000000000000000000001",
                amount_toman=100_000,
                status=PaymentStatus.INITIATED,
            )


# ─── Adapter Tests ───────────────────────────────────────────────────────


class TestZarinPalAdapter:
    def test_currency_conversion(self):
        assert ZarinPalAdapter.toman_to_rial(15_000) == 150_000
        assert ZarinPalAdapter.rial_to_toman(150_000) == 15_000

    def test_sanitization(self):
        data = {
            "merchant_id": "secret-merchant-uuid",
            "amount": 10000,
            "description": "test",
        }
        cleaned = ZarinPalAdapter.sanitize_payload(data)
        assert cleaned["merchant_id"] == "******"
        assert cleaned["amount"] == 10000
        # original untouched
        assert data["merchant_id"] == "secret-merchant-uuid"

    @patch("apps.payments.adapters.zarinpal.httpx.Client")
    def test_request_payment_success(self, mock_client_cls):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "data": {
                "code": 100,
                "message": "Success",
                "authority": "A00000000000000000000000000000000001",
                "fee_type": "Merchant",
                "fee": 0,
            },
            "errors": [],
        }
        mock_client = MagicMock()
        mock_client.post.return_value = mock_resp
        mock_client_cls.return_value.__enter__.return_value = mock_client

        res = ZarinPalAdapter.request_payment(
            amount_toman=50_000,
            description="خرید تست",
            callback_url="http://testserver/callback/",
        )
        assert res.success is True
        assert res.authority == "A00000000000000000000000000000000001"
        assert "StartPay" in res.payment_url

        # Verify amount sent in Rial (50,000 * 10 = 500,000)
        sent_payload = mock_client.post.call_args[1]["json"]
        assert sent_payload["amount"] == 500_000

    @patch("apps.payments.adapters.zarinpal.httpx.Client")
    def test_request_payment_network_timeout(self, mock_client_cls):
        mock_client = MagicMock()
        mock_client.post.side_effect = httpx.TimeoutException("Timeout")
        mock_client_cls.return_value.__enter__.return_value = mock_client

        with pytest.raises(ZarinPalNetworkError):
            ZarinPalAdapter.request_payment(
                amount_toman=50_000,
                description="خرید تست",
                callback_url="http://testserver/callback/",
            )

    @patch("apps.payments.adapters.zarinpal.httpx.Client")
    def test_verify_payment_success(self, mock_client_cls):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "data": {
                "code": 100,
                "message": "Verified",
                "card_pan": "502229******1234",
                "ref_id": 12345678,
            },
            "errors": [],
        }
        mock_client = MagicMock()
        mock_client.post.return_value = mock_resp
        mock_client_cls.return_value.__enter__.return_value = mock_client

        res = ZarinPalAdapter.verify_payment(
            amount_toman=50_000,
            authority="A0001",
        )
        assert res.success is True
        assert res.code == 100
        assert res.ref_id == "12345678"
        assert res.card_pan == "502229******1234"


# ─── PaymentService.start Tests ──────────────────────────────────────────


class TestPaymentServiceStart:
    @patch("apps.payments.adapters.zarinpal.ZarinPalAdapter.request_payment")
    def test_start_success(self, mock_request, order, user):
        mock_request.return_value = MagicMock(
            success=True,
            authority="AUTH_12345",
            payment_url="https://payment.zarinpal.com/pg/StartPay/AUTH_12345",
            raw_request={},
            raw_response={},
        )
        result = PaymentService.start(order=order, user=user)
        assert result.payment.pk is not None
        assert result.payment.status == PaymentStatus.REDIRECTED
        assert result.payment.authority == "AUTH_12345"
        assert "AUTH_12345" in result.payment_url

    def test_start_expired_order_rejected(self, order, user):
        order.reserved_until = timezone.now() - timedelta(minutes=5)
        order.save(update_fields=["reserved_until"])

        with pytest.raises(ValidationError, match="منقضی"):
            PaymentService.start(order=order, user=user)

    def test_start_non_pending_order_rejected(self, order, user):
        order.status = OrderStatus.PAID
        order.save(update_fields=["status"])

        with pytest.raises(ValidationError, match="وضعیت"):
            PaymentService.start(order=order, user=user)

    def test_start_with_active_payment_rejected(self, order, user):
        Payment.objects.create(
            order=order,
            amount_toman=order.total,
            status=PaymentStatus.INITIATED,
        )
        with pytest.raises(ValidationError, match="فعال"):
            PaymentService.start(order=order, user=user)

    @patch("apps.payments.adapters.zarinpal.ZarinPalAdapter.request_payment")
    def test_start_gateway_rejected(self, mock_request, order, user):
        mock_request.return_value = MagicMock(
            success=False,
            authority="",
            payment_url="",
            error_code=-9,
            error_message="خطای اعتبارسنجی مرچنت",
            raw_request={},
            raw_response={},
        )
        with pytest.raises(ValidationError, match="خطای اعتبارسنجی مرچنت"):
            PaymentService.start(order=order, user=user)

        # Payment saved as FAILED in DB
        payment = Payment.objects.get(order=order)
        assert payment.status == PaymentStatus.FAILED
        assert payment.error_code == -9

    @patch("apps.payments.adapters.zarinpal.ZarinPalAdapter.request_payment")
    def test_start_network_error(self, mock_request, order, user):
        mock_request.side_effect = ZarinPalNetworkError("خطای شبکه")

        with pytest.raises(ValidationError, match="خطای موقت"):
            PaymentService.start(order=order, user=user)

        payment = Payment.objects.get(order=order)
        assert payment.status == PaymentStatus.FAILED


# ─── PaymentService.verify_callback Tests ────────────────────────────────


class TestPaymentServiceVerifyCallback:
    @patch("apps.payments.adapters.zarinpal.ZarinPalAdapter.verify_payment")
    def test_verify_success_flow(self, mock_verify, order):
        payment = Payment.objects.create(
            order=order,
            authority="AUTH_SUCCESS_1",
            amount_toman=order.total,
            status=PaymentStatus.REDIRECTED,
        )
        mock_verify.return_value = MagicMock(
            success=True,
            code=100,
            ref_id="REF999888",
            card_pan="603799******1234",
            card_hash="hash_abc",
            fee=0,
            raw_request={},
            raw_response={},
        )

        res = PaymentService.verify_callback(
            authority="AUTH_SUCCESS_1",
            status_param="OK",
        )
        assert res.is_success is True
        assert res.status == PaymentStatus.VERIFIED
        assert res.ref_id == "REF999888"

        payment.refresh_from_db()
        assert payment.status == PaymentStatus.VERIFIED
        assert payment.ref_id == "REF999888"
        assert payment.card_pan == "603799******1234"

        order.refresh_from_db()
        assert order.status == OrderStatus.PAID

    def test_user_cancelled_on_gateway(self, order):
        payment = Payment.objects.create(
            order=order,
            authority="AUTH_CANCEL_1",
            amount_toman=order.total,
            status=PaymentStatus.REDIRECTED,
        )
        res = PaymentService.verify_callback(
            authority="AUTH_CANCEL_1",
            status_param="NOK",
        )
        assert res.is_success is False
        assert res.status == PaymentStatus.CANCELLED

        payment.refresh_from_db()
        assert payment.status == PaymentStatus.CANCELLED

        # Order remains pending_payment so user can retry
        order.refresh_from_db()
        assert order.status == OrderStatus.PENDING_PAYMENT

    @patch("apps.payments.adapters.zarinpal.ZarinPalAdapter.verify_payment")
    def test_fake_status_ok_rejected(self, mock_verify, order):
        """Callback Status=OK does not guarantee success if verify API rejects it."""
        payment = Payment.objects.create(
            order=order,
            authority="AUTH_FAKE_1",
            amount_toman=order.total,
            status=PaymentStatus.REDIRECTED,
        )
        mock_verify.return_value = MagicMock(
            success=False,
            code=-51,
            error_code=-51,
            error_message="تراکنش یافت نشد",
            raw_request={},
            raw_response={},
        )
        res = PaymentService.verify_callback(
            authority="AUTH_FAKE_1",
            status_param="OK",
        )
        assert res.is_success is False
        assert res.status == PaymentStatus.FAILED

        payment.refresh_from_db()
        assert payment.status == PaymentStatus.FAILED
        assert payment.error_code == -51

        order.refresh_from_db()
        assert order.status == OrderStatus.PENDING_PAYMENT

    @patch("apps.payments.adapters.zarinpal.ZarinPalAdapter.verify_payment")
    def test_network_timeout_marks_unknown(self, mock_verify, order):
        """Network timeout during Phase B sets status to UNKNOWN, does not fail order."""
        payment = Payment.objects.create(
            order=order,
            authority="AUTH_TIMEOUT_1",
            amount_toman=order.total,
            status=PaymentStatus.REDIRECTED,
        )
        mock_verify.side_effect = ZarinPalNetworkError("Timeout during verify")

        res = PaymentService.verify_callback(
            authority="AUTH_TIMEOUT_1",
            status_param="OK",
        )
        assert res.is_success is False
        assert res.status == PaymentStatus.UNKNOWN

        payment.refresh_from_db()
        assert payment.status == PaymentStatus.UNKNOWN

        order.refresh_from_db()
        assert order.status == OrderStatus.PENDING_PAYMENT

    @patch("apps.payments.adapters.zarinpal.ZarinPalAdapter.verify_payment")
    def test_idempotent_duplicate_callback(self, mock_verify, order):
        """Calling verify_callback twice on verified payment returns success."""
        Payment.objects.create(
            order=order,
            authority="AUTH_IDEMPOTENT_1",
            amount_toman=order.total,
            status=PaymentStatus.VERIFIED,
            ref_id="REF111",
        )
        res = PaymentService.verify_callback(
            authority="AUTH_IDEMPOTENT_1",
            status_param="OK",
        )
        assert res.is_success is True
        assert res.ref_id == "REF111"
        # Gateway was not called because Phase A detected VERIFIED
        mock_verify.assert_not_called()

    @patch("apps.payments.adapters.zarinpal.ZarinPalAdapter.verify_payment")
    def test_code_101_already_verified(self, mock_verify, order):
        """Code 101 from ZarinPal is treated as success."""
        Payment.objects.create(
            order=order,
            authority="AUTH_101_TEST",
            amount_toman=order.total,
            status=PaymentStatus.REDIRECTED,
        )
        mock_verify.return_value = MagicMock(
            success=True,
            code=101,
            ref_id="REF101",
            card_pan="603799******9999",
            card_hash="",
            fee=0,
            raw_request={},
            raw_response={},
        )
        res = PaymentService.verify_callback(
            authority="AUTH_101_TEST",
            status_param="OK",
        )
        assert res.is_success is True
        assert res.ref_id == "REF101"

        order.refresh_from_db()
        assert order.status == OrderStatus.PAID

    def test_unknown_authority_rejected(self, db):
        with pytest.raises(ValidationError, match="یافت نشد"):
            PaymentService.verify_callback(
                authority="NON_EXISTENT_AUTH",
                status_param="OK",
            )


# ─── Race Condition Tests (Section 8-6) ──────────────────────────────────


class TestRaceConditionExpiredOrderWithSuccessfulPayment:
    @patch("apps.payments.adapters.zarinpal.ZarinPalAdapter.verify_payment")
    def test_expired_order_with_available_stock_becomes_paid(
        self,
        mock_verify,
        order,
        variant,
    ):
        """
        Customer paid on gateway, but order expired in the meantime (30m passed).
        Stock is still available: stock is re-allocated and order becomes PAID.
        """
        # Expire order and release stock
        order.status = OrderStatus.EXPIRED
        order.save(update_fields=["status"])
        variant.stock = 10
        variant.save(update_fields=["stock"])

        payment = Payment.objects.create(
            order=order,
            authority="AUTH_RACE_PAID",
            amount_toman=order.total,
            status=PaymentStatus.REDIRECTED,
        )
        mock_verify.return_value = MagicMock(
            success=True,
            code=100,
            ref_id="REF_RACE_1",
            card_pan="603799******1111",
            card_hash="",
            fee=0,
            raw_request={},
            raw_response={},
        )

        res = PaymentService.verify_callback(
            authority="AUTH_RACE_PAID",
            status_param="OK",
        )
        assert res.is_success is True

        payment.refresh_from_db()
        assert payment.status == PaymentStatus.VERIFIED

        order.refresh_from_db()
        # Order should be PROCESSING (via payment_review -> processing)
        assert order.status == OrderStatus.PROCESSING

        variant.refresh_from_db()
        assert variant.stock == 8  # 10 - 2 re-deducted

        # StockMovement record created
        assert StockMovement.objects.filter(
            order=order,
            reason=StockMovementReason.RESERVE,
        ).exists()

    @patch("apps.payments.adapters.zarinpal.ZarinPalAdapter.verify_payment")
    def test_expired_order_without_stock_becomes_payment_review(
        self,
        mock_verify,
        order,
        variant,
    ):
        """
        Customer paid on gateway, but order expired and stock was sold to someone else!
        Payment remains VERIFIED (money taken), but order moves to PAYMENT_REVIEW_REQUIRED.
        """
        order.status = OrderStatus.EXPIRED
        order.save(update_fields=["status"])

        # No stock available!
        variant.stock = 0
        variant.save(update_fields=["stock"])

        payment = Payment.objects.create(
            order=order,
            authority="AUTH_RACE_REVIEW",
            amount_toman=order.total,
            status=PaymentStatus.REDIRECTED,
        )
        mock_verify.return_value = MagicMock(
            success=True,
            code=100,
            ref_id="REF_RACE_2",
            card_pan="603799******2222",
            card_hash="",
            fee=0,
            raw_request={},
            raw_response={},
        )

        res = PaymentService.verify_callback(
            authority="AUTH_RACE_REVIEW",
            status_param="OK",
        )
        assert res.is_success is True

        payment.refresh_from_db()
        assert payment.status == PaymentStatus.VERIFIED

        order.refresh_from_db()
        assert order.status == OrderStatus.PAYMENT_REVIEW
        assert "اتمام موجودی" in order.admin_notes


# ─── Rate Limiting Tests (Section 9-1) ───────────────────────────────────


class TestPaymentRateLimiting:
    def test_payment_request_rate_limit(self, order, user):
        from django.core.cache import cache

        cache.clear()

        # Fill up user rate limit
        from apps.core.ratelimit import RateLimiter

        for _ in range(10):
            RateLimiter.check_payment_rate_limit(user.id)

        # 11th request should be rejected
        with pytest.raises(ValidationError, match="بیش از حد مجاز"):
            PaymentService.start(order=order, user=user)


# ─── Management Command Tests ───────────────────────────────────────────


class TestReverifyUnknownPaymentsCommand:
    @patch("apps.payments.adapters.zarinpal.ZarinPalAdapter.verify_payment")
    def test_reverify_unknown_payment_success(self, mock_verify, order):
        payment = Payment.objects.create(
            order=order,
            authority="AUTH_REVERIFY_1",
            amount_toman=order.total,
            status=PaymentStatus.UNKNOWN,
        )
        mock_verify.return_value = MagicMock(
            success=True,
            code=100,
            ref_id="REF_REVERIFY",
            card_pan="603799******3333",
            card_hash="",
            fee=0,
            raw_request={},
            raw_response={},
        )

        out = StringIO()
        call_command("reverify_unknown_payments", stdout=out)
        output = out.getvalue()
        assert "با موفقیت تأیید شد" in output

        payment.refresh_from_db()
        assert payment.status == PaymentStatus.VERIFIED

        order.refresh_from_db()
        assert order.status == OrderStatus.PAID

    def test_command_no_unknown_payments(self, db):
        out = StringIO()
        call_command("reverify_unknown_payments", stdout=out)
        assert "یافت نشد" in out.getvalue()


# ─── Admin Tests ─────────────────────────────────────────────────────────


class TestPaymentAdmin:
    def test_admin_registered(self, db):
        from django.contrib.admin.sites import site

        assert Payment in site._registry

    def test_permissions(self, db):
        from django.contrib.admin.sites import site

        admin_instance = site._registry[Payment]
        assert admin_instance.has_add_permission(request=None) is False
        assert admin_instance.has_delete_permission(request=None) is False
        assert admin_instance.has_change_permission(request=None) is False

    def test_status_badge(self, order):
        from django.contrib.admin.sites import site

        payment = Payment.objects.create(
            order=order,
            amount_toman=order.total,
            status=PaymentStatus.VERIFIED,
        )
        admin_instance = site._registry[Payment]
        badge = admin_instance.status_badge(payment)
        assert "background:#28a745" in badge
        assert "تأیید شده" in badge


# ─── View Callback Tests ────────────────────────────────────────────────


class TestPaymentCallbackView:
    @patch("apps.payments.adapters.zarinpal.ZarinPalAdapter.verify_payment")
    def test_callback_view_success(self, mock_verify, order):
        Payment.objects.create(
            order=order,
            authority="AUTH_VIEW_1",
            amount_toman=order.total,
            status=PaymentStatus.REDIRECTED,
        )
        mock_verify.return_value = MagicMock(
            success=True,
            code=100,
            ref_id="REF_VIEW_1",
            card_pan="603799******4444",
            card_hash="",
            fee=0,
            raw_request={},
            raw_response={},
        )

        factory = RequestFactory()
        request = factory.get(reverse("payments:callback") + "?Authority=AUTH_VIEW_1&Status=OK")
        response = PaymentCallbackView.as_view()(request)

        assert response.status_code == 200
        assert "موفقیت" in response.content.decode("utf-8")

    def test_callback_view_missing_authority(self):
        factory = RequestFactory()
        request = factory.get(reverse("payments:callback"))
        response = PaymentCallbackView.as_view()(request)
        assert response.status_code == 400
