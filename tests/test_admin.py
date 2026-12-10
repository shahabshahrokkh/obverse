"""
Comprehensive tests for Django Admin Panel (Step 5 / Section 11):

1. Access control & authentication:
   - Unauthenticated & non-staff users blocked
   - Staff users get 200, custom CSS & RTL Vazirmatn branding loaded
2. Sensitive permission checks:
   - Staff without accounts.view_wholesaleapplication cannot view
     wholesale applications or documents
   - Staff without accounts.change_customer_group cannot edit user's customer_group
3. Order Admin constraints:
   - Cannot add orders (checkout flow only)
   - Cannot delete orders
   - State machine validation on status changes (invalid transition rejected)
   - Terminal orders (delivered/cancelled) cannot have status modified
4. Immutability of financial audit logs:
   - PaymentAdmin: add/change/delete disabled
   - StockMovementAdmin: add/change/delete disabled
5. Wholesale Application Actions:
   - Approval actions for wholesale_1, wholesale_2, and vip
   - Rejection action with intermediate reason form & validation
6. Pricing & Catalog Admin:
   - ProductVariantAdmin has GroupPriceInline, SalePriceInline, CustomerPriceInline
   - AddressAdmin has autocomplete_fields
   - Product.clean() & ProductVariant.clean() prevent lowering retail price below dependent prices
"""

from datetime import timedelta
from unittest.mock import MagicMock

import pytest
from django.contrib.admin.sites import AdminSite
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, RequestFactory
from django.urls import reverse
from django.utils import timezone

from apps.accounts.admin import AddressAdmin, UserAdmin, WholesaleApplicationAdmin
from apps.accounts.models import CustomerGroup, WholesaleApplication
from apps.orders.admin import OrderAdmin, OrderAdminForm, StockMovementAdmin
from apps.orders.models import Order, OrderStatus, StockMovement
from apps.payments.admin import PaymentAdmin
from apps.payments.models import Payment, PaymentStatus
from apps.pricing.models import CustomerPrice, GroupPrice, SalePrice
from apps.products.admin import ProductVariantAdmin
from apps.products.models import Category, Product, ProductVariant
from apps.shipping.models import City, Province

User = get_user_model()


# ─── Fixtures ────────────────────────────────────────────────────────────


@pytest.fixture
def superuser(db):
    return User.objects.create_superuser(
        phone_number="09120000000",
        password="superpassword123",
        first_name="مدیر",
        last_name="کل",
    )


@pytest.fixture
def staff_user(db):
    user = User.objects.create_user(
        phone_number="09121111111",
        password="staffpassword123",
        first_name="کارمند",
        last_name="پشتیبانی",
        is_staff=True,
    )
    return user


@pytest.fixture
def regular_user(db):
    return User.objects.create_user(
        phone_number="09122222222",
        password="userpassword123",
        first_name="کاربر",
        last_name="عادی",
    )


@pytest.fixture
def province(db):
    return Province.objects.create(name="تهران", code="021")


@pytest.fixture
def city(province):
    return City.objects.create(province=province, name="تهران")


@pytest.fixture
def category(db):
    return Category.objects.create(name="لوازم جانبی", slug="accessories")


@pytest.fixture
def product(category):
    return Product.objects.create(
        category=category,
        title="کابل شارژ تایپ سی",
        slug="usb-c-cable",
        base_retail_price=200_000,
    )


@pytest.fixture
def variant(product):
    return product.variants.get(is_default=True)


@pytest.fixture
def sample_order(db, regular_user):
    return Order.objects.create(
        user=regular_user,
        subtotal=200_000,
        shipping_cost=30_000,
        total=230_000,
        status=OrderStatus.PENDING_PAYMENT,
        recipient_name="کاربر عادی",
        recipient_phone="09122222222",
        province_name="تهران",
        city_name="تهران",
        postal_code="1234567890",
        address_line="خیابان ولیعصر",
        shipping_method_code="post",
        shipping_method_name="پست پیشتاز",
        reserved_until=timezone.now() + timedelta(minutes=30),
    )


@pytest.fixture
def sample_wholesale_app(db, regular_user):
    fake_doc = SimpleUploadedFile(
        "business_license.pdf",
        b"%PDF-1.4 sample license content",
        content_type="application/pdf",
    )
    return WholesaleApplication.objects.create(
        user=regular_user,
        company_name="فروشگاه موبایل پارس",
        registration_number="123456",
        economic_code="1234567890",
        phone="02188888888",
        email="info@pars.com",
        address="تهران، بازار موبایل",
        document=fake_doc,
        status=WholesaleApplication.Status.PENDING,
    )


# ─── 1. Access Control & Admin Theme ─────────────────────────────────────


@pytest.mark.django_db
def test_admin_index_access_unauthenticated():
    client = Client()
    admin_index_url = reverse("admin:index")
    admin_login_url = reverse("admin:login")
    response = client.get(admin_index_url)
    assert response.status_code == 302
    assert admin_login_url in response.url


@pytest.mark.django_db
def test_admin_index_access_regular_user(regular_user):
    client = Client()
    client.force_login(regular_user)
    admin_index_url = reverse("admin:index")
    admin_login_url = reverse("admin:login")
    response = client.get(admin_index_url)
    # Regular users should be redirected to admin login or forbidden
    assert response.status_code == 302
    assert admin_login_url in response.url


@pytest.mark.django_db
def test_admin_index_access_staff_user(staff_user):
    client = Client()
    client.force_login(staff_user)
    admin_index_url = reverse("admin:index")
    response = client.get(admin_index_url)
    assert response.status_code == 200

    content = response.content.decode("utf-8")
    # Custom CSS & Persian Vazirmatn theme checks
    assert "admin_custom.css" in content
    assert "فروشگاه SHABSHAH" in content
    assert "پنل مدیریت" in content


# ─── 2. Sensitive Permissions (Wholesale & Customer Groups) ──────────────


@pytest.mark.django_db
def test_staff_without_perm_cannot_access_wholesale_applications(staff_user):
    client = Client()
    client.force_login(staff_user)
    url = reverse("admin:accounts_wholesaleapplication_changelist")
    response = client.get(url)
    assert response.status_code == 403


@pytest.mark.django_db
def test_staff_with_perm_can_access_wholesale_applications(staff_user):
    perm = Permission.objects.get(codename="view_wholesaleapplication")
    staff_user.user_permissions.add(perm)

    client = Client()
    client.force_login(staff_user)
    url = reverse("admin:accounts_wholesaleapplication_changelist")
    response = client.get(url)
    assert response.status_code == 200


@pytest.mark.django_db
def test_wholesale_document_download_permissions(regular_user, staff_user, sample_wholesale_app):
    url = reverse(
        "accounts:wholesale_document_download",
        kwargs={"pk": sample_wholesale_app.pk},
    )

    # 1. Owner can download
    owner_client = Client()
    owner_client.force_login(regular_user)
    res_owner = owner_client.get(url)
    assert res_owner.status_code == 200

    # 2. Staff without permission CANNOT download (403)
    staff_client = Client()
    staff_client.force_login(staff_user)
    res_staff_no_perm = staff_client.get(url)
    assert res_staff_no_perm.status_code == 403

    # 3. Staff with explicit permission CAN download (200)
    perm = Permission.objects.get(codename="view_wholesaleapplication")
    staff_user.user_permissions.add(perm)
    res_staff_with_perm = staff_client.get(url)
    assert res_staff_with_perm.status_code == 200

    # 4. Other random normal user CANNOT download (403)
    other_user = User.objects.create_user(
        phone_number="09123333333",
        password="otherpassword123",
    )
    other_client = Client()
    other_client.force_login(other_user)
    res_other = other_client.get(url)
    assert res_other.status_code == 403


@pytest.mark.django_db
def test_customer_group_permission_on_user_admin(staff_user, regular_user):
    user_admin = UserAdmin(User, AdminSite())
    rf = RequestFactory()

    # Request from staff WITHOUT accounts.change_customer_group
    req = rf.get("/admin/accounts/user/")
    req.user = staff_user

    readonly_fields = user_admin.get_readonly_fields(req, regular_user)
    assert "customer_group" in readonly_fields

    # Attempt to change customer group via save_model without perm
    regular_user.customer_group = CustomerGroup.VIP
    user_admin.save_model(req, regular_user, form=None, change=True)
    regular_user.refresh_from_db()
    # Stays RETAIL because staff lacks permission
    assert regular_user.customer_group == CustomerGroup.RETAIL

    # Now grant permission and reload staff user
    perm = Permission.objects.get(codename="change_customer_group")
    staff_user.user_permissions.add(perm)
    staff_user = User.objects.get(pk=staff_user.pk)
    req.user = staff_user

    readonly_fields_with_perm = user_admin.get_readonly_fields(req, regular_user)
    assert "customer_group" not in readonly_fields_with_perm

    regular_user.customer_group = CustomerGroup.VIP
    user_admin.save_model(req, regular_user, form=None, change=True)
    regular_user.refresh_from_db()
    assert regular_user.customer_group == CustomerGroup.VIP


# ─── 3. Orders Admin Security & State Machine ────────────────────────────


@pytest.mark.django_db
def test_order_admin_no_add_or_delete_permission(staff_user, sample_order):
    order_admin = OrderAdmin(Order, AdminSite())
    rf = RequestFactory()
    req = rf.get("/admin/orders/order/")
    req.user = staff_user

    assert order_admin.has_add_permission(req) is False
    assert order_admin.has_delete_permission(req, sample_order) is False


@pytest.mark.django_db
def test_order_admin_status_transition_validation(sample_order):
    # 1. Valid transition: pending_payment -> cancelled
    form_valid = OrderAdminForm(
        instance=sample_order,
        data={"status": OrderStatus.CANCELLED, "admin_notes": "لغو توسط مشتری"},
    )
    assert form_valid.is_valid(), form_valid.errors

    # 2. Reset status back to pending_payment
    sample_order.status = OrderStatus.PENDING_PAYMENT

    # 3. Invalid transition: pending_payment -> shipped (cannot jump directly)
    form_invalid = OrderAdminForm(
        instance=sample_order,
        data={"status": OrderStatus.SHIPPED, "admin_notes": ""},
    )
    assert not form_invalid.is_valid()
    assert "status" in form_invalid.errors
    assert "مجاز نیست" in form_invalid.errors["status"][0]


@pytest.mark.django_db
def test_order_admin_terminal_order_locked(sample_order):
    sample_order.status = OrderStatus.DELIVERED
    sample_order.save()

    order_admin = OrderAdmin(Order, AdminSite())
    rf = RequestFactory()
    req = rf.get(f"/admin/orders/order/{sample_order.pk}/change/")
    req.user = User(is_superuser=True)

    readonly = order_admin.get_readonly_fields(req, sample_order)
    assert "status" in readonly

    form = OrderAdminForm(
        instance=sample_order,
        data={"status": OrderStatus.PROCESSING, "admin_notes": ""},
    )
    assert not form.is_valid()
    assert "وضعیت نهایی" in form.errors["status"][0]


@pytest.mark.django_db
def test_order_admin_cancel_pending_releases_stock_idempotently(
    superuser, regular_user, province, city, product, variant
):
    from apps.accounts.models import Address
    from apps.cart.services import CartService
    from apps.orders.models import StockMovementReason
    from apps.orders.services import OrderService
    from apps.shipping.models import ShippingMethod

    variant.stock = 10
    variant.save(update_fields=["stock"])

    address = Address.objects.create(
        user=regular_user,
        recipient_name="کاربر تست",
        recipient_phone="09122222222",
        province=province,
        city=city,
        postal_code="1234567890",
        address_line="خیابان ولیعصر",
        is_default=True,
    )
    method = ShippingMethod.objects.create(
        code="post_admin_cancel",
        name="پست",
        cost=0,
        delivery_min_days=1,
        delivery_max_days=3,
        is_active=True,
    )
    cart = CartService.get_or_create_cart(user=regular_user)
    CartService.add_item(cart=cart, variant=variant, quantity=3)
    order = OrderService.create_from_cart(
        cart=cart,
        user=regular_user,
        address=address,
        shipping_method=method,
        checkout_token="admin-cancel-test-token",
    )

    variant.refresh_from_db()
    assert variant.stock == 7

    order_admin = OrderAdmin(Order, AdminSite())
    rf = RequestFactory()
    req = rf.post(f"/admin/orders/order/{order.pk}/change/")
    req.user = superuser

    # 1. Cancel pending_payment order via admin -> stock restored + RELEASE movement
    form = OrderAdminForm(
        instance=order,
        data={"status": OrderStatus.CANCELLED, "admin_notes": "لغو ادمین"},
    )
    assert form.is_valid(), form.errors
    obj = form.save(commit=False)
    order_admin.save_model(req, obj, form, change=True)

    variant.refresh_from_db()
    order.refresh_from_db()
    assert order.status == OrderStatus.CANCELLED
    assert variant.stock == 10
    releases = StockMovement.objects.filter(order=order, reason=StockMovementReason.RELEASE)
    assert releases.count() == 1
    assert releases.first().delta == 3

    # 2. Calling save_model again on already-cancelled order does nothing
    order_admin.save_model(req, order, form, change=True)
    variant.refresh_from_db()
    assert variant.stock == 10
    assert (
        StockMovement.objects.filter(order=order, reason=StockMovementReason.RELEASE).count() == 1
    )

    # 3. Unshipped PAID order cancelled via admin DOES release stock idempotently
    cart2 = CartService.get_or_create_cart(user=regular_user)
    CartService.add_item(cart=cart2, variant=variant, quantity=2)
    paid_order = OrderService.create_from_cart(
        cart=cart2,
        user=regular_user,
        address=address,
        shipping_method=method,
        checkout_token="admin-paid-cancel-token",
    )
    paid_order.status = OrderStatus.PAID
    paid_order.save(update_fields=["status"])
    variant.refresh_from_db()
    assert variant.stock == 8

    paid_form = OrderAdminForm(
        instance=paid_order,
        data={"status": OrderStatus.CANCELLED, "admin_notes": "لغو سفارش پرداخت‌شده"},
    )
    assert paid_form.is_valid(), paid_form.errors
    paid_obj = paid_form.save(commit=False)
    order_admin.save_model(req, paid_obj, paid_form, change=True)
    variant.refresh_from_db()
    assert variant.stock == 10
    assert (
        StockMovement.objects.filter(order=paid_order, reason=StockMovementReason.RELEASE).count()
        == 1
    )

    # 4. PROCESSING order cancelled via admin does NOT auto-release stock
    cart3 = CartService.get_or_create_cart(user=regular_user)
    CartService.add_item(cart=cart3, variant=variant, quantity=2)
    proc_order = OrderService.create_from_cart(
        cart=cart3,
        user=regular_user,
        address=address,
        shipping_method=method,
        checkout_token="admin-proc-cancel-token",
    )
    proc_order.status = OrderStatus.PROCESSING
    proc_order.save(update_fields=["status"])
    variant.refresh_from_db()
    assert variant.stock == 8

    proc_form = OrderAdminForm(
        instance=proc_order,
        data={"status": OrderStatus.CANCELLED, "admin_notes": "لغو در حال پردازش"},
    )
    assert proc_form.is_valid(), proc_form.errors
    proc_obj = proc_form.save(commit=False)
    order_admin.save_model(req, proc_obj, proc_form, change=True)
    variant.refresh_from_db()
    assert variant.stock == 8
    assert not StockMovement.objects.filter(
        order=proc_order, reason=StockMovementReason.RELEASE
    ).exists()


@pytest.mark.django_db
def test_order_admin_manual_expire_pending_releases_stock(
    superuser, regular_user, province, city, variant
):
    from apps.accounts.models import Address
    from apps.cart.services import CartService
    from apps.orders.models import StockMovementReason
    from apps.orders.services import OrderService
    from apps.shipping.models import ShippingMethod

    variant.stock = 10
    variant.save(update_fields=["stock"])

    address = Address.objects.create(
        user=regular_user,
        recipient_name="کاربر تست",
        recipient_phone="09122222222",
        province=province,
        city=city,
        postal_code="1234567890",
        address_line="خیابان ولیعصر",
        is_default=True,
    )
    method = ShippingMethod.objects.create(
        code="post_admin_expire",
        name="پست",
        cost=0,
        delivery_min_days=1,
        delivery_max_days=3,
        is_active=True,
    )
    cart = CartService.get_or_create_cart(user=regular_user)
    CartService.add_item(cart=cart, variant=variant, quantity=4)
    order = OrderService.create_from_cart(
        cart=cart,
        user=regular_user,
        address=address,
        shipping_method=method,
        checkout_token="admin-expire-test-token",
    )
    variant.refresh_from_db()
    assert variant.stock == 6

    order_admin = OrderAdmin(Order, AdminSite())
    rf = RequestFactory()
    req = rf.post(f"/admin/orders/order/{order.pk}/change/")
    req.user = superuser

    form = OrderAdminForm(
        instance=order,
        data={"status": OrderStatus.EXPIRED, "admin_notes": "انقضای دستی"},
    )
    assert form.is_valid(), form.errors
    obj = form.save(commit=False)
    order_admin.save_model(req, obj, form, change=True)

    variant.refresh_from_db()
    order.refresh_from_db()
    assert order.status == OrderStatus.EXPIRED
    assert variant.stock == 10
    assert (
        StockMovement.objects.filter(order=order, reason=StockMovementReason.RELEASE).count() == 1
    )

    # Calling expire_order afterwards stays idempotent
    assert OrderService.expire_order(order) is False
    variant.refresh_from_db()
    assert variant.stock == 10


# ─── 4. Immutability of Payment & StockMovement Admin ───────────────────


@pytest.mark.django_db
def test_payment_admin_immutable(staff_user, sample_order):
    payment = Payment.objects.create(
        order=sample_order,
        amount_toman=230_000,
        status=PaymentStatus.INITIATED,
    )
    admin_inst = PaymentAdmin(Payment, AdminSite())
    rf = RequestFactory()
    req = rf.get("/admin/payments/payment/")
    req.user = staff_user

    assert admin_inst.has_add_permission(req) is False
    assert admin_inst.has_change_permission(req, payment) is False
    assert admin_inst.has_delete_permission(req, payment) is False


@pytest.mark.django_db
def test_stock_movement_admin_immutable(staff_user, variant):
    movement = StockMovement.objects.create(
        variant=variant,
        delta=-1,
        reason="order_created",
    )
    admin_inst = StockMovementAdmin(StockMovement, AdminSite())
    rf = RequestFactory()
    req = rf.get("/admin/orders/stockmovement/")
    req.user = staff_user

    assert admin_inst.has_add_permission(req) is False
    assert admin_inst.has_change_permission(req, movement) is False
    assert admin_inst.has_delete_permission(req, movement) is False


# ─── 5. Wholesale Application Actions ────────────────────────────────────


@pytest.mark.django_db
def test_wholesale_approval_actions(superuser, sample_wholesale_app):
    admin_inst = WholesaleApplicationAdmin(WholesaleApplication, AdminSite())
    rf = RequestFactory()
    req = rf.post("/admin/accounts/wholesaleapplication/")
    req.user = superuser
    req._messages = MagicMock()

    queryset = WholesaleApplication.objects.filter(pk=sample_wholesale_app.pk)

    # Approve as Wholesale 1
    admin_inst.approve_as_wholesale_1(req, queryset)
    sample_wholesale_app.refresh_from_db()
    assert sample_wholesale_app.status == WholesaleApplication.Status.APPROVED
    assert sample_wholesale_app.target_group == CustomerGroup.WHOLESALE_1
    assert sample_wholesale_app.user.customer_group == CustomerGroup.WHOLESALE_1


@pytest.mark.django_db
def test_wholesale_approval_as_wholesale_2_and_vip(superuser, regular_user):
    admin_inst = WholesaleApplicationAdmin(WholesaleApplication, AdminSite())
    rf = RequestFactory()
    req = rf.post("/admin/accounts/wholesaleapplication/")
    req.user = superuser
    req._messages = MagicMock()

    # App 2 -> wholesale_2
    app2 = WholesaleApplication.objects.create(
        user=regular_user,
        company_name="کسب‌وکار ۲",
        registration_number="222222",
        economic_code="2222222222",
        phone="02122222222",
        address="آدرس ۲",
        status=WholesaleApplication.Status.PENDING,
    )
    admin_inst.approve_as_wholesale_2(req, WholesaleApplication.objects.filter(pk=app2.pk))
    app2.refresh_from_db()
    assert app2.status == WholesaleApplication.Status.APPROVED
    assert app2.target_group == CustomerGroup.WHOLESALE_2
    assert app2.user.customer_group == CustomerGroup.WHOLESALE_2

    # App 3 -> VIP
    user3 = User.objects.create_user(
        phone_number="09124444444",
        password="password123",
    )
    app3 = WholesaleApplication.objects.create(
        user=user3,
        company_name="کسب‌وکار ۳",
        registration_number="333333",
        economic_code="3333333333",
        phone="02133333333",
        address="آدرس ۳",
        status=WholesaleApplication.Status.PENDING,
    )
    admin_inst.approve_as_vip(req, WholesaleApplication.objects.filter(pk=app3.pk))
    app3.refresh_from_db()
    assert app3.status == WholesaleApplication.Status.APPROVED
    assert app3.target_group == CustomerGroup.VIP
    assert app3.user.customer_group == CustomerGroup.VIP


@pytest.mark.django_db
def test_wholesale_rejection_action(superuser, sample_wholesale_app):
    admin_inst = WholesaleApplicationAdmin(WholesaleApplication, AdminSite())
    rf = RequestFactory()
    queryset = WholesaleApplication.objects.filter(pk=sample_wholesale_app.pk)

    # 1. Action invoked without apply -> renders intermediate template
    req1 = rf.post(
        "/admin/accounts/wholesaleapplication/",
        {"_selected_action": [sample_wholesale_app.pk]},
    )
    req1.user = superuser
    res1 = admin_inst.reject_applications(req1, queryset)
    assert res1.status_code == 200
    assert "رد درخواست‌های عمده" in res1.content.decode("utf-8")

    # 2. Action invoked with apply=1 but empty reason -> shows error
    req2 = rf.post(
        "/admin/accounts/wholesaleapplication/",
        {
            "apply": "1",
            "rejection_reason": "   ",
            "_selected_action": [sample_wholesale_app.pk],
        },
    )
    req2.user = superuser
    req2._messages = MagicMock()
    admin_inst.reject_applications(req2, queryset)
    sample_wholesale_app.refresh_from_db()
    assert sample_wholesale_app.status == WholesaleApplication.Status.PENDING

    # 3. Action invoked with apply=1 and valid reason -> rejected!
    req3 = rf.post(
        "/admin/accounts/wholesaleapplication/",
        {
            "apply": "1",
            "rejection_reason": "مدارک ناخوانا است",
            "_selected_action": [sample_wholesale_app.pk],
        },
    )
    req3.user = superuser
    req3._messages = MagicMock()
    admin_inst.reject_applications(req3, queryset)
    sample_wholesale_app.refresh_from_db()
    assert sample_wholesale_app.status == WholesaleApplication.Status.REJECTED
    assert sample_wholesale_app.rejection_reason == "مدارک ناخوانا است"
    assert sample_wholesale_app.user.customer_group == CustomerGroup.RETAIL


# ─── 6. Pricing Inlines & Model Validation ───────────────────────────────


@pytest.mark.django_db
def test_product_variant_admin_has_pricing_inlines():
    inline_classes = [inline.model for inline in ProductVariantAdmin.inlines]
    assert GroupPrice in inline_classes
    assert SalePrice in inline_classes
    assert CustomerPrice in inline_classes


@pytest.mark.django_db
def test_address_admin_autocomplete_fields():
    assert AddressAdmin.autocomplete_fields == ["user", "province", "city"]


@pytest.mark.django_db
def test_product_clean_prevents_lowering_base_price_below_tiered_prices(product, variant):
    # Variant uses product base price (200,000)
    assert variant.price_override is None

    # Create GroupPrice at 180,000
    GroupPrice.objects.create(
        variant=variant,
        group=CustomerGroup.WHOLESALE_1,
        min_quantity=10,
        price=180_000,
    )

    # Try lowering product base price below 180,000
    product.base_retail_price = 150_000
    with pytest.raises(ValidationError) as exc:
        product.clean()
    assert "base_retail_price" in exc.value.message_dict
    assert "قیمت گروهی ثبت‌شده" in exc.value.message_dict["base_retail_price"][0]

    # Base price at or above 180,000 is valid
    product.base_retail_price = 180_000
    product.clean()  # should not raise


@pytest.mark.django_db
def test_variant_clean_prevents_lowering_override_price_below_tiered_prices(product):
    variant = ProductVariant.objects.create(
        product=product,
        name="نقره‌ای",
        sku="SKU-SILVER-1",
        price_override=250_000,
        stock=5,
    )

    GroupPrice.objects.create(
        variant=variant,
        group=CustomerGroup.WHOLESALE_2,
        min_quantity=5,
        price=220_000,
    )

    # Try lowering variant price_override below 220,000
    variant.price_override = 200_000
    with pytest.raises(ValidationError) as exc:
        variant.clean()
    assert "price_override" in exc.value.message_dict
    assert "قیمت ویژه تنوع" in exc.value.message_dict["price_override"][0]

    # Override at or above 220,000 is valid
    variant.price_override = 220_000
    variant.clean()  # should not raise
