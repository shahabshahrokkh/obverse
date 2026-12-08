"""
Tests for Step 4.3: Pricing Engine.

Full test matrix per Section 7-2:
- Guest user (anonymous)
- Retail group user
- Each wholesale level (wholesale_1, wholesale_2)
- VIP user
- CustomerPrice (active, expired, future, inactive)
- Sale + GroupPrice overlap (sale wins vs tier wins)
- Quantity below/above threshold
- Invalid data fallback (price > retail → fallback to retail + log ERROR)
- Model validation: price ≤ retail in clean()
- DB constraints (positive price, min_quantity ≥ 1, date range)
"""

from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.utils import timezone

from apps.accounts.models import CustomerGroup, User
from apps.pricing.models import CustomerPrice, GroupPrice, SalePrice
from apps.pricing.services import PricingService
from apps.products.models import Category, Product, ProductVariant

# ─── Fixtures ────────────────────────────────────────────────────────────


@pytest.fixture
def category(db):
    return Category.objects.create(name="قاب", slug="cases")


@pytest.fixture
def product(category):
    return Product.objects.create(
        category=category,
        title="قاب سیلیکونی",
        slug="silicone-case",
        base_retail_price=250_000,
    )


@pytest.fixture
def variant(product):
    """Default variant auto-created by signal."""
    return product.variants.get(is_default=True)


@pytest.fixture
def variant_with_override(product):
    """Variant with price_override different from base_retail_price."""
    return ProductVariant.objects.create(
        product=product,
        name="طلایی",
        sku="SKU-GOLD-PRICE",
        price_override=300_000,
        stock=10,
    )


@pytest.fixture
def guest_user():
    """Anonymous user (None)."""
    return None


@pytest.fixture
def retail_user(db):
    return User.objects.create_user(
        phone_number="09120000001",
        password="testpass123",
        first_name="خرده",
        last_name="کاربر",
        customer_group=CustomerGroup.RETAIL,
    )


@pytest.fixture
def wholesale1_user(db):
    return User.objects.create_user(
        phone_number="09120000002",
        password="testpass123",
        first_name="عمده",
        last_name="سطح۱",
        customer_group=CustomerGroup.WHOLESALE_1,
    )


@pytest.fixture
def wholesale2_user(db):
    return User.objects.create_user(
        phone_number="09120000003",
        password="testpass123",
        first_name="عمده",
        last_name="سطح۲",
        customer_group=CustomerGroup.WHOLESALE_2,
    )


@pytest.fixture
def vip_user(db):
    return User.objects.create_user(
        phone_number="09120000004",
        password="testpass123",
        first_name="ویژه",
        last_name="کاربر",
        customer_group=CustomerGroup.VIP,
    )


@pytest.fixture
def setup_group_prices(variant):
    """Create tiered group prices."""
    GroupPrice.objects.create(
        variant=variant,
        group=CustomerGroup.WHOLESALE_1,
        min_quantity=1,
        price=220_000,
    )
    GroupPrice.objects.create(
        variant=variant,
        group=CustomerGroup.WHOLESALE_1,
        min_quantity=10,
        price=200_000,
    )
    GroupPrice.objects.create(
        variant=variant,
        group=CustomerGroup.WHOLESALE_2,
        min_quantity=1,
        price=210_000,
    )
    GroupPrice.objects.create(
        variant=variant,
        group=CustomerGroup.VIP,
        min_quantity=1,
        price=190_000,
    )


@pytest.fixture
def active_sale(variant):
    """Active sale price."""
    now = timezone.now()
    return SalePrice.objects.create(
        variant=variant,
        price=215_000,
        starts_at=now - timedelta(hours=1),
        ends_at=now + timedelta(hours=24),
        is_active=True,
    )


# ─── Guest User Tests ───────────────────────────────────────────────────


@pytest.mark.django_db
class TestGuestPricing:
    def test_guest_gets_retail_no_sale(self, variant, guest_user):
        """Guest with no sale gets retail price."""
        result = PricingService.get_unit_price(variant, guest_user, 1)
        assert result.unit_price == 250_000
        assert result.source == "retail"

    def test_guest_gets_sale_price(self, variant, guest_user, active_sale):
        """Guest sees sale price when active."""
        result = PricingService.get_unit_price(variant, guest_user, 1)
        assert result.unit_price == 215_000
        assert result.source == "sale"


# ─── Retail User Tests ──────────────────────────────────────────────────


@pytest.mark.django_db
class TestRetailPricing:
    def test_retail_user_no_prices(self, variant, retail_user):
        """Retail user with no special prices gets retail."""
        result = PricingService.get_unit_price(variant, retail_user, 1)
        assert result.unit_price == 250_000
        assert result.source == "retail"

    def test_retail_user_with_sale(self, variant, retail_user, active_sale):
        """Retail user gets sale price when active."""
        result = PricingService.get_unit_price(variant, retail_user, 1)
        assert result.unit_price == 215_000
        assert result.source == "sale"


# ─── Wholesale Tests ────────────────────────────────────────────────────


@pytest.mark.django_db
class TestWholesalePricing:
    def test_wholesale1_qty_below_threshold(
        self,
        variant,
        wholesale1_user,
        setup_group_prices,
    ):
        """wholesale_1 buying 5 units gets tier-1 price (min_qty=1)."""
        result = PricingService.get_unit_price(
            variant,
            wholesale1_user,
            5,
        )
        assert result.unit_price == 220_000
        assert result.source == "group_tier"

    def test_wholesale1_qty_above_second_threshold(
        self,
        variant,
        wholesale1_user,
        setup_group_prices,
    ):
        """wholesale_1 buying 15 units gets tier-2 price (min_qty=10)."""
        result = PricingService.get_unit_price(
            variant,
            wholesale1_user,
            15,
        )
        assert result.unit_price == 200_000
        assert result.source == "group_tier"

    def test_wholesale1_with_sale_overlap_sale_wins(
        self,
        variant,
        wholesale1_user,
        setup_group_prices,
        active_sale,
    ):
        """Sale at 215K < GroupPrice at 220K → sale wins for qty < 10."""
        result = PricingService.get_unit_price(
            variant,
            wholesale1_user,
            5,
        )
        assert result.unit_price == 215_000
        assert result.source == "sale"

    def test_wholesale1_with_sale_overlap_tier_wins(
        self,
        variant,
        wholesale1_user,
        setup_group_prices,
        active_sale,
    ):
        """GroupPrice at 200K < Sale at 215K → group_tier wins for qty ≥ 10."""
        result = PricingService.get_unit_price(
            variant,
            wholesale1_user,
            15,
        )
        assert result.unit_price == 200_000
        assert result.source == "group_tier"

    def test_wholesale2_pricing(
        self,
        variant,
        wholesale2_user,
        setup_group_prices,
    ):
        """wholesale_2 gets their specific group price."""
        result = PricingService.get_unit_price(
            variant,
            wholesale2_user,
            1,
        )
        assert result.unit_price == 210_000
        assert result.source == "group_tier"


# ─── VIP Tests ───────────────────────────────────────────────────────────


@pytest.mark.django_db
class TestVIPPricing:
    def test_vip_gets_group_price(
        self,
        variant,
        vip_user,
        setup_group_prices,
    ):
        """VIP user gets their specific group price."""
        result = PricingService.get_unit_price(variant, vip_user, 1)
        assert result.unit_price == 190_000
        assert result.source == "group_tier"

    def test_vip_with_sale_group_wins(
        self,
        variant,
        vip_user,
        setup_group_prices,
        active_sale,
    ):
        """VIP at 190K < Sale at 215K → group_tier wins."""
        result = PricingService.get_unit_price(variant, vip_user, 1)
        assert result.unit_price == 190_000
        assert result.source == "group_tier"


# ─── CustomerPrice Tests ────────────────────────────────────────────────


@pytest.mark.django_db
class TestCustomerPricing:
    def test_active_customer_price_overrides_all(
        self,
        variant,
        wholesale1_user,
        setup_group_prices,
        active_sale,
    ):
        """Active CustomerPrice overrides group and sale prices."""
        CustomerPrice.objects.create(
            variant=variant,
            user=wholesale1_user,
            price=180_000,
            is_active=True,
        )
        result = PricingService.get_unit_price(
            variant,
            wholesale1_user,
            15,
        )
        assert result.unit_price == 180_000
        assert result.source == "customer"

    def test_expired_customer_price_ignored(self, variant, retail_user):
        """Expired CustomerPrice is ignored, falls back to retail."""
        now = timezone.now()
        CustomerPrice.objects.create(
            variant=variant,
            user=retail_user,
            price=180_000,
            is_active=True,
            starts_at=now - timedelta(days=30),
            ends_at=now - timedelta(days=1),
        )
        result = PricingService.get_unit_price(variant, retail_user, 1)
        assert result.unit_price == 250_000
        assert result.source == "retail"

    def test_future_customer_price_ignored(self, variant, retail_user):
        """Future CustomerPrice (starts_at in future) is ignored."""
        now = timezone.now()
        CustomerPrice.objects.create(
            variant=variant,
            user=retail_user,
            price=180_000,
            is_active=True,
            starts_at=now + timedelta(days=1),
            ends_at=now + timedelta(days=30),
        )
        result = PricingService.get_unit_price(variant, retail_user, 1)
        assert result.unit_price == 250_000
        assert result.source == "retail"

    def test_inactive_customer_price_ignored(self, variant, retail_user):
        """CustomerPrice with is_active=False is ignored."""
        CustomerPrice.objects.create(
            variant=variant,
            user=retail_user,
            price=180_000,
            is_active=False,
        )
        result = PricingService.get_unit_price(variant, retail_user, 1)
        assert result.unit_price == 250_000
        assert result.source == "retail"

    def test_customer_price_with_null_dates(self, variant, retail_user):
        """CustomerPrice with null dates is always valid if active."""
        CustomerPrice.objects.create(
            variant=variant,
            user=retail_user,
            price=200_000,
            is_active=True,
            starts_at=None,
            ends_at=None,
        )
        result = PricingService.get_unit_price(variant, retail_user, 1)
        assert result.unit_price == 200_000
        assert result.source == "customer"


# ─── Invalid Data Fallback Tests ────────────────────────────────────────


@pytest.mark.django_db
class TestInvalidDataFallback:
    def test_customer_price_above_retail_fallback(self, variant, retail_user, caplog):
        """CustomerPrice > Retail → fallback to retail with ERROR log."""
        # Bypass clean() by using bulk_create
        CustomerPrice.objects.bulk_create(
            [
                CustomerPrice(
                    variant=variant,
                    user=retail_user,
                    price=999_000,  # > retail 250K
                    is_active=True,
                ),
            ]
        )
        import logging

        with caplog.at_level(logging.ERROR):
            result = PricingService.get_unit_price(
                variant,
                retail_user,
                1,
            )
        assert result.unit_price == 250_000
        assert result.source == "retail"
        assert "CustomerPrice" in caplog.text
        assert "Falling back to Retail" in caplog.text

    def test_sale_price_above_retail_ignored(self, variant, guest_user, caplog):
        """SalePrice > Retail → ignored with ERROR log."""
        now = timezone.now()
        # Bypass clean() via bulk_create
        SalePrice.objects.bulk_create(
            [
                SalePrice(
                    variant=variant,
                    price=500_000,  # > retail 250K
                    starts_at=now - timedelta(hours=1),
                    ends_at=now + timedelta(hours=1),
                    is_active=True,
                ),
            ]
        )
        import logging

        with caplog.at_level(logging.ERROR):
            result = PricingService.get_unit_price(
                variant,
                guest_user,
                1,
            )
        assert result.unit_price == 250_000
        assert result.source == "retail"
        assert "SalePrice" in caplog.text

    def test_group_price_above_retail_ignored(self, variant, wholesale1_user, caplog):
        """GroupPrice > Retail → ignored with ERROR log."""
        GroupPrice.objects.bulk_create(
            [
                GroupPrice(
                    variant=variant,
                    group=CustomerGroup.WHOLESALE_1,
                    min_quantity=1,
                    price=300_000,  # > retail 250K
                ),
            ]
        )
        import logging

        with caplog.at_level(logging.ERROR):
            result = PricingService.get_unit_price(
                variant,
                wholesale1_user,
                1,
            )
        assert result.unit_price == 250_000
        assert result.source == "retail"
        assert "GroupPrice" in caplog.text


# ─── Variant with price_override Tests ──────────────────────────────────


@pytest.mark.django_db
class TestVariantPriceOverride:
    def test_variant_override_used_as_retail(self, variant_with_override):
        """Variant with price_override uses it as effective retail."""
        result = PricingService.get_unit_price(
            variant_with_override,
            None,
            1,
        )
        assert result.unit_price == 300_000
        assert result.source == "retail"

    def test_group_price_on_variant_override(self, variant_with_override, wholesale1_user):
        """GroupPrice respects variant's price_override as retail."""
        GroupPrice.objects.create(
            variant=variant_with_override,
            group=CustomerGroup.WHOLESALE_1,
            min_quantity=1,
            price=280_000,
        )
        result = PricingService.get_unit_price(
            variant_with_override,
            wholesale1_user,
            1,
        )
        assert result.unit_price == 280_000
        assert result.source == "group_tier"


# ─── Model Validation Tests ─────────────────────────────────────────────


@pytest.mark.django_db
class TestModelValidation:
    def test_group_price_clean_rejects_above_retail(self, variant):
        """GroupPrice.clean() rejects price > retail."""
        gp = GroupPrice(
            variant=variant,
            group=CustomerGroup.WHOLESALE_1,
            min_quantity=1,
            price=300_000,  # retail is 250K
        )
        with pytest.raises(ValidationError, match="قیمت گروهی"):
            gp.clean()

    def test_customer_price_clean_rejects_above_retail(self, variant, retail_user):
        """CustomerPrice.clean() rejects price > retail."""
        cp = CustomerPrice(
            variant=variant,
            user=retail_user,
            price=300_000,
        )
        with pytest.raises(ValidationError, match="قیمت اختصاصی"):
            cp.clean()

    def test_sale_price_clean_rejects_above_retail(self, variant):
        """SalePrice.clean() rejects price > retail."""
        now = timezone.now()
        sp = SalePrice(
            variant=variant,
            price=300_000,
            starts_at=now,
            ends_at=now + timedelta(hours=1),
        )
        with pytest.raises(ValidationError, match="قیمت حراجی"):
            sp.clean()

    def test_sale_price_clean_rejects_invalid_date_range(self, variant):
        """SalePrice.clean() rejects ends_at <= starts_at."""
        now = timezone.now()
        sp = SalePrice(
            variant=variant,
            price=200_000,
            starts_at=now,
            ends_at=now - timedelta(hours=1),
        )
        with pytest.raises(ValidationError, match="تاریخ پایان"):
            sp.clean()


# ─── DB Constraint Tests ────────────────────────────────────────────────


@pytest.mark.django_db
class TestDBConstraints:
    def test_group_price_negative_price(self, variant):
        """GroupPrice with negative price violates constraint."""
        with pytest.raises(IntegrityError):
            GroupPrice.objects.create(
                variant=variant,
                group=CustomerGroup.WHOLESALE_1,
                min_quantity=1,
                price=-10,
            )

    def test_group_price_zero_min_quantity(self, variant):
        """GroupPrice with min_quantity=0 violates constraint."""
        with pytest.raises(IntegrityError):
            GroupPrice.objects.create(
                variant=variant,
                group=CustomerGroup.WHOLESALE_1,
                min_quantity=0,
                price=200_000,
            )

    def test_group_price_unique_constraint(self, variant):
        """Duplicate (variant, group, min_quantity) violates unique."""
        GroupPrice.objects.create(
            variant=variant,
            group=CustomerGroup.WHOLESALE_1,
            min_quantity=1,
            price=220_000,
        )
        with pytest.raises(IntegrityError):
            GroupPrice.objects.create(
                variant=variant,
                group=CustomerGroup.WHOLESALE_1,
                min_quantity=1,
                price=210_000,
            )

    def test_sale_price_invalid_range_constraint(self, variant):
        """SalePrice with ends_at <= starts_at violates constraint."""
        now = timezone.now()
        with pytest.raises(IntegrityError):
            SalePrice.objects.create(
                variant=variant,
                price=200_000,
                starts_at=now,
                ends_at=now - timedelta(hours=1),
            )
