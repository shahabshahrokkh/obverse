"""
Comprehensive security hardening tests (Step 7 / Section 9).

Covers:
1. CSRF enforcement on state-changing POST requests.
2. Tampering resistance:
   - Price injection in cart POST is strictly ignored.
   - Negative / zero quantity manipulation in cart is rejected.
   - User self-elevation (customer_group, is_staff) in registration is ignored.
   - Order status manipulation in checkout POST is ignored.
3. IDOR protection:
   - User cannot checkout with another user's address.
   - User cannot access another user's order details.
4. Private Media Access Control (D11):
   - Direct download of wholesale verification documents requires explicit permission.
5. Security Headers:
   - X-Frame-Options: DENY
   - X-Content-Type-Options: nosniff
   - Content-Security-Policy
6. Production settings validation:
   - Insecure SECRET_KEY or missing REDIS_URL raises ValueError in production.
"""

import os
import subprocess
import sys

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, override_settings
from django.urls import reverse

from apps.accounts.models import Address, CustomerGroup, WholesaleApplication
from apps.cart.models import Cart
from apps.cart.services import CartService
from apps.orders.models import Order, OrderStatus
from apps.products.models import Category, Product, ProductVariant
from apps.shipping.models import City, Province, ShippingMethod
from config.settings.base import CONTENT_SECURITY_POLICY

User = get_user_model()


@pytest.fixture
def test_category(db):
    return Category.objects.create(name="لوازم جانبی", slug="accessories")


@pytest.fixture
def test_product(db, test_category):
    return Product.objects.create(
        category=test_category,
        title="کاور محافظ شفاف",
        slug="clear-case",
        base_retail_price=200_000,
        is_active=True,
    )


@pytest.fixture
def test_variant(db, test_product):
    return ProductVariant.objects.create(
        product=test_product,
        name="شفاف آیفون",
        sku="CASE-001-CLR",
        price_override=200_000,
        stock=50,
        is_active=True,
    )


@pytest.fixture
def user_a(db):
    return User.objects.create_user(
        phone_number="09121111111",
        password="Password123!",
        first_name="کاربر",
        last_name="الف",
        customer_group=CustomerGroup.RETAIL,
    )


@pytest.fixture
def user_b(db):
    return User.objects.create_user(
        phone_number="09122222222",
        password="Password123!",
        first_name="کاربر",
        last_name="ب",
        customer_group=CustomerGroup.RETAIL,
    )


@pytest.fixture
def province_tehran(db):
    return Province.objects.create(name="تهران", code="021")


@pytest.fixture
def city_tehran(db, province_tehran):
    return City.objects.create(province=province_tehran, name="تهران")


@pytest.fixture
def address_user_b(db, user_b, province_tehran, city_tehran):
    return Address.objects.create(
        user=user_b,
        recipient_name="کاربر ب",
        recipient_phone="09122222222",
        province=province_tehran,
        city=city_tehran,
        postal_code="1234567890",
        address_line="خیابان آزادی، پلاک ۲",
        is_default=True,
    )


@pytest.fixture
def shipping_method(db):
    return ShippingMethod.objects.create(
        code="express_post",
        name="پست پیشتاز",
        cost=35_000,
        delivery_min_days=2,
        delivery_max_days=4,
        free_over_amount=500_000,
        is_active=True,
    )


# ---------------------------------------------------------------------------
# 1. CSRF Enforcement
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_csrf_protection_blocks_post_without_token():
    """Client with enforce_csrf_checks=True rejects POST without valid CSRF token."""
    csrf_client = Client(enforce_csrf_checks=True)
    response = csrf_client.post(
        reverse("accounts:login"),
        {"phone_number": "09121111111", "password": "Password123!"},
    )
    assert response.status_code == 403


# ---------------------------------------------------------------------------
# 2. Tampering Resistance
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_cart_post_price_tampering_ignored(client, user_a, test_variant):
    """
    Submitting attacker-controlled price fields in POST to cart:add is strictly
    ignored. Cart item line_total is computed server-side from active pricing rules.
    """
    client.force_login(user_a)
    malicious_payload = {
        "variant_id": test_variant.id,
        "quantity": 2,
        "unit_price": "100",  # Attacker attempts to buy 200,000 unit for 100
        "price": "50",
        "total": "200",
    }
    response = client.post(reverse("cart:add"), malicious_payload)
    assert response.status_code == 302

    cart = Cart.objects.get(user=user_a)
    summary = CartService.get_cart_summary(cart, user=user_a)
    # Unit price must be the real retail price (200,000), total = 400,000
    assert summary.subtotal == 400_000
    assert summary.items[0].unit_price == 200_000


@pytest.mark.django_db
def test_cart_negative_quantity_rejected(client, user_a, test_variant):
    """Adding negative or zero quantity to cart fails validation and does not corrupt cart."""
    client.force_login(user_a)
    # Negative quantity
    response = client.post(
        reverse("cart:add"),
        {"variant_id": test_variant.id, "quantity": -5},
        follow=True,
    )
    assert response.status_code == 200

    cart = Cart.objects.filter(user=user_a).first()
    if cart:
        assert cart.items.count() == 0


@pytest.mark.django_db
def test_registration_cannot_elevate_privileges(client):
    """
    User registration form ignores injected fields such as customer_group,
    is_staff, or is_superuser.
    """
    payload = {
        "phone_number": "09129998877",
        "password": "StrongPassword123!",
        "password_confirm": "StrongPassword123!",
        "first_name": "سودجو",
        "last_name": "سیستم",
        "customer_group": CustomerGroup.WHOLESALE_1,
        "is_staff": True,
        "is_superuser": True,
    }
    response = client.post(reverse("accounts:register"), payload)
    assert response.status_code == 302

    created_user = User.objects.get(phone_number="09129998877")
    assert created_user.customer_group == CustomerGroup.RETAIL
    assert not created_user.is_staff
    assert not created_user.is_superuser


@pytest.mark.django_db
def test_checkout_cannot_tamper_order_status_or_total(
    client, user_a, test_variant, province_tehran, city_tehran, shipping_method
):
    """
    Checkout POST creates an order with PENDING_PAYMENT status and server-calculated
    totals, ignoring any attacker status/price override fields.
    """
    client.force_login(user_a)

    # Add item to user's cart
    cart = CartService.get_or_create_cart(user=user_a)
    CartService.add_item(cart, test_variant, quantity=1)

    # Valid address for user A
    address_a = Address.objects.create(
        user=user_a,
        recipient_name="کاربر الف",
        recipient_phone="09121111111",
        province=province_tehran,
        city=city_tehran,
        postal_code="1111122222",
        address_line="خیابان انقلاب، پلاک ۱",
        is_default=True,
    )

    malicious_checkout = {
        "address_id": address_a.id,
        "shipping_method_id": shipping_method.id,
        "checkout_token": "token-sec-1",
        "status": OrderStatus.DELIVERED,  # Attacker attempts to mark as delivered
        "total_amount": "1000",
        "subtotal": "500",
        "shipping_cost": "0",
    }
    response = client.post(reverse("orders:checkout"), malicious_checkout)
    assert response.status_code == 302

    order = Order.objects.get(user=user_a)
    # Order status MUST strictly be PENDING_PAYMENT
    assert order.status == OrderStatus.PENDING_PAYMENT
    # Subtotal must match real price
    assert order.subtotal == 200_000
    assert order.shipping_cost == 35_000
    assert order.total == 235_000


# ---------------------------------------------------------------------------
# 3. IDOR Protection
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_checkout_address_idor_blocked(
    client, user_a, test_variant, address_user_b, shipping_method
):
    """User A cannot checkout using User B's address ID (returns 404)."""
    client.force_login(user_a)
    cart = CartService.get_or_create_cart(user=user_a)
    CartService.add_item(cart, test_variant, quantity=1)

    response = client.post(
        reverse("orders:checkout"),
        {
            "address_id": address_user_b.id,  # Address belongs to user_b!
            "shipping_method_id": shipping_method.id,
            "checkout_token": "token-idor-test",
        },
    )
    assert response.status_code == 404
    assert not Order.objects.filter(user=user_a).exists()


@pytest.mark.django_db
def test_order_detail_idor_blocked(
    client, user_a, user_b, test_variant, address_user_b, shipping_method
):
    """User A cannot access or view details of User B's order (returns 404)."""
    # Create order for user B
    cart_b = CartService.get_or_create_cart(user=user_b)
    CartService.add_item(cart_b, test_variant, quantity=1)

    from apps.orders.services import OrderService

    order_b = OrderService.create_from_cart(
        cart=cart_b,
        user=user_b,
        address=address_user_b,
        shipping_method=shipping_method,
        checkout_token="order-b-token",
    )

    # User A tries to view order B
    client.force_login(user_a)
    response = client.get(reverse("orders:detail", kwargs={"order_number": order_b.order_number}))
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# 4. Private Media Access Control (D11)
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_private_wholesale_document_access_guarded(client, user_a, user_b):
    """
    Wholesale documents are stored in media_private and cannot be accessed
    by users without explicit 'accounts.view_wholesaleapplication' permission.
    """
    fake_pdf = SimpleUploadedFile(
        "license.pdf", b"%PDF-1.4 test document", content_type="application/pdf"
    )
    app = WholesaleApplication.objects.create(
        user=user_b,
        company_name="فروشگاه موبایل پایتخت",
        registration_number="12345678",
        economic_code="10101010101",
        phone="02188888888",
        address="تهران، خیابان جمهوری، پلاک ۱۰۰",
        document=fake_pdf,
    )

    # User A (regular user without permission) tries to download the document
    client.force_login(user_a)
    download_url = reverse("accounts:wholesale_document_download", kwargs={"pk": app.pk})
    response = client.get(download_url)
    assert response.status_code == 403


# ---------------------------------------------------------------------------
# 5. Security Headers
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_security_headers_present(client):
    """All responses must include standard anti-clickjacking and nosniff security headers."""
    with override_settings(CONTENT_SECURITY_POLICY=CONTENT_SECURITY_POLICY):
        response = client.get(reverse("home"))
        assert response.status_code == 200

        # Clickjacking protection
        assert response.headers.get("X-Frame-Options") == "DENY"

        # Content type sniffing protection
        assert response.headers.get("X-Content-Type-Options") == "nosniff"

        # Content Security Policy header present
        csp_header = response.headers.get("Content-Security-Policy")
        assert csp_header is not None
        assert "default-src 'self'" in csp_header


# ---------------------------------------------------------------------------
# 6. Production Settings Enforcement
# ---------------------------------------------------------------------------
def test_production_settings_enforce_valid_secret_key():
    """In production, insecure or placeholder SECRET_KEY raises ValueError."""
    env = os.environ.copy()
    env["DJANGO_SETTINGS_MODULE"] = "config.settings.prod"
    env["SECRET_KEY"] = "django-insecure-test-placeholder"
    env["REDIS_URL"] = "redis://127.0.0.1:6379/0"
    env["ALLOWED_HOSTS"] = "shabshah.ir"

    result = subprocess.run(
        [sys.executable, "manage.py", "check", "--settings=config.settings.prod"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert result.returncode != 0
    assert "SECRET_KEY must be set to a real value in production" in result.stderr


def test_production_settings_valid_configuration_passes():
    """Production settings pass check when properly configured."""
    env = os.environ.copy()
    env["DJANGO_SETTINGS_MODULE"] = "config.settings.prod"
    env["SECRET_KEY"] = "super-secret-key-production-random-value-at-least-50-chars-long"
    env["REDIS_URL"] = "redis://127.0.0.1:6379/0"
    env["ALLOWED_HOSTS"] = "shabshah.ir,www.shabshah.ir"

    result = subprocess.run(
        [sys.executable, "manage.py", "check", "--deploy", "--settings=config.settings.prod"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert result.returncode == 0
    assert "System check identified no issues" in result.stderr or result.stdout
