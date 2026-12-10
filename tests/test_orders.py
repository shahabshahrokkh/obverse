"""
Tests for Step 4.6: Orders Domain.

Covers:
- Order, OrderLine, StockMovement model creation and constraints
- State machine: allowed/disallowed transitions, terminal states
- OrderService.create_from_cart: atomic flow with stock deduction
- Idempotency: checkout_token prevents double submission
- Stock check: insufficient stock raises ValidationError
- Min order amount (D9): below-minimum subtotal is rejected
- Price snapshots: OrderLine captures correct price_source and snapshot fields
- Shipping cost: free_over_amount applied correctly
- OrderService.expire_order: idempotent stock release
- expire_unpaid_orders management command
- Race condition: concurrent stock deduction (simulated with F())
- Cart status transitions: cart → ordered after checkout
- Admin: read-only fields, no delete, status badge
"""

import uuid
from datetime import timedelta
from io import StringIO

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError
from django.utils import timezone

from apps.accounts.models import Address, CustomerGroup, CustomerGroupConfig, User
from apps.cart.models import Cart, CartStatus
from apps.cart.services import CartService
from apps.orders.models import (
    TERMINAL_STATUSES,
    Order,
    OrderLine,
    OrderStatus,
    StockMovement,
    StockMovementReason,
    _generate_order_number,
)
from apps.orders.services import ALLOWED_TRANSITIONS, OrderService
from apps.pricing.models import GroupPrice, SalePrice
from apps.products.models import Category, Product, ProductVariant
from apps.shipping.models import City, Province, ShippingMethod

# ─── Fixtures ────────────────────────────────────────────────────────────


@pytest.fixture
def province(db):
    return Province.objects.create(name="تهران", code="01")


@pytest.fixture
def city(province):
    return City.objects.create(province=province, name="تهران")


@pytest.fixture
def user(db):
    return User.objects.create_user(
        phone_number="09121234567",
        password="testpass123",
        first_name="علی",
        last_name="محمدی",
    )


@pytest.fixture
def wholesale_user(db):
    return User.objects.create_user(
        phone_number="09129876543",
        password="testpass123",
        first_name="رضا",
        last_name="احمدی",
        customer_group=CustomerGroup.WHOLESALE_1,
    )


@pytest.fixture
def address(user, province, city):
    return Address.objects.create(
        user=user,
        recipient_name="علی محمدی",
        recipient_phone="09121234567",
        province=province,
        city=city,
        postal_code="1234567890",
        address_line="خیابان ولیعصر، پلاک ۱۰",
    )


@pytest.fixture
def wholesale_address(wholesale_user, province, city):
    return Address.objects.create(
        user=wholesale_user,
        recipient_name="رضا احمدی",
        recipient_phone="09129876543",
        province=province,
        city=city,
        postal_code="9876543210",
        address_line="خیابان آزادی، پلاک ۲۰",
    )


@pytest.fixture
def category(db):
    return Category.objects.create(name="لوازم جانبی", slug="accessories")


@pytest.fixture
def product(category):
    return Product.objects.create(
        category=category,
        title="کاور ژله‌ای آیفون ۱۵",
        slug="jelly-case-iphone-15",
        base_retail_price=150_000,
    )


@pytest.fixture
def variant_a(product):
    """Default variant with stock=10."""
    v = product.variants.get(is_default=True)
    v.stock = 10
    v.save(update_fields=["stock"])
    return v


@pytest.fixture
def variant_b(product):
    """Second variant with stock=5."""
    return ProductVariant.objects.create(
        product=product,
        name="آبی",
        sku="JC-IPHONE15-BLUE",
        stock=5,
        color_code="#0000FF",
        is_active=True,
    )


@pytest.fixture
def shipping_method(db):
    return ShippingMethod.objects.create(
        code="post_express",
        name="پست پیشتاز",
        cost=25_000,
        delivery_min_days=1,
        delivery_max_days=3,
        free_over_amount=500_000,
        is_active=True,
    )


@pytest.fixture
def cart_with_items(user, variant_a, variant_b):
    """Open cart with two items for the user."""
    cart = CartService.get_or_create_cart(user=user)
    CartService.add_item(cart, variant_a, quantity=2)
    CartService.add_item(cart, variant_b, quantity=1)
    return cart


@pytest.fixture
def checkout_token():
    return f"tok_{uuid.uuid4().hex}"


# ─── Order Number Generation ────────────────────────────────────────────


class TestOrderNumberGeneration:
    def test_format(self):
        number = _generate_order_number()
        assert number.startswith("SH-")
        parts = number.split("-")
        assert len(parts) == 3
        assert len(parts[1]) == 6  # YYMMDD
        assert len(parts[2]) == 6  # random

    def test_uniqueness(self):
        numbers = {_generate_order_number() for _ in range(100)}
        assert len(numbers) == 100


# ─── Model Tests ─────────────────────────────────────────────────────────


class TestOrderModel:
    def test_create_order(self, user, address, shipping_method, variant_a, checkout_token):
        order = Order.objects.create(
            checkout_token=checkout_token,
            user=user,
            status=OrderStatus.PENDING_PAYMENT,
            recipient_name=address.recipient_name,
            recipient_phone=address.recipient_phone,
            province_name="تهران",
            city_name="تهران",
            postal_code=address.postal_code,
            address_line=address.address_line,
            subtotal=300_000,
            shipping_cost=25_000,
            total=325_000,
        )
        assert order.pk is not None
        assert order.order_number.startswith("SH-")
        assert str(order) == f"سفارش {order.order_number}"

    def test_checkout_token_unique(self, user, db):
        token = "unique_token_123"
        Order.objects.create(
            checkout_token=token,
            user=user,
            recipient_name="تست",
            recipient_phone="09121234567",
            province_name="تهران",
            city_name="تهران",
            postal_code="1234567890",
            address_line="تست",
            subtotal=100_000,
            shipping_cost=0,
            total=100_000,
        )
        with pytest.raises(IntegrityError):
            Order.objects.create(
                checkout_token=token,
                user=user,
                recipient_name="تست ۲",
                recipient_phone="09121234567",
                province_name="تهران",
                city_name="تهران",
                postal_code="1234567890",
                address_line="تست ۲",
                subtotal=50_000,
                shipping_cost=0,
                total=50_000,
            )

    def test_is_expired_property(self, user, db):
        order = Order.objects.create(
            checkout_token="exp_test",
            user=user,
            recipient_name="تست",
            recipient_phone="09121234567",
            province_name="تهران",
            city_name="تهران",
            postal_code="1234567890",
            address_line="تست",
            subtotal=100_000,
            shipping_cost=0,
            total=100_000,
            reserved_until=timezone.now() - timedelta(minutes=1),
        )
        assert order.is_expired is True

    def test_is_not_expired(self, user, db):
        order = Order.objects.create(
            checkout_token="not_exp_test",
            user=user,
            recipient_name="تست",
            recipient_phone="09121234567",
            province_name="تهران",
            city_name="تهران",
            postal_code="1234567890",
            address_line="تست",
            subtotal=100_000,
            shipping_cost=0,
            total=100_000,
            reserved_until=timezone.now() + timedelta(minutes=30),
        )
        assert order.is_expired is False


class TestOrderLineModel:
    def test_create_order_line(self, user, variant_a, db):
        order = Order.objects.create(
            checkout_token="ol_test",
            user=user,
            recipient_name="تست",
            recipient_phone="09121234567",
            province_name="تهران",
            city_name="تهران",
            postal_code="1234567890",
            address_line="تست",
            subtotal=150_000,
            shipping_cost=0,
            total=150_000,
        )
        line = OrderLine.objects.create(
            order=order,
            variant=variant_a,
            product_title_snapshot="کاور ژله‌ای آیفون ۱۵",
            variant_name_snapshot="پیش‌فرض",
            sku_snapshot=variant_a.sku,
            color_snapshot="",
            quantity=1,
            unit_price=150_000,
            price_source="retail",
            line_total=150_000,
        )
        assert line.pk is not None
        assert "کاور ژله‌ای" in str(line)

    def test_quantity_gte_1_constraint(self, user, variant_a, db):
        order = Order.objects.create(
            checkout_token="qty_test",
            user=user,
            recipient_name="تست",
            recipient_phone="09121234567",
            province_name="تهران",
            city_name="تهران",
            postal_code="1234567890",
            address_line="تست",
            subtotal=0,
            shipping_cost=0,
            total=0,
        )
        with pytest.raises(IntegrityError):
            OrderLine.objects.create(
                order=order,
                variant=variant_a,
                product_title_snapshot="تست",
                variant_name_snapshot="تست",
                sku_snapshot="TST",
                quantity=0,
                unit_price=100,
                price_source="retail",
                line_total=0,
            )


class TestStockMovementModel:
    def test_create_movement(self, variant_a, db):
        mv = StockMovement.objects.create(
            variant=variant_a,
            delta=-5,
            reason=StockMovementReason.RESERVE,
            note="تست رزرو",
        )
        assert mv.pk is not None
        assert "-5" in str(mv)

    def test_unique_constraint_order_variant_reason(self, user, variant_a, db):
        order = Order.objects.create(
            checkout_token="sm_uniq_test",
            user=user,
            recipient_name="تست",
            recipient_phone="09121234567",
            province_name="تهران",
            city_name="تهران",
            postal_code="1234567890",
            address_line="تست",
            subtotal=100_000,
            shipping_cost=0,
            total=100_000,
        )
        StockMovement.objects.create(
            variant=variant_a,
            delta=-2,
            reason=StockMovementReason.RESERVE,
            order=order,
        )
        with pytest.raises(IntegrityError):
            StockMovement.objects.create(
                variant=variant_a,
                delta=-2,
                reason=StockMovementReason.RESERVE,
                order=order,
            )

    def test_different_reasons_allowed(self, user, variant_a, db):
        order = Order.objects.create(
            checkout_token="sm_diff_reason",
            user=user,
            recipient_name="تست",
            recipient_phone="09121234567",
            province_name="تهران",
            city_name="تهران",
            postal_code="1234567890",
            address_line="تست",
            subtotal=100_000,
            shipping_cost=0,
            total=100_000,
        )
        StockMovement.objects.create(
            variant=variant_a,
            delta=-2,
            reason=StockMovementReason.RESERVE,
            order=order,
        )
        # Same order+variant but different reason → OK
        mv2 = StockMovement.objects.create(
            variant=variant_a,
            delta=2,
            reason=StockMovementReason.RELEASE,
            order=order,
        )
        assert mv2.pk is not None


# ─── State Machine Tests ────────────────────────────────────────────────


class TestStateMachine:
    def test_all_states_in_transition_table(self):
        """Every OrderStatus value must have an entry in ALLOWED_TRANSITIONS."""
        for status in OrderStatus.values:
            assert status in ALLOWED_TRANSITIONS

    def test_terminal_states_have_no_transitions(self):
        for status in TERMINAL_STATUSES:
            assert ALLOWED_TRANSITIONS[status] == frozenset()

    def test_valid_transition_pending_to_paid(self):
        assert OrderService.can_transition(
            OrderStatus.PENDING_PAYMENT,
            OrderStatus.PAID,
        )

    def test_valid_transition_pending_to_expired(self):
        assert OrderService.can_transition(
            OrderStatus.PENDING_PAYMENT,
            OrderStatus.EXPIRED,
        )

    def test_valid_transition_paid_to_processing(self):
        assert OrderService.can_transition(
            OrderStatus.PAID,
            OrderStatus.PROCESSING,
        )

    def test_valid_transition_payment_review_to_processing(self):
        assert OrderService.can_transition(
            OrderStatus.PAYMENT_REVIEW,
            OrderStatus.PROCESSING,
        )

    def test_valid_transition_expired_to_payment_review(self):
        assert OrderService.can_transition(
            OrderStatus.EXPIRED,
            OrderStatus.PAYMENT_REVIEW,
        )

    def test_invalid_transition_delivered_to_anything(self):
        for target in OrderStatus.values:
            assert not OrderService.can_transition(
                OrderStatus.DELIVERED,
                target,
            )

    def test_invalid_transition_paid_to_pending(self):
        """Cannot go backwards from paid to pending_payment."""
        assert not OrderService.can_transition(
            OrderStatus.PAID,
            OrderStatus.PENDING_PAYMENT,
        )

    def test_transition_service_valid(self, user, db):
        order = Order.objects.create(
            checkout_token="trans_valid",
            user=user,
            recipient_name="تست",
            recipient_phone="09121234567",
            province_name="تهران",
            city_name="تهران",
            postal_code="1234567890",
            address_line="تست",
            subtotal=100_000,
            shipping_cost=0,
            total=100_000,
            status=OrderStatus.PENDING_PAYMENT,
        )
        result = OrderService.transition(order, OrderStatus.PAID)
        assert result.status == OrderStatus.PAID

    def test_transition_service_invalid(self, user, db):
        order = Order.objects.create(
            checkout_token="trans_invalid",
            user=user,
            recipient_name="تست",
            recipient_phone="09121234567",
            province_name="تهران",
            city_name="تهران",
            postal_code="1234567890",
            address_line="تست",
            subtotal=100_000,
            shipping_cost=0,
            total=100_000,
            status=OrderStatus.PENDING_PAYMENT,
        )
        with pytest.raises(ValidationError, match="مجاز نیست"):
            OrderService.transition(order, OrderStatus.SHIPPED)

    def test_transition_from_terminal_raises(self, user, db):
        order = Order.objects.create(
            checkout_token="trans_terminal",
            user=user,
            recipient_name="تست",
            recipient_phone="09121234567",
            province_name="تهران",
            city_name="تهران",
            postal_code="1234567890",
            address_line="تست",
            subtotal=100_000,
            shipping_cost=0,
            total=100_000,
            status=OrderStatus.DELIVERED,
        )
        with pytest.raises(ValidationError, match="نهایی"):
            OrderService.transition(order, OrderStatus.CANCELLED)

    def test_transition_appends_admin_notes(self, user, db):
        order = Order.objects.create(
            checkout_token="trans_notes",
            user=user,
            recipient_name="تست",
            recipient_phone="09121234567",
            province_name="تهران",
            city_name="تهران",
            postal_code="1234567890",
            address_line="تست",
            subtotal=100_000,
            shipping_cost=0,
            total=100_000,
            status=OrderStatus.PAID,
        )
        OrderService.transition(
            order,
            OrderStatus.PROCESSING,
            admin_notes="در حال آماده‌سازی",
        )
        assert "آماده‌سازی" in order.admin_notes


# ─── Create From Cart Tests ─────────────────────────────────────────────


class TestCreateFromCart:
    def test_successful_order_creation(
        self,
        cart_with_items,
        user,
        address,
        shipping_method,
        checkout_token,
    ):
        order = OrderService.create_from_cart(
            cart=cart_with_items,
            user=user,
            address=address,
            shipping_method=shipping_method,
            checkout_token=checkout_token,
        )

        assert order.pk is not None
        assert order.status == OrderStatus.PENDING_PAYMENT
        assert order.user == user
        assert order.reserved_until is not None
        assert order.lines.count() == 2

        # Address snapshot
        assert order.recipient_name == "علی محمدی"
        assert order.province_name == "تهران"
        assert order.city_name == "تهران"

        # Shipping snapshot
        assert order.shipping_method_code == "post_express"
        assert order.shipping_method_name == "پست پیشتاز"

    def test_stock_deducted(
        self,
        cart_with_items,
        user,
        address,
        shipping_method,
        checkout_token,
        variant_a,
        variant_b,
    ):
        OrderService.create_from_cart(
            cart=cart_with_items,
            user=user,
            address=address,
            shipping_method=shipping_method,
            checkout_token=checkout_token,
        )

        variant_a.refresh_from_db()
        variant_b.refresh_from_db()
        assert variant_a.stock == 8  # 10 - 2
        assert variant_b.stock == 4  # 5 - 1

    def test_stock_movements_created(
        self,
        cart_with_items,
        user,
        address,
        shipping_method,
        checkout_token,
    ):
        order = OrderService.create_from_cart(
            cart=cart_with_items,
            user=user,
            address=address,
            shipping_method=shipping_method,
            checkout_token=checkout_token,
        )
        movements = StockMovement.objects.filter(
            order=order,
            reason=StockMovementReason.RESERVE,
        )
        assert movements.count() == 2
        for mv in movements:
            assert mv.delta < 0

    def test_price_snapshots(
        self,
        cart_with_items,
        user,
        address,
        shipping_method,
        checkout_token,
        variant_a,
    ):
        order = OrderService.create_from_cart(
            cart=cart_with_items,
            user=user,
            address=address,
            shipping_method=shipping_method,
            checkout_token=checkout_token,
        )
        line = order.lines.get(variant=variant_a)
        assert line.product_title_snapshot == "کاور ژله‌ای آیفون ۱۵"
        assert line.sku_snapshot == variant_a.sku
        assert line.variant_name_snapshot == variant_a.name
        assert line.unit_price == 150_000  # retail price
        assert line.price_source == "retail"
        assert line.line_total == 300_000  # 150000 * 2

    def test_cart_marked_ordered(
        self,
        cart_with_items,
        user,
        address,
        shipping_method,
        checkout_token,
    ):
        OrderService.create_from_cart(
            cart=cart_with_items,
            user=user,
            address=address,
            shipping_method=shipping_method,
            checkout_token=checkout_token,
        )
        cart_with_items.refresh_from_db()
        assert cart_with_items.status == CartStatus.ORDERED

    def test_idempotent_checkout_token(
        self,
        cart_with_items,
        user,
        address,
        shipping_method,
    ):
        """Same checkout_token returns same order (no duplicate)."""
        token = "idempotent_token_123"
        order1 = OrderService.create_from_cart(
            cart=cart_with_items,
            user=user,
            address=address,
            shipping_method=shipping_method,
            checkout_token=token,
        )
        # Cart is now ordered, create a new open cart for the re-attempt
        # But the token check happens first → returns existing order
        cart2 = Cart.objects.create(user=user, status=CartStatus.OPEN)
        order2 = OrderService.create_from_cart(
            cart=cart2,
            user=user,
            address=address,
            shipping_method=shipping_method,
            checkout_token=token,
        )
        assert order1.pk == order2.pk
        assert Order.objects.filter(checkout_token=token).count() == 1

    def test_empty_cart_rejected(self, user, address, shipping_method, checkout_token):
        empty_cart = CartService.get_or_create_cart(user=user)
        with pytest.raises(ValidationError, match="خالی"):
            OrderService.create_from_cart(
                cart=empty_cart,
                user=user,
                address=address,
                shipping_method=shipping_method,
                checkout_token=checkout_token,
            )

    def test_insufficient_stock_rejected(
        self, user, address, shipping_method, checkout_token, variant_a
    ):
        """Reject when requested qty exceeds stock."""
        cart = CartService.get_or_create_cart(user=user)
        CartService.add_item(cart, variant_a, quantity=8)

        # Reduce stock below what's in cart
        variant_a.stock = 3
        variant_a.save(update_fields=["stock"])

        with pytest.raises(ValidationError, match="موجودی"):
            OrderService.create_from_cart(
                cart=cart,
                user=user,
                address=address,
                shipping_method=shipping_method,
                checkout_token=checkout_token,
            )

    def test_non_open_cart_rejected(
        self, user, address, shipping_method, checkout_token, variant_a
    ):
        cart = CartService.get_or_create_cart(user=user)
        CartService.add_item(cart, variant_a, quantity=1)
        cart.status = CartStatus.ABANDONED
        cart.save(update_fields=["status"])

        with pytest.raises(ValidationError, match="قبلاً"):
            OrderService.create_from_cart(
                cart=cart,
                user=user,
                address=address,
                shipping_method=shipping_method,
                checkout_token=checkout_token,
            )

    def test_subtotal_calculation(
        self,
        cart_with_items,
        user,
        address,
        shipping_method,
        checkout_token,
    ):
        order = OrderService.create_from_cart(
            cart=cart_with_items,
            user=user,
            address=address,
            shipping_method=shipping_method,
            checkout_token=checkout_token,
        )
        # variant_a: 150_000 × 2 = 300_000
        # variant_b: 150_000 × 1 = 150_000
        # subtotal = 450_000
        assert order.subtotal == 450_000

    def test_shipping_cost_below_threshold(
        self,
        cart_with_items,
        user,
        address,
        shipping_method,
        checkout_token,
    ):
        """Subtotal 450k < free_over_amount 500k → shipping charged."""
        order = OrderService.create_from_cart(
            cart=cart_with_items,
            user=user,
            address=address,
            shipping_method=shipping_method,
            checkout_token=checkout_token,
        )
        assert order.shipping_cost == 25_000
        assert order.total == 475_000

    def test_shipping_cost_above_threshold(
        self,
        user,
        address,
        shipping_method,
        checkout_token,
        variant_a,
    ):
        """Subtotal >= free_over_amount → free shipping."""
        variant_a.stock = 100
        variant_a.save(update_fields=["stock"])

        cart = CartService.get_or_create_cart(user=user)
        CartService.add_item(cart, variant_a, quantity=4)  # 150k × 4 = 600k

        order = OrderService.create_from_cart(
            cart=cart,
            user=user,
            address=address,
            shipping_method=shipping_method,
            checkout_token=checkout_token,
        )
        assert order.shipping_cost == 0
        assert order.total == 600_000


# ─── Min Order Amount (D9) Tests ─────────────────────────────────────────


class TestMinOrderAmount:
    def test_below_min_rejected(
        self,
        wholesale_user,
        wholesale_address,
        shipping_method,
        category,
    ):
        """Wholesale user with min_order_amount > subtotal is rejected."""
        CustomerGroupConfig.objects.create(
            group=CustomerGroup.WHOLESALE_1,
            min_order_amount=1_000_000,
        )
        product = Product.objects.create(
            category=category,
            title="محصول ارزان",
            slug="cheap-product",
            base_retail_price=50_000,
        )
        variant = product.variants.get(is_default=True)
        variant.stock = 10
        variant.save(update_fields=["stock"])

        cart = CartService.get_or_create_cart(user=wholesale_user)
        CartService.add_item(cart, variant, quantity=1)  # 50k < 1M

        with pytest.raises(ValidationError, match="حداقل مبلغ"):
            OrderService.create_from_cart(
                cart=cart,
                user=wholesale_user,
                address=wholesale_address,
                shipping_method=shipping_method,
                checkout_token=f"tok_{uuid.uuid4().hex}",
            )

    def test_above_min_passes(
        self,
        wholesale_user,
        wholesale_address,
        shipping_method,
        category,
    ):
        """Wholesale user with subtotal >= min passes."""
        CustomerGroupConfig.objects.create(
            group=CustomerGroup.WHOLESALE_1,
            min_order_amount=100_000,
        )
        product = Product.objects.create(
            category=category,
            title="محصول باارزش",
            slug="expensive-product",
            base_retail_price=200_000,
        )
        variant = product.variants.get(is_default=True)
        variant.stock = 10
        variant.save(update_fields=["stock"])

        cart = CartService.get_or_create_cart(user=wholesale_user)
        CartService.add_item(cart, variant, quantity=1)  # 200k >= 100k

        order = OrderService.create_from_cart(
            cart=cart,
            user=wholesale_user,
            address=wholesale_address,
            shipping_method=shipping_method,
            checkout_token=f"tok_{uuid.uuid4().hex}",
        )
        assert order.pk is not None

    def test_no_config_means_no_minimum(
        self,
        cart_with_items,
        user,
        address,
        shipping_method,
        checkout_token,
    ):
        """No CustomerGroupConfig → no minimum enforced."""
        order = OrderService.create_from_cart(
            cart=cart_with_items,
            user=user,
            address=address,
            shipping_method=shipping_method,
            checkout_token=checkout_token,
        )
        assert order.pk is not None


# ─── Expire Order Tests ─────────────────────────────────────────────────


class TestExpireOrder:
    def test_expire_releases_stock(
        self,
        cart_with_items,
        user,
        address,
        shipping_method,
        checkout_token,
        variant_a,
        variant_b,
    ):
        order = OrderService.create_from_cart(
            cart=cart_with_items,
            user=user,
            address=address,
            shipping_method=shipping_method,
            checkout_token=checkout_token,
        )

        # Stock after order: A=8, B=4
        result = OrderService.expire_order(order)
        assert result is True

        order.refresh_from_db()
        assert order.status == OrderStatus.EXPIRED

        variant_a.refresh_from_db()
        variant_b.refresh_from_db()
        assert variant_a.stock == 10  # restored
        assert variant_b.stock == 5  # restored

    def test_expire_idempotent(
        self,
        cart_with_items,
        user,
        address,
        shipping_method,
        checkout_token,
    ):
        """Calling expire_order twice returns False the second time."""
        order = OrderService.create_from_cart(
            cart=cart_with_items,
            user=user,
            address=address,
            shipping_method=shipping_method,
            checkout_token=checkout_token,
        )
        assert OrderService.expire_order(order) is True
        assert OrderService.expire_order(order) is False

    def test_expire_release_stock_movements(
        self,
        cart_with_items,
        user,
        address,
        shipping_method,
        checkout_token,
    ):
        order = OrderService.create_from_cart(
            cart=cart_with_items,
            user=user,
            address=address,
            shipping_method=shipping_method,
            checkout_token=checkout_token,
        )
        OrderService.expire_order(order)

        releases = StockMovement.objects.filter(
            order=order,
            reason=StockMovementReason.RELEASE,
        )
        assert releases.count() == 2  # one per variant
        for mv in releases:
            assert mv.delta > 0

    def test_paid_order_not_expired(self, user, db):
        """Only pending_payment orders can be expired."""
        order = Order.objects.create(
            checkout_token="paid_no_expire",
            user=user,
            recipient_name="تست",
            recipient_phone="09121234567",
            province_name="تهران",
            city_name="تهران",
            postal_code="1234567890",
            address_line="تست",
            subtotal=100_000,
            shipping_cost=0,
            total=100_000,
            status=OrderStatus.PAID,
        )
        assert OrderService.expire_order(order) is False

    def test_transition_pending_to_cancelled_releases_stock_idempotently(
        self,
        cart_with_items,
        user,
        address,
        shipping_method,
        checkout_token,
        variant_a,
        variant_b,
    ):
        order = OrderService.create_from_cart(
            cart=cart_with_items,
            user=user,
            address=address,
            shipping_method=shipping_method,
            checkout_token=checkout_token,
        )
        variant_a.refresh_from_db()
        variant_b.refresh_from_db()
        assert variant_a.stock == 8
        assert variant_b.stock == 4

        OrderService.transition(order, OrderStatus.CANCELLED)
        variant_a.refresh_from_db()
        variant_b.refresh_from_db()
        assert order.status == OrderStatus.CANCELLED
        assert variant_a.stock == 10
        assert variant_b.stock == 5
        assert (
            StockMovement.objects.filter(order=order, reason=StockMovementReason.RELEASE).count()
            == 2
        )


# ─── Management Command Tests ───────────────────────────────────────────


class TestExpireUnpaidOrdersCommand:
    def test_command_expires_overdue_orders(
        self,
        cart_with_items,
        user,
        address,
        shipping_method,
        checkout_token,
    ):
        order = OrderService.create_from_cart(
            cart=cart_with_items,
            user=user,
            address=address,
            shipping_method=shipping_method,
            checkout_token=checkout_token,
        )
        # Set reserved_until in the past
        Order.objects.filter(pk=order.pk).update(
            reserved_until=timezone.now() - timedelta(minutes=1),
        )

        out = StringIO()
        call_command("expire_unpaid_orders", stdout=out)
        output = out.getvalue()
        assert "منقضی شد" in output

        order.refresh_from_db()
        assert order.status == OrderStatus.EXPIRED

    def test_command_no_overdue(self, db):
        out = StringIO()
        call_command("expire_unpaid_orders", stdout=out)
        assert "یافت نشد" in out.getvalue()

    def test_command_skips_paid(self, user, db):
        """Paid orders should not be touched even if reserved_until passed."""
        order = Order.objects.create(
            checkout_token="cmd_paid_skip",
            user=user,
            recipient_name="تست",
            recipient_phone="09121234567",
            province_name="تهران",
            city_name="تهران",
            postal_code="1234567890",
            address_line="تست",
            subtotal=100_000,
            shipping_cost=0,
            total=100_000,
            status=OrderStatus.PAID,
            reserved_until=timezone.now() - timedelta(hours=1),
        )
        out = StringIO()
        call_command("expire_unpaid_orders", stdout=out)
        order.refresh_from_db()
        assert order.status == OrderStatus.PAID


# ─── Price Source in OrderLine ───────────────────────────────────────────


class TestPriceSourceInOrderLine:
    def test_sale_price_captured(
        self,
        user,
        address,
        shipping_method,
        variant_a,
        province,
        city,
    ):
        """When a SalePrice is active, it should be captured in OrderLine."""
        now = timezone.now()
        SalePrice.objects.create(
            variant=variant_a,
            price=120_000,
            starts_at=now - timedelta(days=1),
            ends_at=now + timedelta(days=1),
            is_active=True,
        )

        cart = CartService.get_or_create_cart(user=user)
        CartService.add_item(cart, variant_a, quantity=1)

        token = f"tok_{uuid.uuid4().hex}"
        order = OrderService.create_from_cart(
            cart=cart,
            user=user,
            address=address,
            shipping_method=shipping_method,
            checkout_token=token,
        )

        line = order.lines.get(variant=variant_a)
        assert line.unit_price == 120_000
        assert line.price_source == "sale"

    def test_group_price_captured(
        self,
        wholesale_user,
        wholesale_address,
        shipping_method,
        variant_a,
    ):
        """GroupPrice for wholesale user should be captured."""
        GroupPrice.objects.create(
            variant=variant_a,
            group=CustomerGroup.WHOLESALE_1,
            min_quantity=1,
            price=100_000,
        )

        cart = CartService.get_or_create_cart(user=wholesale_user)
        CartService.add_item(cart, variant_a, quantity=2)

        token = f"tok_{uuid.uuid4().hex}"
        order = OrderService.create_from_cart(
            cart=cart,
            user=wholesale_user,
            address=wholesale_address,
            shipping_method=shipping_method,
            checkout_token=token,
        )

        line = order.lines.get(variant=variant_a)
        assert line.unit_price == 100_000
        assert line.price_source == "group_tier"
        assert line.line_total == 200_000


# ─── Admin Tests ─────────────────────────────────────────────────────────


class TestOrderAdmin:
    def test_admin_registered(self, db):
        from django.contrib.admin.sites import site

        assert Order in site._registry
        assert StockMovement in site._registry

    def test_admin_no_delete(self, db):
        from django.contrib.admin.sites import site

        order_admin = site._registry[Order]
        assert order_admin.has_delete_permission(request=None) is False

    def test_admin_readonly_financial_fields(self, db):
        from django.contrib.admin.sites import site

        order_admin = site._registry[Order]
        assert "subtotal" in order_admin.readonly_fields
        assert "total" in order_admin.readonly_fields
        assert "shipping_cost" in order_admin.readonly_fields

    def test_stock_movement_admin_readonly(self, db):
        from django.contrib.admin.sites import site

        sm_admin = site._registry[StockMovement]
        assert sm_admin.has_add_permission(request=None) is False
        assert sm_admin.has_change_permission(request=None) is False
        assert sm_admin.has_delete_permission(request=None) is False

    def test_status_badge_payment_review(self, user, db):
        from django.contrib.admin.sites import site

        order = Order.objects.create(
            checkout_token="badge_test",
            user=user,
            recipient_name="تست",
            recipient_phone="09121234567",
            province_name="تهران",
            city_name="تهران",
            postal_code="1234567890",
            address_line="تست",
            subtotal=100_000,
            shipping_cost=0,
            total=100_000,
            status=OrderStatus.PAYMENT_REVIEW,
        )
        order_admin = site._registry[Order]
        badge = order_admin.status_badge(order)
        assert "⚠" in str(badge)
        assert "dc3545" in str(badge)  # red color


class TestPhase2OrderIntegrityAndCancellation:
    def test_create_from_cart_idempotent_on_double_submit_after_cart_ordered(
        self, cart_with_items, user, address, shipping_method, checkout_token
    ):
        first_order = OrderService.create_from_cart(
            cart=cart_with_items,
            user=user,
            address=address,
            shipping_method=shipping_method,
            checkout_token=checkout_token,
        )
        cart_with_items.refresh_from_db()
        assert cart_with_items.status == CartStatus.ORDERED

        second_order = OrderService.create_from_cart(
            cart=cart_with_items,
            user=user,
            address=address,
            shipping_method=shipping_method,
            checkout_token=checkout_token,
        )
        assert second_order.pk == first_order.pk
        assert Order.objects.filter(checkout_token=checkout_token).count() == 1

    def test_create_from_cart_rejects_unpublished_product(
        self, cart_with_items, user, address, shipping_method, checkout_token, variant_a
    ):
        variant_a.product.is_published = False
        variant_a.product.save(update_fields=["is_published"])

        with pytest.raises(ValidationError, match="قابل سفارش نیست"):
            OrderService.create_from_cart(
                cart=cart_with_items,
                user=user,
                address=address,
                shipping_method=shipping_method,
                checkout_token=checkout_token,
            )

    def test_admin_paid_cancel_releases_stock_idempotently_but_processing_does_not(
        self,
        cart_with_items,
        user,
        address,
        shipping_method,
        variant_a,
        variant_b,
    ):
        from django.contrib.admin.sites import site
        from django.test import RequestFactory

        order_paid = OrderService.create_from_cart(
            cart=cart_with_items,
            user=user,
            address=address,
            shipping_method=shipping_method,
            checkout_token=f"tok_{uuid.uuid4().hex}",
        )
        OrderService.transition(order_paid, OrderStatus.PAID)

        # Admin save_model releases stock for unshipped PAID -> CANCELLED
        order_admin = site._registry[Order]
        rf = RequestFactory()
        req = rf.post("/")
        order_paid.status = OrderStatus.CANCELLED
        order_admin.save_model(req, order_paid, form=None, change=True)

        variant_a.refresh_from_db()
        variant_b.refresh_from_db()
        assert variant_a.stock == 10
        assert variant_b.stock == 5
        assert (
            StockMovement.objects.filter(
                order=order_paid, reason=StockMovementReason.RELEASE
            ).count()
            == 2
        )

        # Calling release_order_stock again is idempotent (no double release)
        from django.db import transaction

        with transaction.atomic():
            locked = Order.objects.select_for_update().get(pk=order_paid.pk)
            assert OrderService.release_order_stock(locked, note="dup") == 0
        variant_a.refresh_from_db()
        assert variant_a.stock == 10

        # PROCESSING -> CANCELLED must NOT auto-release stock
        cart2 = CartService.get_or_create_cart(user=user)
        CartService.add_item(cart2, variant_a, quantity=2)
        order_proc = OrderService.create_from_cart(
            cart=cart2,
            user=user,
            address=address,
            shipping_method=shipping_method,
            checkout_token=f"tok_{uuid.uuid4().hex}",
        )
        OrderService.transition(order_proc, OrderStatus.PAID)
        OrderService.transition(order_proc, OrderStatus.PROCESSING)
        variant_a.refresh_from_db()
        assert variant_a.stock == 8

        order_proc.status = OrderStatus.CANCELLED
        order_admin.save_model(req, order_proc, form=None, change=True)
        variant_a.refresh_from_db()
        assert variant_a.stock == 8
        assert (
            StockMovement.objects.filter(
                order=order_proc, reason=StockMovementReason.RELEASE
            ).count()
            == 0
        )

    def test_customer_cancel_pending_order_and_paid_guard(
        self,
        cart_with_items,
        user,
        user_factory,
        address,
        shipping_method,
        variant_a,
        client,
    ):
        from django.urls import reverse

        other_user = user_factory(phone_number="09128889900")

        order = OrderService.create_from_cart(
            cart=cart_with_items,
            user=user,
            address=address,
            shipping_method=shipping_method,
            checkout_token=f"tok_{uuid.uuid4().hex}",
        )
        cancel_url = reverse("orders:cancel", kwargs={"order_number": order.order_number})

        # GET rejected (405)
        client.force_login(user)
        assert client.get(cancel_url).status_code == 405

        # Other user blocked (404 IDOR)
        client.force_login(other_user)
        assert client.post(cancel_url).status_code == 404

        # Owner cancels PENDING_PAYMENT order
        client.force_login(user)
        res = client.post(cancel_url)
        assert res.status_code == 302
        order.refresh_from_db()
        variant_a.refresh_from_db()
        assert order.status == OrderStatus.CANCELLED
        assert variant_a.stock == 10

        # Paid order cannot be cancelled by customer (simulates concurrent payment confirmation)
        cart2 = CartService.get_or_create_cart(user=user)
        CartService.add_item(cart2, variant_a, quantity=1)
        order2 = OrderService.create_from_cart(
            cart=cart2,
            user=user,
            address=address,
            shipping_method=shipping_method,
            checkout_token=f"tok_{uuid.uuid4().hex}",
        )
        OrderService.transition(order2, OrderStatus.PAID)
        cancel_url2 = reverse("orders:cancel", kwargs={"order_number": order2.order_number})
        res2 = client.post(cancel_url2)
        assert res2.status_code == 302
        order2.refresh_from_db()
        variant_a.refresh_from_db()
        assert order2.status == OrderStatus.PAID
        assert variant_a.stock == 9
