"""
Comprehensive tests for Storefront UI layer (Step 6 / Section 12).

1. Home page & Catalog:
   - Home page rendering (200), brand showcase, latest products
   - Product list with search, category, brand, model, and in-stock filtering
   - Pagination and ordering
   - Product detail with variants, specs, and dynamic customer group pricing
2. Shopping Cart:
   - Empty state
   - Add item, update quantity, remove item, clear cart
   - Cart items count context processor for header badge
3. Checkout & Orders:
   - Checkout flow (address selection, shipping selection, atomic order creation)
   - Empty cart prevention on checkout
   - Order list & Order detail
   - Strict IDOR protection: User cannot view another user's order
   - Payment initiation button on pending order
4. Core Template Tags:
   - format_price filter
   - shamsi_date & shamsi_datetime filters
"""

from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse

from apps.accounts.models import Address, CustomerGroup
from apps.cart.models import Cart
from apps.cart.services import CartService
from apps.core.templatetags.core_tags import (
    discount_percent,
    format_price,
    order_status_badge_class,
    shamsi_date,
    shamsi_datetime,
)
from apps.orders.models import Order, OrderStatus
from apps.payments.services import PaymentStartResult
from apps.pricing.models import GroupPrice
from apps.products.models import (
    BrandCollab,
    Category,
    Product,
    ProductVariant,
    Season,
)
from apps.shipping.models import City, Province, ShippingMethod

User = get_user_model()


# ─── Fixtures ────────────────────────────────────────────────────────────


@pytest.fixture
def user(db):
    return User.objects.create_user(
        phone_number="09121112233",
        password="testpassword123",
        first_name="سارا",
        last_name="احمدی",
        customer_group=CustomerGroup.RETAIL,
    )


@pytest.fixture
def wholesale_user(db):
    return User.objects.create_user(
        phone_number="09129998877",
        password="testpassword123",
        first_name="فروشگاه",
        last_name="موبایل نوین",
        customer_group=CustomerGroup.WHOLESALE_1,
    )


@pytest.fixture
def other_user(db):
    return User.objects.create_user(
        phone_number="09124445566",
        password="testpassword123",
        first_name="رضا",
        last_name="کریمی",
    )


@pytest.fixture
def province(db):
    return Province.objects.create(name="تهران", code="021")


@pytest.fixture
def city(province):
    return City.objects.create(province=province, name="تهران")


@pytest.fixture
def address(user, province, city):
    return Address.objects.create(
        user=user,
        recipient_name="سارا احمدی",
        recipient_phone="09121112233",
        province=province,
        city=city,
        postal_code="1234567890",
        address_line="خیابان آزادی، کوچه پنجم، پلاک ۱۰",
        is_default=True,
    )


@pytest.fixture
def shipping_method(db):
    return ShippingMethod.objects.create(
        code="express_post",
        name="پست پیشتاز",
        cost=35_000,
        delivery_min_days=1,
        delivery_max_days=3,
        free_over_amount=500_000,
        is_active=True,
        display_order=1,
    )


@pytest.fixture
def brand(db):
    return BrandCollab.objects.create(name="آسکر × کُدا", name_en="Asker × KODA", slug="asker-koda")


@pytest.fixture
def season(db):
    return Season.objects.create(name="پاییز و زمستان ۲۶", code="AW26", slug="aw26")


@pytest.fixture
def category(db):
    return Category.objects.create(name="بیرون‌پوش", slug="outerwear")


@pytest.fixture
def product(category, brand, season):
    return Product.objects.create(
        category=category,
        brand_collab=brand,
        season=season,
        code="AK 07",
        title="ترنچ‌کت فنی ضدآب",
        slug="ak-07-tech-trench",
        base_retail_price=250_000,
        description="ترنچ‌کت فنی ضدآب با کیفیت درجه یک.",
        specs={"جنس": "نایلون ریپ‌استاپ", "مقاومت در برابر آب": "دارد"},
    )


@pytest.fixture
def variant(product):
    # Default variant
    v = product.variants.get(is_default=True)
    v.stock = 20
    v.save()
    return v


@pytest.fixture
def second_variant(product):
    return ProductVariant.objects.create(
        product=product,
        name="مشکی مات",
        color_name="مشکی مات",
        color_code="#1d1d1d",
        size="L",
        sku="SKU-TRENCH-MATTE-BLACK-L",
        price_override=270_000,
        stock=15,
        is_default=False,
    )


# ─── 1. Home Page Tests ──────────────────────────────────────────────────


@pytest.mark.django_db
def test_home_page_renders_successfully(client, product, variant, brand, category):
    url = reverse("home")
    response = client.get(url)
    assert response.status_code == 200

    content = response.content.decode("utf-8")
    assert "آسکر × کُدا" in content
    assert "بیرون‌پوش" in content
    assert product.title in content
    assert "۲۵۰,۰۰۰ تومان" in content or "250,000 تومان" in content


@pytest.mark.django_db
def test_home_page_shows_wholesale_discount_for_b2b_user(product, variant, wholesale_user):
    # Set wholesale price
    GroupPrice.objects.create(
        variant=variant,
        group=CustomerGroup.WHOLESALE_1,
        min_quantity=1,
        price=190_000,
    )

    client = Client()
    client.force_login(wholesale_user)
    response = client.get(reverse("home"))
    assert response.status_code == 200

    content = response.content.decode("utf-8")
    # Wholesale price 190,000 Toman displayed
    assert "۱۹۰,۰۰۰ تومان" in content or "190,000 تومان" in content


# ─── 2. Product Catalog, Search & Filtering Tests ────────────────────────


@pytest.mark.django_db
def test_product_list_renders_and_paginates(client, product, variant):
    url = reverse("products:list")
    response = client.get(url)
    assert response.status_code == 200
    assert product.title in response.content.decode("utf-8")


@pytest.mark.django_db
def test_product_search_filter(client, product, variant):
    url = reverse("products:list")
    # Search for "ترنچ"
    response = client.get(url, {"q": "ترنچ"})
    assert response.status_code == 200
    content = response.content.decode("utf-8")
    assert product.title in content

    # Search for nonexistent term
    response_empty = client.get(url, {"q": "لباس فضایی ناموجود"})
    assert response_empty.status_code == 200
    assert "هیچ کالایی با مشخصات انتخابی یافت نشد" in response_empty.content.decode("utf-8")


@pytest.mark.django_db
def test_product_category_brand_season_and_size_filter(
    client, product, variant, second_variant, category, brand, season
):
    url = reverse("products:list")

    # Filter by category slug
    res_cat = client.get(url, {"category": category.slug})
    assert res_cat.status_code == 200
    assert product.title in res_cat.content.decode("utf-8")

    # Filter by brand slug
    res_brand = client.get(url, {"brand": brand.slug})
    assert res_brand.status_code == 200
    assert product.title in res_brand.content.decode("utf-8")

    # Filter by season code
    res_season = client.get(url, {"season": season.code})
    assert res_season.status_code == 200
    assert product.title in res_season.content.decode("utf-8")

    # Filter by size
    res_size = client.get(url, {"size": "L"})
    assert res_size.status_code == 200
    assert product.title in res_size.content.decode("utf-8")


@pytest.mark.django_db
def test_product_detail_view(client, product, variant, second_variant):
    url = reverse("products:detail", kwargs={"slug": product.slug})
    response = client.get(url)
    assert response.status_code == 200

    content = response.content.decode("utf-8")
    assert product.title in content
    assert "مشکی مات" in content
    assert variant.sku in content
    assert second_variant.sku in content
    assert "افزودن به سبد خرید" in content


@pytest.mark.django_db
def test_product_detail_unpublished_returns_404(client, product):
    product.is_published = False
    product.save()

    url = reverse("products:detail", kwargs={"slug": product.slug})
    response = client.get(url)
    assert response.status_code == 404


# ─── 3. Cart UI & Context Processor Tests ────────────────────────────────


@pytest.mark.django_db
def test_cart_empty_state(client):
    url = reverse("cart:detail")
    response = client.get(url)
    assert response.status_code == 200
    assert "سبد خرید شما خالی است" in response.content.decode("utf-8")


@pytest.mark.django_db
def test_cart_add_update_remove_and_clear_flow(client, variant):
    # 1. Add to cart
    add_url = reverse("cart:add")
    res_add = client.post(add_url, {"variant_id": variant.id, "quantity": 2})
    assert res_add.status_code == 302
    assert res_add.url == reverse("cart:detail")

    # Check cart detail
    res_cart = client.get(reverse("cart:detail"))
    assert res_cart.status_code == 200
    content = res_cart.content.decode("utf-8")
    assert variant.product.title in content
    assert "۵۰۰,۰۰۰ تومان" in content or "500,000 تومان" in content

    # Check context processor cart_items_count
    cart = Cart.objects.get(session_key=client.session.session_key)
    assert cart.total_quantity == 2
    item = cart.items.first()

    # 2. Update quantity to 3
    update_url = reverse("cart:update", kwargs={"item_id": item.id})
    res_update = client.post(update_url, {"quantity": 3})
    assert res_update.status_code == 302
    assert cart.total_quantity == 3

    # 3. Remove item
    remove_url = reverse("cart:remove", kwargs={"item_id": item.id})
    res_remove = client.post(remove_url)
    assert res_remove.status_code == 302
    assert cart.items.count() == 0

    # 4. Add again and test clear
    client.post(add_url, {"variant_id": variant.id, "quantity": 1})
    assert cart.items.count() == 1
    res_clear = client.post(reverse("cart:clear"))
    assert res_clear.status_code == 302
    assert cart.items.count() == 0


# ─── 4. Checkout & Order Lifecycle Tests ─────────────────────────────────


@pytest.mark.django_db
def test_checkout_unauthenticated_redirects_to_login(client):
    url = reverse("orders:checkout")
    response = client.get(url)
    assert response.status_code == 302
    assert reverse("accounts:login") in response.url


@pytest.mark.django_db
def test_checkout_empty_cart_redirects_to_cart(client, user):
    client.force_login(user)
    url = reverse("orders:checkout")
    response = client.get(url)
    assert response.status_code == 302
    assert response.url == reverse("cart:detail")


@pytest.mark.django_db
def test_checkout_page_renders_with_addresses_and_shipping(
    client, user, address, shipping_method, variant
):
    client.force_login(user)

    # Put item in user cart
    cart = CartService.get_or_create_cart(user=user)
    CartService.add_item(cart=cart, variant=variant, quantity=1)

    url = reverse("orders:checkout")
    response = client.get(url)
    assert response.status_code == 200

    content = response.content.decode("utf-8")
    assert address.recipient_name in content
    assert shipping_method.name in content
    assert "ثبت سفارش و ادامه به پرداخت" in content


@pytest.mark.django_db
def test_checkout_post_creates_order_atomically(client, user, address, shipping_method, variant):
    client.force_login(user)

    cart = CartService.get_or_create_cart(user=user)
    CartService.add_item(cart=cart, variant=variant, quantity=2)
    initial_stock = variant.stock

    url = reverse("orders:checkout")
    post_data = {
        "address_id": address.id,
        "shipping_method_id": shipping_method.id,
        "checkout_token": "token-test-12345",
    }
    response = client.post(url, post_data)

    # Order created -> redirects to order detail
    assert response.status_code == 302
    assert "/orders/" in response.url

    # Check order in DB
    order = Order.objects.filter(user=user).first()
    assert order is not None
    assert order.recipient_name == address.recipient_name
    assert order.lines.count() == 1
    assert order.lines.first().quantity == 2

    # Stock was reserved
    variant.refresh_from_db()
    assert variant.stock == initial_stock - 2


@pytest.mark.django_db
def test_order_list_view(client, user, address, shipping_method, variant):
    client.force_login(user)
    cart = CartService.get_or_create_cart(user=user)
    CartService.add_item(cart=cart, variant=variant, quantity=1)
    client.post(
        reverse("orders:checkout"),
        {
            "address_id": address.id,
            "shipping_method_id": shipping_method.id,
            "checkout_token": "token-list-test",
        },
    )

    url = reverse("orders:list")
    response = client.get(url)
    assert response.status_code == 200

    content = response.content.decode("utf-8")
    assert "سفارش‌های من" in content
    order = Order.objects.get(user=user)
    assert order.order_number in content


@pytest.mark.django_db
def test_order_detail_view_and_idor_protection(
    client, user, other_user, address, shipping_method, variant
):
    client.force_login(user)
    cart = CartService.get_or_create_cart(user=user)
    CartService.add_item(cart=cart, variant=variant, quantity=1)
    client.post(
        reverse("orders:checkout"),
        {
            "address_id": address.id,
            "shipping_method_id": shipping_method.id,
            "checkout_token": "token-idor-test",
        },
    )
    order = Order.objects.get(user=user)

    # 1. Owner can view order detail
    detail_url = reverse("orders:detail", kwargs={"order_number": order.order_number})
    res_owner = client.get(detail_url)
    assert res_owner.status_code == 200
    assert order.order_number in res_owner.content.decode("utf-8")
    assert "پرداخت آنلاین با زرین‌پال" in res_owner.content.decode("utf-8")

    # 2. Another user CANNOT view (IDOR prevented -> 404)
    client.force_login(other_user)
    res_other = client.get(detail_url)
    assert res_other.status_code == 404


@pytest.mark.django_db
def test_payment_start_view_initiates_zarinpal(client, user, address, shipping_method, variant):
    client.force_login(user)
    cart = CartService.get_or_create_cart(user=user)
    CartService.add_item(cart=cart, variant=variant, quantity=1)
    client.post(
        reverse("orders:checkout"),
        {
            "address_id": address.id,
            "shipping_method_id": shipping_method.id,
            "checkout_token": "token-pay-test",
        },
    )
    order = Order.objects.get(user=user)

    url = reverse("payments:start", kwargs={"order_number": order.order_number})

    # Mock PaymentService.start to avoid real external HTTP gateway call in tests
    fake_result = PaymentStartResult(
        payment=MagicMock(),
        payment_url="https://sandbox.zarinpal.com/pg/StartPay/00000000-0000-0000-0000-000000000001",
    )
    with patch("apps.payments.services.PaymentService.start", return_value=fake_result):
        response = client.post(url)
        assert response.status_code == 302
        assert "zarinpal.com/pg/StartPay" in response.url


# ─── 5. Template Tag Unit Tests ──────────────────────────────────────────


def test_format_price_filter():
    from apps.core.templatetags.core_tags import persian_digits

    assert format_price(150_000) == "۱۵۰,۰۰۰ تومان"
    assert format_price(0) == "۰ تومان"
    assert format_price(None) == "—"
    assert format_price("") == "—"
    assert persian_digits("2 ردیف") == "۲ ردیف"


def test_shamsi_date_and_datetime_filter():
    # 2026-11-06 15:30:00 UTC -> 2026-11-06 19:00:00 Tehran (+03:30)
    utc_dt = datetime(2026, 11, 6, 15, 30, tzinfo=UTC)
    date_str = shamsi_date(utc_dt)
    assert date_str.startswith("1405/08/")

    dt_str = shamsi_datetime(utc_dt)
    assert "1405/08/" in dt_str
    assert "19:00" in dt_str


def test_order_status_badge_class_filter():
    assert "bg-amber-50" in order_status_badge_class(OrderStatus.PENDING_PAYMENT)
    assert "bg-emerald-50" in order_status_badge_class(OrderStatus.PAID)
    assert "bg-red-600" in order_status_badge_class(OrderStatus.PAYMENT_REVIEW)


def test_discount_percent_filter():
    assert discount_percent(150_000, 200_000) == "۲۵٪"
    assert discount_percent({"user_price": 75_000, "retail_price": 100_000}) == "۲۵٪"
    assert discount_percent({"user_price": 100_000, "retail_price": 100_000}) == ""
    assert discount_percent({"user_price": 120_000, "retail_price": 100_000}) == ""
    assert discount_percent(None) == ""
    assert discount_percent({"user_price": None, "retail_price": 100_000}) == ""


@pytest.mark.django_db
def test_discount_percent_filter_with_pricing_service_output(variant, user):
    """Test discount_percent with p dict built exactly as HomeView/ProductListView do."""
    from apps.pricing.models import GroupPrice
    from apps.pricing.services import PricingService

    # Base retail: 200,000; GroupPrice for wholesale_1: 150,000 (25% discount)
    user.customer_group = CustomerGroup.WHOLESALE_1
    user.save(update_fields=["customer_group"])

    GroupPrice.objects.create(
        variant=variant,
        group=CustomerGroup.WHOLESALE_1,
        min_quantity=1,
        price=150_000,
    )

    # Replicate view construction in HomeView / ProductListView:
    price_res = PricingService.get_unit_price(variant=variant, user=user, quantity=1)
    p_dict = {
        "product": variant.product,
        "default_variant": variant,
        "user_price": price_res.unit_price,
        "retail_price": variant.product.base_retail_price,
        "has_discount": price_res.unit_price is not None
        and price_res.unit_price < variant.product.base_retail_price,
    }

    # Base retail is 250,000; GroupPrice for wholesale_1 is 150,000 -> (250-150)/250 = 40% discount
    assert p_dict["has_discount"] is True
    assert discount_percent(p_dict) == "۴۰٪"

    # Now test for retail user without discount:
    user.customer_group = CustomerGroup.RETAIL
    user.save(update_fields=["customer_group"])
    price_res_retail = PricingService.get_unit_price(variant=variant, user=user, quantity=1)
    p_dict_retail = {
        "product": variant.product,
        "default_variant": variant,
        "user_price": price_res_retail.unit_price,
        "retail_price": variant.product.base_retail_price,
        "has_discount": price_res_retail.unit_price is not None
        and price_res_retail.unit_price < variant.product.base_retail_price,
    }
    assert p_dict_retail["has_discount"] is False
    assert discount_percent(p_dict_retail) == ""


@pytest.mark.django_db
def test_home_page_wholesale_callout_for_retail_and_wholesale_users(client, user):
    # 1. Anonymous visitor sees wholesale apply CTA
    resp_anon = client.get(reverse("home"))
    assert resp_anon.status_code == 200
    content_anon = resp_anon.content.decode("utf-8")
    assert "ثبت اطلاعات و دریافت حساب عمده" in content_anon
    assert "پنل همکار گرامی" not in content_anon

    # 2. Wholesale partner sees partner banner instead of apply CTA
    user.customer_group = CustomerGroup.WHOLESALE_1
    user.save(update_fields=["customer_group"])
    client.force_login(user)

    resp_ws = client.get(reverse("home"))
    assert resp_ws.status_code == 200
    content_ws = resp_ws.content.decode("utf-8")
    assert "پنل همکار گرامی" in content_ws
    assert "مشاهده کالاها با قیمت همکار" in content_ws
    assert "ثبت اطلاعات و دریافت حساب عمده" not in content_ws

    # 3. VIP user sees neutral VIP copy
    user.customer_group = CustomerGroup.VIP
    user.save(update_fields=["customer_group"])
    resp_vip = client.get(reverse("home"))
    assert resp_vip.status_code == 200
    content_vip = resp_vip.content.decode("utf-8")
    assert "پنل ویژه مشتریان VIP" in content_vip
    assert "کاربر ویژه SHABSHAH" in content_vip
    assert "مشاهده محصولات با تخفیف ویژه" in content_vip
    assert "ثبت اطلاعات و دریافت حساب عمده" not in content_vip


# ─── 5. OBVERSE Lookbook & Cart JSON API Tests ───────────────────────────


@pytest.mark.django_db
def test_home_renders_obverse_lookbook_when_looks_seeded(client):
    import json
    import re

    from django.core.management import call_command

    call_command("seed_obverse_looks")

    resp = client.get(reverse("home"))
    assert resp.status_code == 200
    content = resp.content.decode("utf-8")

    assert "obverse-looks-data" in content
    assert "obverse-cart-data" in content
    assert "obverse.js" in content
    assert "/05" in content

    match = re.search(
        r'<script id="obverse-looks-data" type="application/json">(.*?)</script>',
        content,
        re.DOTALL,
    )
    assert match is not None
    looks_json = json.loads(match.group(1))
    assert len(looks_json) == 5
    assert looks_json[0]["collab"] == "Asker × KODA"
    assert looks_json[0]["items"][0]["name"] == "ترنچ‌کت فنی AK 07"


@pytest.mark.django_db
def test_lookbook_payload_uses_wholesale_pricing(client, product, variant, brand, season):
    from apps.products.models import Look, LookHotspot
    from apps.products.services import build_lookbook_payload

    look = Look.objects.create(
        collab=brand,
        season=season,
        title="Asker × KODA",
        slug="asker-koda-test",
        image_url="https://images.higgs.ai/test.png",
        display_order=1,
    )
    LookHotspot.objects.create(
        look=look,
        product=product,
        x=0.44,
        y=0.38,
        preferred_side=LookHotspot.TagSide.LEFT,
        crop_zoom=2.6,
    )

    GroupPrice.objects.create(
        variant=variant,
        group=CustomerGroup.WHOLESALE_1,
        min_quantity=1,
        price=175_000,
    )

    retail_payload = build_lookbook_payload(user=None)
    assert len(retail_payload) == 1
    assert retail_payload[0]["items"][0]["price"] == 250_000

    ws_user = User.objects.create_user(
        phone_number="09127776655",
        password="testpassword123",
        customer_group=CustomerGroup.WHOLESALE_1,
    )
    ws_payload = build_lookbook_payload(user=ws_user)
    assert ws_payload[0]["items"][0]["price"] == 175_000


@pytest.mark.django_db
def test_cart_json_apis_add_update_remove_and_idor(client, user, other_user, variant):
    import json

    client.force_login(user)

    # 1. Summary initially empty
    res_sum = client.get(reverse("cart:api_summary"))
    assert res_sum.status_code == 200
    assert res_sum.json()["cart"]["total_quantity"] == 0

    # 2. Add item via JSON
    res_add = client.post(
        reverse("cart:api_add"),
        data=json.dumps({"variant_id": variant.id, "quantity": 2}),
        content_type="application/json",
    )
    assert res_add.status_code == 200
    add_data = res_add.json()
    assert add_data["ok"] is True
    assert add_data["cart"]["total_quantity"] == 2
    item_id = add_data["added_item_id"]

    # 3. Exceeding stock rejected
    res_over = client.post(
        reverse("cart:api_update", kwargs={"item_id": item_id}),
        data=json.dumps({"quantity": variant.stock + 50}),
        content_type="application/json",
    )
    assert res_over.status_code == 400
    assert res_over.json()["ok"] is False

    # 4. Update quantity validly
    res_upd = client.post(
        reverse("cart:api_update", kwargs={"item_id": item_id}),
        data=json.dumps({"quantity": 3}),
        content_type="application/json",
    )
    assert res_upd.status_code == 200
    assert res_upd.json()["cart"]["total_quantity"] == 3

    # 5. IDOR protection: other user cannot update or remove this item
    other_client = Client()
    other_client.force_login(other_user)
    res_idor = other_client.post(
        reverse("cart:api_remove", kwargs={"item_id": item_id}),
        data=json.dumps({}),
        content_type="application/json",
    )
    assert res_idor.status_code == 404

    # 6. Owner removes item cleanly
    res_rem = client.post(
        reverse("cart:api_remove", kwargs={"item_id": item_id}),
        data=json.dumps({}),
        content_type="application/json",
    )
    assert res_rem.status_code == 200
    assert res_rem.json()["cart"]["is_empty"] is True


@pytest.mark.django_db
def test_catalog_and_product_detail_render_color_size_and_crop_fallback(client):
    from django.core.management import call_command

    call_command("seed_obverse_looks")

    res_list = client.get(reverse("products:list"), {"size": "M", "season": "AW26"})
    assert res_list.status_code == 200
    list_html = res_list.content.decode("utf-8")
    assert "ترنچ‌کت فنی AK 07" in list_html
    assert "obv-crop-img" in list_html

    res_detail = client.get(reverse("products:detail", kwargs={"slug": "ak-07-tech-trench"}))
    assert res_detail.status_code == 200
    detail_html = res_detail.content.decode("utf-8")
    assert "product-variants-data" in detail_html
    assert "انتخاب رنگ:" in detail_html
    assert "انتخاب سایز:" in detail_html
    assert "نمای جزئیات" in detail_html

    res_fav = client.get("/favicon.ico")
    assert res_fav.status_code == 302


@pytest.mark.django_db
def test_store_branding_centralized_in_lookbook_and_preloader(client):
    from django.core.management import call_command
    from django.test import override_settings

    call_command("seed_obverse_looks")

    resp = client.get(reverse("home"))
    assert resp.status_code == 200
    html = resp.content.decode("utf-8")
    assert "<title>SHABSHAH | آرشیو پوشاک</title>" in html
    assert '<span class="loader-char"><i>S</i></span>' in html

    with override_settings(STORE_NAME="CUSTOM", STORE_NAME_FA="CUSTOM"):
        resp_custom = client.get(reverse("home"))
        custom_html = resp_custom.content.decode("utf-8")
        assert "<title>CUSTOM | آرشیو پوشاک</title>" in custom_html
        assert '<span class="loader-char"><i>C</i></span>' in custom_html
        assert '<span class="loader-char"><i>M</i></span>' in custom_html


@pytest.mark.django_db
def test_healthz_endpoint_returns_ok_without_creating_cart():
    from apps.cart.models import Cart

    c = Client()
    initial_carts = Cart.objects.count()
    resp = c.get("/healthz/")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["store"] == "SHABSHAH"
    assert Cart.objects.count() == initial_carts


@pytest.mark.django_db
def test_bootstrap_store_command_is_idempotent(monkeypatch):
    from django.core.management import call_command

    from apps.products.models import Look
    from apps.shipping.models import Province, ShippingMethod

    monkeypatch.setenv("AUTO_SEED_LOOKBOOK", "True")
    monkeypatch.setenv("DJANGO_SUPERUSER_PHONE", "09120009999")
    monkeypatch.setenv("DJANGO_SUPERUSER_PASSWORD", "BootstrapPass123!")

    call_command("bootstrap_store")
    assert Province.objects.count() == 31
    assert ShippingMethod.objects.count() == 1
    assert Look.objects.count() == 5
    assert User.objects.filter(phone_number="09120009999", is_superuser=True).exists()

    # Running a second time must not duplicate or crash
    call_command("bootstrap_store")
    assert Province.objects.count() == 31
    assert ShippingMethod.objects.count() == 1
    assert Look.objects.count() == 5


@pytest.mark.django_db
def test_group1_product_detail_sanitized_specs_size_label_and_alpine_csp(client):
    from django.core.management import call_command

    call_command("seed_obverse_looks")

    res = client.get(reverse("products:detail", kwargs={"slug": "ak-07-tech-trench"}))
    assert res.status_code == 200
    html = res.content.decode("utf-8")

    # 1.1: internal seed keys must never appear in Technical Specs
    assert "usd_reference" not in html
    assert "swatches" not in html

    # 1.2: size selector displays selectedSize, not selectedSku
    assert 'x-text="selectedSize"' in html

    # 1.3: Alpine CSP compliance on quantity controls
    assert "x-model.number" not in html
    assert "$event" not in html
    assert 'increaseQuantity()"' not in html
    assert '@click="increaseQuantity"' in html
    assert ':value="quantity"' in html


@pytest.mark.django_db
def test_group1_catalog_deduplicates_sizes_and_colors_and_normalize_command(client):
    from io import StringIO

    from django.core.management import call_command

    call_command("seed_obverse_looks")

    # Also inject a legacy parenthesized color to test normalize_variant_colors
    v = ProductVariant.objects.filter(color_name="ذغالی").first()
    assert v is not None
    ProductVariant.objects.filter(pk=v.pk).update(color_name="ذغالی (Carbon)")

    # Dry-run should report without mutating
    out_dry = StringIO()
    call_command("normalize_variant_colors", "--dry-run", stdout=out_dry)
    assert "DRY-RUN" in out_dry.getvalue()
    v.refresh_from_db()
    assert v.color_name == "ذغالی (Carbon)"

    # Live run fixes and is idempotent
    out_apply = StringIO()
    call_command("normalize_variant_colors", stdout=out_apply)
    assert "APPLIED" in out_apply.getvalue()
    v.refresh_from_db()
    assert v.color_name == "ذغالی"

    out_second = StringIO()
    call_command("normalize_variant_colors", stdout=out_second)
    assert "0 واریانت به‌روزرسانی" in out_second.getvalue()

    res = client.get(reverse("products:list"))
    assert res.status_code == 200
    sizes = res.context["available_sizes"]
    colors = res.context["available_colors"]
    assert sizes == ["S", "M", "L", "XL"]
    assert "ذغالی (Carbon)" not in colors
    assert "مشکی (Black)" not in colors
    assert colors.count("ذغالی") == 1
    assert colors.count("مشکی") == 1


@pytest.mark.django_db
def test_group1_cart_displays_look_crop_thumbnail_and_checkout_next_flow(client):
    from django.core.management import call_command

    call_command("seed_obverse_looks")
    variant = ProductVariant.objects.get(sku="AK-07-TECH-TRENCH-1-M")

    # Guest adds item -> /cart/ shows Lookbook crop image and login/register notice with next
    client.post(reverse("cart:add"), {"variant_id": variant.id, "quantity": 1})
    cart_res = client.get(reverse("cart:detail"))
    assert cart_res.status_code == 200
    cart_html = cart_res.content.decode("utf-8")
    assert "obv-crop-img" in cart_html
    assert "next=/orders/checkout/" in cart_html

    # Registering with ?next=/orders/checkout/ preserves guest cart & redirects to checkout
    reg_res = client.post(
        reverse("accounts:register") + "?next=/orders/checkout/",
        {
            "first_name": "نازنین",
            "last_name": "راد",
            "phone_number": "09123334455",
            "email": "",
            "password": "StrongPass123!",
            "password_confirm": "StrongPass123!",
            "next": "/orders/checkout/",
        },
    )
    assert reg_res.status_code == 302
    assert reg_res.url == "/orders/checkout/"


@pytest.mark.django_db
def test_group2_mobile_responsive_controls_and_css_assets(client):
    from django.conf import settings
    from django.core.management import call_command

    call_command("seed_obverse_looks")

    res = client.get(reverse("products:list"))
    assert res.status_code == 200
    html = res.content.decode("utf-8")
    assert "toggleFilters" in html
    assert "filtersPanelClass" in html
    assert "obv-filters-aside" in html

    css = (settings.BASE_DIR / "static" / "css" / "obverse.css").read_text(encoding="utf-8")
    assert "height: 100vh;" in css
    assert "height: 100dvh;" in css
    assert "env(safe-area-inset-top" in css
    assert "@media (max-width: 380px)" in css

    js = (settings.BASE_DIR / "static" / "js" / "obverse.js").read_text(encoding="utf-8")
    assert "infoEl.getBoundingClientRect()" in js
    assert "topSafeY" in js


@pytest.mark.django_db
def test_sticky_header_uses_opaque_backdrop_class(client):
    from django.conf import settings

    res = client.get(reverse("products:list"))
    assert res.status_code == 200
    assert "obv-sticky-header" in res.content.decode("utf-8")

    output_css = (settings.BASE_DIR / "static" / "css" / "output.css").read_text(encoding="utf-8")
    assert "obv-sticky-header" in output_css


@pytest.mark.django_db
def test_group4_custom_404_and_standalone_500_templates(client):
    from django.template.loader import render_to_string
    from django.test import override_settings

    with override_settings(DEBUG=False):
        res_404 = client.get("/this-page-does-not-exist-404-check/")
        assert res_404.status_code == 404
        html_404 = res_404.content.decode("utf-8")
        assert "صفحه مورد نظر یافت نشد" in html_404
        assert 'href="/products/"' in html_404

    # 500.html must render cleanly with completely empty context (zero DB/context processors)
    html_500 = render_to_string("500.html", {})
    assert "500" in html_500
    assert "SHABSHAH" in html_500
    assert 'href="/"' in html_500


@pytest.mark.django_db
def test_group4_quickview_size_guide_and_light_studio_loader(client):
    from django.conf import settings
    from django.core.management import call_command

    call_command("seed_obverse_looks")

    res = client.get(reverse("home"))
    assert res.status_code == 200
    html = res.content.decode("utf-8")
    assert "qvSizeGuideBox" in html

    css = (settings.BASE_DIR / "static" / "css" / "obverse.css").read_text(encoding="utf-8")
    assert ".loader {\n  position: fixed;" in css
    assert "background: var(--bg);" in css
    assert ".qv-size-guide-box" in css
    assert "min-height: 46px;" in css


@pytest.mark.django_db
def test_phase3_persian_localization_digits_and_consistency(client):
    from django.core.management import call_command

    call_command("seed_obverse_looks")

    res_home = client.get(reverse("home"))
    assert res_home.status_code == 200
    home_html = res_home.content.decode("utf-8")
    assert "Vazirmatn" in home_html
    assert "تمام‌صفحه" in home_html
    assert "سبد خرید" in home_html
    assert "جمع کل" in home_html
    assert 'class="qv-full-link"' in home_html

    res_reg = client.get(reverse("accounts:register"))
    assert res_reg.status_code == 200
    reg_html = res_reg.content.decode("utf-8")
    assert "btn-primary" in reg_html
    assert "bg-blue-600" not in reg_html

    res_detail = client.get(reverse("products:detail", kwargs={"slug": "ak-07-tech-trench"}))
    assert res_detail.status_code == 200
    detail_html = res_detail.content.decode("utf-8")
    assert "swatchClass(" in detail_html
    assert "۱۲,۴۰۰,۰۰۰ تومان" in detail_html
    assert "Asker × KODA" not in detail_html


@pytest.mark.django_db
def test_hotspot_touch_interaction_uses_pointer_type_and_targets(client):
    from django.conf import settings
    from django.core.management import call_command

    call_command("seed_obverse_looks")

    res = client.get(reverse("home"))
    assert res.status_code == 200

    js = (settings.BASE_DIR / "static" / "js" / "obverse.js").read_text(encoding="utf-8")
    # Must use pointerenter/pointerleave + event pointerType (not viewport width)
    assert "el.addEventListener('pointerenter'" in js
    assert "el.addEventListener('pointerleave'" in js
    assert "e.pointerType === 'touch'" in js
    assert "lastTouchTime" in js
    assert "is-touch-open" in js

    css = (settings.BASE_DIR / "static" / "css" / "obverse.css").read_text(encoding="utf-8")
    assert ".hotspot.is-touch-open .hs-size" in css
    assert "min-height: 42px;" in css
    assert "touch-action: manipulation;" in css


@pytest.mark.django_db
def test_product_list_mobile_filter_panel_and_clean_query_url_links(
    client, product, second_variant
):
    res = client.get(
        reverse("products:list"),
        {"size": "L", "color": second_variant.color_name, "ordering": "newest"},
    )
    assert res.status_code == 200
    html = res.content.decode("utf-8")

    # Mobile filter panel must NOT use static hidden lg:block which overrides Alpine 'is-open'
    assert "obv-filters-aside" in html
    assert 'class="hidden lg:block' not in html

    # Active filter remove links must not have trailing '&' when rebuilding query strings
    assert "&amp;&quot;" not in html
    assert '&"' not in html
    assert "color=" in html


@pytest.mark.django_db
def test_product_detail_no_static_bg_conflict_and_localized_detail_tag(client, product, variant):
    res = client.get(reverse("products:detail", kwargs={"slug": product.slug}))
    assert res.status_code == 200
    html = res.content.decode("utf-8")
    assert "LOOKBOOK DETAIL" not in html
    assert 'data-color="' in html
    assert "colorButtonClass(" in html
    # Buttons controlled by Alpine colorButtonClass/sizeButtonClass must not mix static bg-white
    assert 'data-color="' in html and 'hover:border-black/40"' not in html


@pytest.mark.django_db
def test_cart_detail_hides_raw_sku_and_shows_shipping_breakdown(
    client, user, product, variant, shipping_method
):
    client.force_login(user)
    cart = CartService.get_or_create_cart(user=user)
    CartService.add_item(cart=cart, variant=variant, quantity=1)

    res = client.get(reverse("cart:detail"))
    assert res.status_code == 200
    html = res.content.decode("utf-8")
    assert variant.sku not in html
    assert "جمع کالاها" in html
    assert "هزینه ارسال (تخمینی)" in html
    assert "مبلغ قابل پرداخت" in html


@pytest.mark.django_db
def test_checkout_shows_payment_preview_and_persian_delivery_days(
    client, user, address, product, variant, shipping_method
):
    client.force_login(user)
    cart = CartService.get_or_create_cart(user=user)
    CartService.add_item(cart=cart, variant=variant, quantity=1)

    res = client.get(reverse("orders:checkout"))
    assert res.status_code == 200
    html = res.content.decode("utf-8")
    assert "درگاه زرین‌پال" in html
    assert "روش پرداخت" in html
    assert "ثبت سفارش و ادامه به پرداخت" in html
    persian_min = str(shipping_method.delivery_min_days).translate(
        str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
    )
    assert persian_min in html


@pytest.mark.django_db
def test_lookbook_qv_link_and_non_blocking_preloader(client):
    from django.conf import settings
    from django.core.management import call_command

    call_command("seed_obverse_looks")
    res = client.get(reverse("home"))
    assert res.status_code == 200
    html = res.content.decode("utf-8")
    assert 'id="qvDetailLink" href="/products/' in html
    assert 'id="qvDetailLink" href="#"' not in html

    js = (settings.BASE_DIR / "static" / "js" / "obverse.js").read_text(encoding="utf-8")
    assert "finishLoaderImmediate" in js
    assert "preloadRemainingImages" in js


@pytest.mark.django_db
def test_secondary_templates_have_zero_blue_tailwind_cta_buttons(client, user, shipping_method):
    res_login = client.get(reverse("accounts:login"))
    assert res_login.status_code == 200
    login_html = res_login.content.decode("utf-8")
    assert "SHABSHAH ACCOUNT" not in login_html
    assert "حساب کاربری" in login_html

    client.force_login(user)
    for url_name in (
        "accounts:profile",
        "accounts:address_list",
        "accounts:address_create",
        "orders:list",
    ):
        res = client.get(reverse(url_name))
        assert res.status_code == 200
        page_html = res.content.decode("utf-8")
        assert "bg-blue-600" not in page_html
        assert "bg-blue-50" not in page_html


@pytest.mark.django_db
def test_query_url_clears_page_on_filter_change_or_removal(rf):
    from django.template import Context, Template

    req = rf.get("/products/", {"page": "3", "size": "M", "color": "مشکی", "ordering": "newest"})
    tpl = Template(
        "{% load core_tags %}"
        "drop_color={% query_url color='' %}|"
        "set_size={% query_url size='L' %}|"
        "set_page={% query_url page=2 %}"
    )
    rendered = tpl.render(Context({"request": req}))
    parts = dict(item.split("=", 1) for item in rendered.split("|"))

    assert "page=" not in parts["drop_color"]
    assert "color=" not in parts["drop_color"]
    assert "size=M" in parts["drop_color"]

    assert "page=" not in parts["set_size"]
    assert "size=L" in parts["set_size"]
    assert "color=" in parts["set_size"]

    assert "page=2" in parts["set_page"]
    assert "size=M" in parts["set_page"]


@pytest.mark.django_db
def test_cart_shipping_estimate_matches_checkout_above_and_below_threshold(
    client, user, address, product, variant, shipping_method
):
    # Shipping method in fixture: cost=35_000, free_over_amount=500_000; variant=250_000
    client.force_login(user)
    cart = CartService.get_or_create_cart(user=user)
    CartService.add_item(cart=cart, variant=variant, quantity=1)  # subtotal=250_000 (< 500_000)

    cart_res_below = client.get(reverse("cart:detail"))
    checkout_res_below = client.get(reverse("orders:checkout"))
    assert cart_res_below.status_code == 200
    assert checkout_res_below.status_code == 200
    assert (
        cart_res_below.context["cart_data"]["shipping_cost"]
        == checkout_res_below.context["methods_with_cost"][0]["cost"]
        == 35_000
    )

    # Increase to quantity=2 -> subtotal=500_000 (>= 500_000 threshold -> free shipping = 0)
    CartService.add_item(cart=cart, variant=variant, quantity=1)
    cart_res_above = client.get(reverse("cart:detail"))
    checkout_res_above = client.get(reverse("orders:checkout"))
    assert (
        cart_res_above.context["cart_data"]["shipping_cost"]
        == checkout_res_above.context["methods_with_cost"][0]["cost"]
        == 0
    )


@pytest.mark.django_db
def test_all_storefront_page_titles_include_brand_and_mobile_bag_drawer_safe(
    client, user, product, variant
):
    from django.conf import settings

    for path in (
        reverse("products:list"),
        reverse("accounts:login"),
        reverse("accounts:register"),
    ):
        res = client.get(path)
        assert res.status_code == 200
        html = res.content.decode("utf-8")
        assert "| SHABSHAH</title>" in html

    client.force_login(user)
    for path in (
        reverse("cart:detail"),
        reverse("accounts:profile"),
        reverse("accounts:address_list"),
        reverse("orders:list"),
    ):
        res = client.get(path)
        assert res.status_code == 200
        assert "| SHABSHAH</title>" in res.content.decode("utf-8")

    css = (settings.BASE_DIR / "static" / "css" / "obverse.css").read_text(encoding="utf-8")
    assert "max-width: min(440px, 100vw);" in css
    assert "max-width: 100vw;" in css


@pytest.mark.django_db
def test_size_and_color_filters_reduce_results_accurately_with_partial_dataset(
    client, category, brand, season
):
    p_xl = Product.objects.create(
        category=category,
        brand_collab=brand,
        season=season,
        code="XL-ONLY",
        title="کاپشن دارای سایز بزرگ",
        slug="jacket-with-xl",
        base_retail_price=300_000,
    )
    ProductVariant.objects.create(
        product=p_xl,
        name="زیتونی / XL",
        color_name="زیتونی",
        color_code="#4a4c48",
        size="XL",
        sku="SKU-JKT-XL",
        stock=5,
    )

    p_no_xl = Product.objects.create(
        category=category,
        brand_collab=brand,
        season=season,
        code="S-ONLY",
        title="شلوار بدون سایز بزرگ",
        slug="trouser-no-xl",
        base_retail_price=200_000,
    )
    ProductVariant.objects.create(
        product=p_no_xl,
        name="ذغالی / S",
        color_name="ذغالی",
        color_code="#1d1d1d",
        size="S",
        sku="SKU-TRS-S",
        stock=5,
    )

    url = reverse("products:list")
    res_all = client.get(url)
    assert res_all.context["total_results"] == 2

    res_xl = client.get(url, {"size": "XL"})
    assert res_xl.status_code == 200
    assert res_xl.context["total_results"] == 1
    html_xl = res_xl.content.decode("utf-8")
    assert "نمایش ۱ کالا" in html_xl
    assert p_xl.title in html_xl
    assert p_no_xl.title not in html_xl

    res_color = client.get(url, {"color": "ذغالی"})
    assert res_color.status_code == 200
    assert res_color.context["total_results"] == 1
    html_color = res_color.content.decode("utf-8")
    assert p_no_xl.title in html_color
    assert p_xl.title not in html_color


@pytest.mark.django_db
def test_product_ordering_and_csp_safe_auto_submit(client, category, brand, season):
    from django.conf import settings

    p_cheap = Product.objects.create(
        category=category,
        brand_collab=brand,
        season=season,
        code="ORD-1",
        title="کالای ارزان",
        slug="ord-cheap",
        base_retail_price=100_000,
    )
    p_mid = Product.objects.create(
        category=category,
        brand_collab=brand,
        season=season,
        code="ORD-2",
        title="کالای میانی",
        slug="ord-mid",
        base_retail_price=250_000,
    )
    p_exp = Product.objects.create(
        category=category,
        brand_collab=brand,
        season=season,
        code="ORD-3",
        title="کالای گران",
        slug="ord-exp",
        base_retail_price=500_000,
    )

    url = reverse("products:list")
    res_asc = client.get(url, {"ordering": "price_asc"})
    assert [i["product"] for i in res_asc.context["products_data"]] == [p_cheap, p_mid, p_exp]

    res_desc = client.get(url, {"ordering": "price_desc"})
    assert [i["product"] for i in res_desc.context["products_data"]] == [p_exp, p_mid, p_cheap]

    res_new = client.get(url, {"ordering": "newest"})
    assert [i["product"] for i in res_new.context["products_data"]] == [p_exp, p_mid, p_cheap]

    html = res_asc.content.decode("utf-8")
    assert "onchange=" not in html
    assert 'data-auto-submit="1"' in html

    js = (settings.BASE_DIR / "static" / "js" / "base_shell.js").read_text(encoding="utf-8")
    assert "data-auto-submit" in js
    assert "data-confirm-message" in js


@pytest.mark.django_db
def test_quickview_swatches_padding_prevents_active_ring_clipping():
    from django.conf import settings

    css = (settings.BASE_DIR / "static" / "css" / "obverse.css").read_text(encoding="utf-8")
    expected_rule = (
        ".swatches {\n  display: flex;\n  flex-wrap: wrap;\n"
        "  align-items: center;\n  gap: 10px;\n  padding: 6px;"
    )
    assert expected_rule in css
    assert "flex-shrink: 0;" in css


@pytest.mark.django_db
def test_search_inputs_use_clean_generic_placeholders(client):
    from django.core.management import call_command

    call_command("seed_obverse_looks")

    res_home = client.get(reverse("home"))
    assert res_home.status_code == 200
    home_html = res_home.content.decode("utf-8")
    assert "ترنچ، بوت، پارکا" not in home_html
    assert 'placeholder="نام کالا یا کد محصول..."' in home_html

    res_list = client.get(reverse("products:list"))
    assert res_list.status_code == 200
    assert 'placeholder="جست‌وجوی محصول یا کد مدل..."' in res_list.content.decode("utf-8")

    from django.conf import settings

    css = (settings.BASE_DIR / "static" / "css" / "obverse.css").read_text(encoding="utf-8")
    assert ".search-input::placeholder" in css


@pytest.mark.django_db
def test_phase1_lookbook_dynamic_sizes_and_numeric_sorting(brand, season, category):
    from apps.products.models import Look, LookHotspot
    from apps.products.services import build_lookbook_payload

    look = Look.objects.create(
        collab=brand,
        season=season,
        title="Numeric Shoe Look",
        slug="numeric-shoe-look",
        image_url="https://images.higgs.ai/shoe.png",
        display_order=1,
    )

    shoe = Product.objects.create(
        category=category,
        brand_collab=brand,
        season=season,
        code="SH 42",
        title="بوت عددی",
        slug="numeric-boot",
        base_retail_price=4_000_000,
    )
    for sz in ["42", "40", "43", "41"]:
        ProductVariant.objects.create(
            product=shoe,
            name=f"مشکی / {sz}",
            color_name="مشکی",
            color_code="#111111",
            size=sz,
            sku=f"SH42-{sz}",
            stock=3,
        )

    extended = Product.objects.create(
        category=category,
        brand_collab=brand,
        season=season,
        code="EX 01",
        title="کت سایز گسترده",
        slug="extended-coat",
        base_retail_price=6_000_000,
    )
    for sz in ["XXL", "XS", "S"]:
        ProductVariant.objects.create(
            product=extended,
            name=f"ذغالی / {sz}",
            color_name="ذغالی",
            color_code="#222222",
            size=sz,
            sku=f"EX01-{sz}",
            stock=2,
        )

    LookHotspot.objects.create(look=look, product=shoe, x=0.4, y=0.8)
    LookHotspot.objects.create(look=look, product=extended, x=0.5, y=0.4)

    payload = build_lookbook_payload()
    assert len(payload) == 1
    items = payload[0]["items"]
    assert items[0]["sizes"] == ["40", "41", "42", "43"]
    assert items[1]["sizes"] == ["XS", "S", "XXL"]


def test_phase1_obverse_js_strict_variant_lookup_dynamic_sizes_and_aspect_ratio():
    from django.conf import settings

    js = (settings.BASE_DIR / "static" / "js" / "obverse.js").read_text(encoding="utf-8")
    css = (settings.BASE_DIR / "static" / "css" / "obverse.css").read_text(encoding="utf-8")

    # No hardcoded S/M/L/XL size loops in hotspots or QuickView
    assert "['S', 'M', 'L', 'XL'].forEach" not in js
    assert "getItemSizes(item)" in js
    assert "findBestInStockVariant(item" in js

    # findVariant must NOT fall back to color.variants[0] when a size is requested
    fn_start = js.index("function findVariant(")
    fn_end = js.index("function findBestInStockVariant(")
    find_variant_body = js[fn_start:fn_end]
    assert "color.variants[0] ||\n      null" not in find_variant_body.split("if (!targetSize)")[1]

    # Dynamic natural aspect ratio & image onload layout
    assert "imgEl.naturalWidth / imgEl.naturalHeight" in js
    assert "img.addEventListener('load'" in js

    # Multi-row size chips supported cleanly in CSS
    assert "max-height: 110px;" in css
    assert "max-height: 140px;" in css


@pytest.mark.django_db
def test_phase3_unicode_persian_slug_and_no_false_out_of_stock_badge(
    client, category, brand, season
):
    p_fa = Product.objects.create(
        category=category,
        brand_collab=brand,
        season=season,
        code="FA-01",
        title="کاپشن فارسی تست",
        slug="کاپشن-فنی-تست",
        base_retail_price=1_500_000,
    )
    # Default variant has stock=0, secondary size M has stock=4
    v_def = p_fa.variants.get(is_default=True)
    v_def.stock = 0
    v_def.save(update_fields=["stock"])
    ProductVariant.objects.create(
        product=p_fa,
        color_name="مشکی",
        color_code="#111111",
        size="M",
        sku="FA01-BLK-M",
        stock=4,
    )

    detail_url = reverse("products:detail", kwargs={"slug": p_fa.slug})
    res_list = client.get(reverse("products:list"))
    assert res_list.status_code == 200
    list_html = res_list.content.decode("utf-8")
    assert p_fa.title in list_html
    assert "ناموجود" not in list_html

    res_detail = client.get(detail_url)
    assert res_detail.status_code == 200
    assert p_fa.title in res_detail.content.decode("utf-8")


@pytest.mark.django_db
def test_phase3_product_list_avoids_n_plus_one_queries(client, category, brand, season):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    for i in range(8):
        p = Product.objects.create(
            category=category,
            brand_collab=brand,
            season=season,
            code=f"N1-{i}",
            title=f"محصول تست کوئری {i}",
            slug=f"n1-prod-{i}",
            base_retail_price=500_000 + i * 10_000,
        )
        ProductVariant.objects.create(
            product=p,
            color_name="مشکی",
            color_code="#111111",
            size="M",
            sku=f"N1-{i}-M",
            stock=5,
        )

    # Warm session so session/cart creation queries don't skew catalog counts
    client.get(reverse("products:list"))

    with CaptureQueriesContext(connection) as ctx:
        res = client.get(reverse("products:list"))
        assert res.status_code == 200

    sqls = [q["sql"] for q in ctx]
    variant_queries = [s for s in sqls if 'FROM "products_productvariant"' in s]
    image_queries = [s for s in sqls if 'FROM "products_productimage"' in s]
    # Single prefetch for ProductVariant (plus 2 facet DISTINCT queries for sizes/colors)
    assert len(variant_queries) <= 3
    assert len(image_queries) == 1


@pytest.mark.django_db
def test_phase3_color_gallery_all_sizes_single_default_and_specs_mapping(
    client, category, brand, season, settings, tmp_path
):
    import json
    import re

    from django.conf import settings as dj_settings
    from django.core.files.uploadedfile import SimpleUploadedFile

    from apps.products.models import ProductImage

    settings.MEDIA_ROOT = tmp_path

    # 1. Single default variant with no color_name -> no fake color selector
    p_simple = Product.objects.create(
        category=category,
        title="محصول ساده تک‌تنوع",
        slug="simple-single-variant",
        base_retail_price=200_000,
        specs={"material": "کتان ارگانیک"},
    )
    res_simple = client.get(reverse("products:detail", kwargs={"slug": p_simple.slug}))
    assert res_simple.status_code == 200
    simple_html = res_simple.content.decode("utf-8")
    assert "جنس" in simple_html
    assert "کتان ارگانیک" in simple_html

    # 2. Color-linked ProductImage populates variants_payload image_url
    p_col = Product.objects.create(
        category=category,
        brand_collab=brand,
        season=season,
        title="کت دو رنگ",
        slug="two-color-coat",
        base_retail_price=900_000,
    )
    ProductVariant.objects.create(
        product=p_col,
        color_name="ذغالی",
        color_code="#222222",
        size="L",
        sku="COL-CHAR-L",
        stock=3,
    )
    ProductImage.objects.create(
        product=p_col,
        color_name="ذغالی",
        image=SimpleUploadedFile("charcoal.png", b"PNGDATA", content_type="image/png"),
        is_main=True,
    )

    res_col = client.get(reverse("products:detail", kwargs={"slug": p_col.slug}))
    assert res_col.status_code == 200
    col_html = res_col.content.decode("utf-8")
    assert "انتخاب سایز:" in col_html

    match = re.search(
        r'<script id="product-variants-data" type="application/json">(.*?)</script>',
        col_html,
        re.DOTALL,
    )
    assert match is not None
    variants_json = json.loads(match.group(1))
    charcoal_v = next(v for v in variants_json if v["color_name"] == "ذغالی")
    assert "charcoal" in charcoal_v["image_url"]

    js = (dj_settings.BASE_DIR / "static" / "js" / "product_detail.js").read_text(encoding="utf-8")
    assert "if (v.image_url)" in js
    assert "this.activeImage = String(v.image_url);" in js


@pytest.mark.django_db
def test_phase5_self_hosted_fonts_and_dynamic_season_and_shipping_threshold(client):
    from django.conf import settings as dj_settings
    from django.core.management import call_command
    from django.test import override_settings

    from config.settings.base import CONTENT_SECURITY_POLICY

    call_command("seed_obverse_looks")
    ShippingMethod.objects.create(
        code="phase5_ship",
        name="پست پیشتاز",
        cost=100_000,
        delivery_min_days=1,
        delivery_max_days=3,
        free_over_amount=7_500_000,
        is_active=True,
        display_order=1,
    )

    assert (dj_settings.BASE_DIR / "static" / "fonts" / "InterTight-Variable.woff2").exists()
    assert "https://fonts.googleapis.com" not in CONTENT_SECURITY_POLICY["DIRECTIVES"]["style-src"]
    assert "https://fonts.gstatic.com" not in CONTENT_SECURITY_POLICY["DIRECTIVES"]["font-src"]

    with override_settings(STORE_SEASON_LABEL="FW27 / SS28"):
        res_home = client.get(reverse("home"))
        res_list = client.get(reverse("products:list"))

    for res in (res_home, res_list):
        assert res.status_code == 200
        html = res.content.decode("utf-8")
        assert "fonts.googleapis.com" not in html
        assert "InterTight-Variable.woff2" in html
        assert "font-display: swap;" in html
        assert "FW27 / SS28" in html
        assert "۷,۵۰۰,۰۰۰ تومان" in html
        assert "۵,۰۰۰,۰۰۰ تومان" not in html


@pytest.mark.django_db
def test_phase5_order_detail_persian_digits_and_unified_studio_templates(
    client, user, address, shipping_method, variant
):
    from django.conf import settings as dj_settings

    client.force_login(user)
    cart = CartService.get_or_create_cart(user=user)
    CartService.add_item(cart=cart, variant=variant, quantity=3)
    client.post(
        reverse("orders:checkout"),
        {
            "address_id": address.id,
            "shipping_method_id": shipping_method.id,
            "checkout_token": "tok-phase5-detail",
        },
    )
    order = Order.objects.get(user=user)
    detail_html = client.get(
        reverse("orders:detail", kwargs={"order_number": order.order_number})
    ).content.decode("utf-8")
    assert "۳ عدد" in detail_html

    for rel in (
        "templates/cart/cart_detail.html",
        "templates/orders/checkout.html",
        "templates/orders/order_detail.html",
        "templates/orders/order_list.html",
        "templates/accounts/profile.html",
        "templates/accounts/address_form.html",
        "templates/accounts/wholesale_form.html",
        "templates/payments/callback.html",
    ):
        txt = (dj_settings.BASE_DIR / rel).read_text(encoding="utf-8")
        assert "rounded-2xl" not in txt, rel
        assert "bg-emerald-600" not in txt, rel


@pytest.mark.django_db
def test_lookbook_qv_size_guide_hidden_rule_mobile_hotspot_clamp_and_index_border():
    from django.conf import settings as dj_settings
    from django.core.management import call_command

    call_command("seed_obverse_looks")

    css_text = (dj_settings.BASE_DIR / "static/css/obverse.css").read_text(encoding="utf-8")
    js_text = (dj_settings.BASE_DIR / "static/js/obverse.js").read_text(encoding="utf-8")

    # 1. [hidden] must override .qv-reveal > * { display: block; } so size guide starts closed
    assert ".qv-size-guide-box[hidden]" in css_text
    assert "display: none !important;" in css_text
    assert "راهنمای سایز ▴" in js_text

    # 2. Touch-expanded hotspots must re-layout using expanded width (204)
    assert "hs.el.classList.contains('is-touch-open')" in js_text
    assert "Math.min(204, g.vw - 32)" in js_text
    assert "if (activeLayer) layoutLayer(activeLayer);" in js_text
    assert ".hotspot.is-open" in css_text

    # 3. Mobile active index card uses inset outline-offset to prevent top border clipping
    assert "outline-offset: -1px;" in css_text
    assert "padding-block: 2px;" in css_text

    # 4. Seeded categories use distinct category-appropriate size guides
    trench = Product.objects.get(slug="ak-07-tech-trench")
    boot = Product.objects.get(slug="ak-07-strap-boot")
    trouser = Product.objects.get(slug="nh-09-pleat-trouser")
    assert "عرض ۵۴" in trench.size_guide
    assert "معادل" in boot.size_guide
    assert "کمر ۷۶" in trouser.size_guide


@pytest.mark.django_db
def test_color_linked_images_in_lookbook_quickview_and_cart_summary(tmp_path):
    from io import BytesIO

    from django.conf import settings as dj_settings
    from django.core.files.uploadedfile import SimpleUploadedFile
    from django.core.management import call_command
    from django.test import override_settings
    from PIL import Image

    from apps.cart.models import Cart
    from apps.cart.services import CartService
    from apps.cart.views import serialize_cart_summary
    from apps.products.models import ProductImage
    from apps.products.services import build_lookbook_payload

    call_command("seed_obverse_looks")
    trench = Product.objects.get(slug="ak-07-tech-trench")
    khaki_variant = ProductVariant.objects.get(product=trench, color_name="خاکی تیره", size="M")
    charcoal_variant = ProductVariant.objects.get(product=trench, color_name="ذغالی", size="M")

    buf = BytesIO()
    Image.new("RGB", (40, 40), color=(110, 112, 95)).save(buf, format="PNG")
    png_bytes = buf.getvalue()

    with override_settings(MEDIA_ROOT=tmp_path):
        ProductImage.objects.create(
            product=trench,
            color_name="خاکی تیره",
            image=SimpleUploadedFile("khaki.png", png_bytes, content_type="image/png"),
            is_main=False,
        )

        looks = build_lookbook_payload()
        trench_item = looks[0]["items"][0]
        colors_by_name = {c["name"]: c for c in trench_item["colors"]}
        assert "khaki" in colors_by_name["خاکی تیره"]["image_url"]
        assert colors_by_name["ذغالی"]["image_url"] == ""
        assert all("khaki" in v["image_url"] for v in colors_by_name["خاکی تیره"]["variants"])

        cart = Cart.objects.create(session_key="color-img-session")
        CartService.add_item(cart=cart, variant=khaki_variant, quantity=1)
        CartService.add_item(cart=cart, variant=charcoal_variant, quantity=1)

        serialized = serialize_cart_summary(cart)
        by_variant = {row["variant_id"]: row for row in serialized["items"]}

        # Khaki variant uses its dedicated color image without Lookbook crop
        assert "khaki" in by_variant[khaki_variant.id]["image_url"]
        assert by_variant[khaki_variant.id]["crop"]["is_look"] is False

        # Charcoal variant has no dedicated image and cleanly falls back to Lookbook crop
        assert by_variant[charcoal_variant.id]["image_url"] == looks[0]["image_url"]
        assert by_variant[charcoal_variant.id]["crop"]["is_look"] is True

    js_text = (dj_settings.BASE_DIR / "static/js/obverse.js").read_text(encoding="utf-8")
    css_text = (dj_settings.BASE_DIR / "static/css/obverse.css").read_text(encoding="utf-8")
    assert "resolveItemVisual" in js_text
    assert "is-product-photo" in js_text and "is-product-photo" in css_text
    assert "is-full-photo" in js_text and "is-full-photo" in css_text


@pytest.mark.django_db
def test_hotspot_cross_color_size_lookup_and_qv_initial_in_stock_color():
    from django.conf import settings as dj_settings
    from django.core.management import call_command

    from apps.products.services import build_lookbook_payload

    call_command("seed_obverse_looks")
    trouser = Product.objects.get(slug="nh-09-pleat-trouser")

    # Add a new color with an exclusive size XXL not present on the default color
    ProductVariant.objects.create(
        product=trouser,
        color_name="سبز زیتونی",
        color_code="#556b2f",
        size="XXL",
        sku="NH-09-PLEAT-TROUSER-OLIVE-XXL",
        stock=5,
        is_active=True,
    )

    looks = build_lookbook_payload()
    nh_trouser = looks[4]["items"][1]
    assert "XXL" in nh_trouser["sizes"]
    olive_color = next(c for c in nh_trouser["colors"] if c["name"] == "سبز زیتونی")
    assert any(v["size"] == "XXL" and v["stock"] == 5 for v in olive_color["variants"])

    js_text = (dj_settings.BASE_DIR / "static/js/obverse.js").read_text(encoding="utf-8")
    assert "findVariantForSizeAcrossColors" in js_text
    assert "findFirstInStockColorIdx" in js_text
    assert "findVariantColorName" in js_text
