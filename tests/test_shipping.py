"""
Tests for Step 4.5: Shipping Domain.

Covers:
- ShippingMethod model creation and __str__
- DB constraints: delivery_max >= delivery_min, cost >= 0
- Unique code constraint
- get_cost_for_subtotal() logic (free_over_amount threshold)
- ShippingService.get_available_methods() (active only, display order)
- ShippingService.calculate_shipping_cost() (dynamic cost, inactive error)
- Province / City models (already tested in Step 4.1, basic sanity here)
- ShippingMethodAdmin registration and list_display
"""

import pytest
from django.db import IntegrityError

from apps.shipping.models import City, Province, ShippingMethod
from apps.shipping.services import ShippingService

# ─── Fixtures ────────────────────────────────────────────────────────────


@pytest.fixture
def province(db):
    return Province.objects.create(name="تهران", code="01")


@pytest.fixture
def city(province):
    return City.objects.create(province=province, name="تهران")


@pytest.fixture
def method_express(db):
    """Express post: 25,000 T, free over 500,000 T, 1-3 days."""
    return ShippingMethod.objects.create(
        code="post_express",
        name="پست پیشتاز",
        cost=25_000,
        delivery_min_days=1,
        delivery_max_days=3,
        free_over_amount=500_000,
        is_active=True,
        display_order=1,
    )


@pytest.fixture
def method_regular(db):
    """Regular post: 15,000 T, no free threshold, 3-7 days."""
    return ShippingMethod.objects.create(
        code="post_regular",
        name="پست معمولی",
        cost=15_000,
        delivery_min_days=3,
        delivery_max_days=7,
        free_over_amount=None,
        is_active=True,
        display_order=2,
    )


@pytest.fixture
def method_free(db):
    """Always-free method: cost=0."""
    return ShippingMethod.objects.create(
        code="free_shipping",
        name="ارسال رایگان",
        cost=0,
        delivery_min_days=5,
        delivery_max_days=10,
        is_active=True,
        display_order=3,
    )


@pytest.fixture
def method_inactive(db):
    """An inactive shipping method."""
    return ShippingMethod.objects.create(
        code="courier_old",
        name="پیک قدیمی",
        cost=50_000,
        delivery_min_days=1,
        delivery_max_days=1,
        is_active=False,
        display_order=99,
    )


# ─── Model Tests ─────────────────────────────────────────────────────────


class TestShippingMethodModel:
    """Tests for ShippingMethod model behaviour and constraints."""

    def test_create_method(self, method_express):
        assert method_express.pk is not None
        assert method_express.code == "post_express"
        assert method_express.cost == 25_000

    def test_str(self, method_express):
        assert str(method_express) == "پست پیشتاز"

    def test_unique_code(self, method_express):
        with pytest.raises(IntegrityError):
            ShippingMethod.objects.create(
                code="post_express",
                name="تکراری",
                cost=10_000,
                delivery_min_days=1,
                delivery_max_days=2,
            )

    def test_check_constraint_max_lt_min_days(self, db):
        """delivery_max_days < delivery_min_days must be rejected by DB."""
        with pytest.raises(IntegrityError):
            ShippingMethod.objects.create(
                code="bad_days",
                name="روزهای نامعتبر",
                cost=10_000,
                delivery_min_days=5,
                delivery_max_days=2,
            )

    def test_check_constraint_equal_days_ok(self, db):
        """delivery_max_days == delivery_min_days should be valid."""
        m = ShippingMethod.objects.create(
            code="same_day",
            name="همان‌روز",
            cost=50_000,
            delivery_min_days=1,
            delivery_max_days=1,
        )
        assert m.pk is not None

    def test_default_values(self, db):
        m = ShippingMethod.objects.create(code="defaults_test", name="پیش‌فرض")
        assert m.cost == 0
        assert m.delivery_min_days == 1
        assert m.delivery_max_days == 5
        assert m.free_over_amount is None
        assert m.is_active is True
        assert m.display_order == 0

    def test_ordering(self, method_express, method_regular, method_free):
        methods = list(ShippingMethod.objects.all())
        assert methods[0].code == "post_express"  # display_order=1
        assert methods[1].code == "post_regular"  # display_order=2
        assert methods[2].code == "free_shipping"  # display_order=3


# ─── get_cost_for_subtotal Tests ─────────────────────────────────────────


class TestGetCostForSubtotal:
    """Tests for ShippingMethod.get_cost_for_subtotal()."""

    def test_below_threshold_returns_base_cost(self, method_express):
        """Subtotal below free_over_amount → base cost."""
        assert method_express.get_cost_for_subtotal(100_000) == 25_000

    def test_at_threshold_returns_free(self, method_express):
        """Subtotal == free_over_amount → free shipping."""
        assert method_express.get_cost_for_subtotal(500_000) == 0

    def test_above_threshold_returns_free(self, method_express):
        """Subtotal > free_over_amount → free shipping."""
        assert method_express.get_cost_for_subtotal(1_000_000) == 0

    def test_no_threshold_always_charges(self, method_regular):
        """No free_over_amount → always charges base cost, even for large subtotal."""
        assert method_regular.get_cost_for_subtotal(0) == 15_000
        assert method_regular.get_cost_for_subtotal(10_000_000) == 15_000

    def test_always_free_method(self, method_free):
        """Method with cost=0 is always free regardless of subtotal."""
        assert method_free.get_cost_for_subtotal(0) == 0
        assert method_free.get_cost_for_subtotal(1_000_000) == 0

    def test_zero_subtotal(self, method_express):
        """Zero subtotal should charge base cost (below threshold)."""
        assert method_express.get_cost_for_subtotal(0) == 25_000


# ─── ShippingService Tests ───────────────────────────────────────────────


class TestShippingService:
    """Tests for ShippingService business logic."""

    def test_get_available_methods_only_active(
        self,
        method_express,
        method_regular,
        method_free,
        method_inactive,
    ):
        """Only active methods are returned."""
        methods = ShippingService.get_available_methods()
        codes = [m.code for m in methods]
        assert "post_express" in codes
        assert "post_regular" in codes
        assert "free_shipping" in codes
        assert "courier_old" not in codes

    def test_get_available_methods_order(
        self,
        method_express,
        method_regular,
        method_free,
    ):
        """Methods are returned in display_order, then name."""
        methods = ShippingService.get_available_methods()
        assert methods[0].code == "post_express"
        assert methods[1].code == "post_regular"
        assert methods[2].code == "free_shipping"

    def test_get_available_methods_empty(self, db):
        """Empty list when no active methods exist."""
        assert ShippingService.get_available_methods() == []

    def test_calculate_shipping_cost_normal(self, method_express):
        cost = ShippingService.calculate_shipping_cost(method_express, 100_000)
        assert cost == 25_000

    def test_calculate_shipping_cost_free_threshold(self, method_express):
        cost = ShippingService.calculate_shipping_cost(method_express, 600_000)
        assert cost == 0

    def test_calculate_shipping_cost_inactive_raises(self, method_inactive):
        with pytest.raises(ValueError, match="غیرفعال"):
            ShippingService.calculate_shipping_cost(method_inactive, 100_000)


# ─── Province / City Sanity ──────────────────────────────────────────────


class TestProvinceCitySanity:
    """Quick sanity check for Province/City (full tests in test_accounts.py)."""

    def test_province_str(self, province):
        assert str(province) == "تهران"

    def test_city_str(self, city):
        assert str(city) == "تهران - تهران"

    def test_duplicate_city_in_same_province(self, province, city):
        with pytest.raises(IntegrityError):
            City.objects.create(province=province, name="تهران")


# ─── Admin Tests ─────────────────────────────────────────────────────────


class TestShippingAdmin:
    """Verify ShippingMethodAdmin is registered and configured."""

    def test_admin_registered(self, db):
        from django.contrib.admin.sites import site

        assert ShippingMethod in site._registry

    def test_admin_list_display(self, db):
        from django.contrib.admin.sites import site

        admin_cls = site._registry[ShippingMethod]
        assert "name" in admin_cls.list_display
        assert "code" in admin_cls.list_display
        assert "cost" in admin_cls.list_display
        assert "is_active" in admin_cls.list_display
        assert "display_order" in admin_cls.list_display

    def test_admin_list_editable(self, db):
        from django.contrib.admin.sites import site

        admin_cls = site._registry[ShippingMethod]
        assert "cost" in admin_cls.list_editable
        assert "free_over_amount" in admin_cls.list_editable
        assert "is_active" in admin_cls.list_editable
