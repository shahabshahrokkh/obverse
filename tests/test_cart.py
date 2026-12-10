"""
Tests for Step 4.4: Cart Domain.

Covers:
- Cart and CartItem models, DB constraints, and referential integrity
- CartService CRUD operations (add, update, remove, clear)
- Strict IDOR prevention (scoped to cart owner)
- Stock validation (display stock check)
- Dynamic pricing integration with PricingService (no price stored in CartItem)
- Tier shifts as quantity changes in cart
- Guest cart merge into authenticated user cart
- Signal: auto-merge guest cart on user login
- CartAdmin display and annotations
"""

import pytest
from django.contrib.auth import login
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.test import RequestFactory

from apps.accounts.models import CustomerGroup, User
from apps.cart.models import Cart, CartItem, CartStatus
from apps.cart.services import CartService
from apps.pricing.models import GroupPrice, SalePrice
from apps.products.models import Category, Product, ProductVariant

# ─── Fixtures ────────────────────────────────────────────────────────────


@pytest.fixture
def category(db):
    return Category.objects.create(name="لوازم جانبی", slug="accessories")


@pytest.fixture
def product(category):
    return Product.objects.create(
        category=category,
        title="کاور ژله‌ای آیفون",
        slug="jelly-case-iphone",
        base_retail_price=100_000,
    )


@pytest.fixture
def variant_1(product):
    """Primary variant with stock=20."""
    v = product.variants.get(is_default=True)
    v.stock = 20
    v.save(update_fields=["stock"])
    return v


@pytest.fixture
def variant_2(product):
    """Secondary variant with stock=5."""
    return ProductVariant.objects.create(
        product=product,
        name="شفاف دودی",
        sku="JELLY-SMOKE",
        price_override=120_000,
        stock=5,
    )


@pytest.fixture
def retail_user(db):
    return User.objects.create_user(
        phone_number="09121111111",
        password="password123",
        first_name="علی",
        last_name="رضایی",
        customer_group=CustomerGroup.RETAIL,
    )


@pytest.fixture
def other_user(db):
    return User.objects.create_user(
        phone_number="09122222222",
        password="password123",
        first_name="سارا",
        last_name="محمدی",
        customer_group=CustomerGroup.RETAIL,
    )


@pytest.fixture
def wholesale_user(db):
    return User.objects.create_user(
        phone_number="09123333333",
        password="password123",
        first_name="فروشگاه",
        last_name="عمده",
        customer_group=CustomerGroup.WHOLESALE_1,
    )


# ─── Model & DB Constraints Tests ───────────────────────────────────────


@pytest.mark.django_db
class TestCartModelConstraints:
    def test_cart_requires_user_or_session(self):
        """Cart must have either user or session_key."""
        with pytest.raises(IntegrityError):
            Cart.objects.create(user=None, session_key=None)

    def test_cart_created_with_user(self, retail_user):
        """Cart can be created with user only."""
        cart = Cart.objects.create(user=retail_user)
        assert cart.user == retail_user
        assert cart.session_key is None
        assert cart.status == CartStatus.OPEN
        assert "09121111111" in str(cart)

    def test_cart_created_with_session_key(self):
        """Cart can be created with session_key only."""
        cart = Cart.objects.create(session_key="test_session_12345")
        assert cart.user is None
        assert cart.session_key == "test_session_12345"
        assert cart.status == CartStatus.OPEN
        assert "مهمان" in str(cart)

    def test_unique_open_cart_per_user(self, retail_user):
        """A user can have only one OPEN cart at a time."""
        Cart.objects.create(user=retail_user, status=CartStatus.OPEN)
        with pytest.raises(IntegrityError):
            Cart.objects.create(user=retail_user, status=CartStatus.OPEN)

    def test_user_can_have_ordered_and_open_cart(self, retail_user):
        """A user can have an ordered/abandoned cart and an open cart simultaneously."""
        Cart.objects.create(user=retail_user, status=CartStatus.ORDERED)
        Cart.objects.create(user=retail_user, status=CartStatus.ABANDONED)
        open_cart = Cart.objects.create(user=retail_user, status=CartStatus.OPEN)
        assert open_cart.id is not None

    def test_unique_open_cart_per_session(self):
        """A guest session can have only one OPEN cart at a time."""
        Cart.objects.create(session_key="session_abc", status=CartStatus.OPEN)
        with pytest.raises(IntegrityError):
            Cart.objects.create(session_key="session_abc", status=CartStatus.OPEN)

    def test_cart_item_quantity_gte_1_constraint(self, retail_user, variant_1):
        """CartItem.quantity must be >= 1."""
        cart = Cart.objects.create(user=retail_user)
        with pytest.raises(IntegrityError):
            CartItem.objects.create(cart=cart, variant=variant_1, quantity=0)

    def test_unique_cart_variant_constraint(self, retail_user, variant_1):
        """Cannot have duplicate CartItem for the same (cart, variant)."""
        cart = Cart.objects.create(user=retail_user)
        CartItem.objects.create(cart=cart, variant=variant_1, quantity=1)
        with pytest.raises(IntegrityError):
            CartItem.objects.create(cart=cart, variant=variant_1, quantity=2)

    def test_cart_delete_cascades_items(self, retail_user, variant_1):
        """Deleting a Cart deletes all its CartItems (CASCADE)."""
        cart = Cart.objects.create(user=retail_user)
        item = CartItem.objects.create(cart=cart, variant=variant_1, quantity=2)
        cart.delete()
        assert not CartItem.objects.filter(pk=item.pk).exists()

    def test_variant_delete_is_protected_when_in_cart(self, retail_user, variant_1):
        """Deleting a ProductVariant referenced in CartItem is PROTECTed."""
        from django.db.models import ProtectedError

        cart = Cart.objects.create(user=retail_user)
        CartItem.objects.create(cart=cart, variant=variant_1, quantity=1)
        with pytest.raises(ProtectedError):
            variant_1.delete()


# ─── CartService CRUD Tests ──────────────────────────────────────────────


@pytest.mark.django_db
class TestCartServiceCRUD:
    def test_get_or_create_cart_for_user(self, retail_user):
        """Returns existing open cart or creates a new one for user."""
        cart1 = CartService.get_or_create_cart(user=retail_user)
        assert cart1.status == CartStatus.OPEN
        assert cart1.user == retail_user

        cart2 = CartService.get_or_create_cart(user=retail_user)
        assert cart1.id == cart2.id

    def test_get_or_create_cart_for_guest(self):
        """Returns existing open cart or creates a new one for session."""
        cart1 = CartService.get_or_create_cart(session_key="guest_sess_1")
        assert cart1.status == CartStatus.OPEN
        assert cart1.session_key == "guest_sess_1"

        cart2 = CartService.get_or_create_cart(session_key="guest_sess_1")
        assert cart1.id == cart2.id

    def test_get_or_create_cart_raises_without_identifiers(self):
        """Raises ValueError when called without user or session_key."""
        with pytest.raises(ValueError, match="شناسه کاربر یا سشن مهمان الزامی است"):
            CartService.get_or_create_cart(user=None, session_key=None)

    def test_add_item_success(self, retail_user, variant_1):
        """Adding a variant to cart creates a CartItem."""
        cart = CartService.get_or_create_cart(user=retail_user)
        item = CartService.add_item(cart, variant_1, quantity=2)
        assert item.quantity == 2
        assert item.variant == variant_1
        assert cart.items.count() == 1

    def test_add_item_accumulates_quantity(self, retail_user, variant_1):
        """Adding the same variant again increments quantity."""
        cart = CartService.get_or_create_cart(user=retail_user)
        CartService.add_item(cart, variant_1, quantity=2)
        item = CartService.add_item(cart, variant_1, quantity=3)
        assert item.quantity == 5
        assert cart.items.count() == 1

    def test_add_item_invalid_quantity(self, retail_user, variant_1):
        """Quantity < 1 raises ValidationError."""
        cart = CartService.get_or_create_cart(user=retail_user)
        with pytest.raises(ValidationError, match="حداقل ۱"):
            CartService.add_item(cart, variant_1, quantity=0)

    def test_add_item_inactive_variant(self, retail_user, variant_1):
        """Cannot add inactive variant to cart."""
        variant_1.is_active = False
        variant_1.save(update_fields=["is_active"])
        cart = CartService.get_or_create_cart(user=retail_user)
        with pytest.raises(ValidationError, match="غیرفعال است"):
            CartService.add_item(cart, variant_1, quantity=1)

    def test_add_item_insufficient_stock(self, retail_user, variant_2):
        """Stock=5; requesting 6 raises ValidationError."""
        cart = CartService.get_or_create_cart(user=retail_user)
        with pytest.raises(ValidationError, match="موجودی کافی نیست"):
            CartService.add_item(cart, variant_2, quantity=6)

    def test_update_item_quantity_success(self, retail_user, variant_1):
        """Updating quantity changes CartItem.quantity."""
        cart = CartService.get_or_create_cart(user=retail_user)
        item = CartService.add_item(cart, variant_1, quantity=2)
        updated = CartService.update_item_quantity(cart, item.id, quantity=4)
        assert updated.quantity == 4

    def test_update_item_quantity_zero_removes_item(self, retail_user, variant_1):
        """Updating quantity to 0 removes the item."""
        cart = CartService.get_or_create_cart(user=retail_user)
        item = CartService.add_item(cart, variant_1, quantity=2)
        res = CartService.update_item_quantity(cart, item.id, quantity=0)
        assert res is None
        assert cart.items.count() == 0

    def test_update_item_quantity_insufficient_stock(self, retail_user, variant_2):
        """Updating to quantity > stock raises ValidationError."""
        cart = CartService.get_or_create_cart(user=retail_user)
        item = CartService.add_item(cart, variant_2, quantity=2)
        with pytest.raises(ValidationError, match="موجودی کافی نیست"):
            CartService.update_item_quantity(cart, item.id, quantity=10)

    def test_remove_item_success(self, retail_user, variant_1):
        """Removing item deletes it from cart."""
        cart = CartService.get_or_create_cart(user=retail_user)
        item = CartService.add_item(cart, variant_1, quantity=2)
        assert CartService.remove_item(cart, item.id) is True
        assert cart.items.count() == 0

    def test_clear_cart_success(self, retail_user, variant_1, variant_2):
        """clear_cart empties all items."""
        cart = CartService.get_or_create_cart(user=retail_user)
        CartService.add_item(cart, variant_1, quantity=1)
        CartService.add_item(cart, variant_2, quantity=1)
        assert cart.items.count() == 2
        count = CartService.clear_cart(cart)
        assert count == 2
        assert cart.items.count() == 0


# ─── IDOR Prevention Tests ──────────────────────────────────────────────


@pytest.mark.django_db
class TestCartIDORPrevention:
    def test_cannot_update_other_user_cart_item(self, retail_user, other_user, variant_1):
        """User A cannot modify CartItems belonging to User B's cart."""
        cart_a = CartService.get_or_create_cart(user=retail_user)
        cart_b = CartService.get_or_create_cart(user=other_user)

        item_b = CartService.add_item(cart_b, variant_1, quantity=2)

        # Attempt to modify item_b using cart_a
        with pytest.raises(ValidationError, match="یافت نشد"):
            CartService.update_item_quantity(cart_a, item_b.id, quantity=5)

        # Confirm item_b remains unchanged in cart_b
        item_b.refresh_from_db()
        assert item_b.quantity == 2

    def test_cannot_remove_other_user_cart_item(self, retail_user, other_user, variant_1):
        """User A cannot delete CartItems belonging to User B's cart."""
        cart_a = CartService.get_or_create_cart(user=retail_user)
        cart_b = CartService.get_or_create_cart(user=other_user)

        item_b = CartService.add_item(cart_b, variant_1, quantity=2)

        # Attempt to remove item_b using cart_a
        with pytest.raises(ValidationError, match="یافت نشد"):
            CartService.remove_item(cart_a, item_b.id)

        # Confirm item_b still exists in cart_b
        assert CartItem.objects.filter(pk=item_b.pk).exists()


# ─── Guest Cart Merge Tests ─────────────────────────────────────────────


@pytest.mark.django_db
class TestGuestCartMerge:
    def test_merge_disjoint_carts(self, retail_user, variant_1, variant_2):
        """Merging guest cart with distinct variants moves items to user cart."""
        guest_cart = CartService.get_or_create_cart(session_key="guest_sess_10")
        user_cart = CartService.get_or_create_cart(user=retail_user)

        CartService.add_item(guest_cart, variant_1, quantity=2)
        CartService.add_item(user_cart, variant_2, quantity=1)

        CartService.merge_carts(guest_cart, user_cart)

        user_cart.refresh_from_db()
        guest_cart.refresh_from_db()

        assert guest_cart.status == CartStatus.ABANDONED
        assert user_cart.items.count() == 2
        items_map = {item.variant_id: item.quantity for item in user_cart.items.all()}
        assert items_map[variant_1.id] == 2
        assert items_map[variant_2.id] == 1

    def test_merge_overlapping_variants_sums_quantities(self, retail_user, variant_1):
        """Merging carts with the same variant sums their quantities."""
        guest_cart = CartService.get_or_create_cart(session_key="guest_sess_20")
        user_cart = CartService.get_or_create_cart(user=retail_user)

        CartService.add_item(guest_cart, variant_1, quantity=3)
        CartService.add_item(user_cart, variant_1, quantity=2)

        CartService.merge_carts(guest_cart, user_cart)

        user_cart.refresh_from_db()
        assert user_cart.items.count() == 1
        assert user_cart.items.first().quantity == 5

    def test_login_signal_auto_merges_guest_cart(self, retail_user, variant_1):
        """Logging in triggers signal that merges guest cart into user cart."""
        factory = RequestFactory()
        request = factory.get("/")
        # Setup session
        from django.contrib.sessions.backends.db import SessionStore

        session = SessionStore()
        session.create()
        request.session = session

        # Guest adds item to cart via get_cart_for_request
        guest_cart = CartService.get_cart_for_request(request)
        CartService.add_item(guest_cart, variant_1, quantity=2)

        # Trigger login signal
        login(request, retail_user)

        user_cart = Cart.objects.get(user=retail_user, status=CartStatus.OPEN)
        assert user_cart.items.count() == 1
        assert user_cart.items.first().quantity == 2

        guest_cart.refresh_from_db()
        assert guest_cart.status == CartStatus.ABANDONED


# ─── Pricing Integration & Summary Tests ────────────────────────────────


@pytest.mark.django_db
class TestCartPricingIntegration:
    def test_summary_calculates_retail_pricing_correctly(self, retail_user, variant_1, variant_2):
        """
        CartSummary calculates subtotal, retail total, and discount.
        variant_1: 100K x 2 = 200K
        variant_2: 120K x 1 = 120K
        Subtotal: 320K, Discount: 0
        """
        cart = CartService.get_or_create_cart(user=retail_user)
        CartService.add_item(cart, variant_1, quantity=2)
        CartService.add_item(cart, variant_2, quantity=1)

        summary = CartService.get_cart_summary(cart)
        assert summary.total_items_count == 2
        assert summary.total_quantity == 3
        assert summary.subtotal == 320_000
        assert summary.total_retail == 320_000
        assert summary.total_discount == 0
        assert summary.has_stock_issues is False
        assert summary.is_empty is False

    def test_summary_reflects_sale_price_without_storing_price(self, retail_user, variant_1):
        """
        Active SalePrice immediately reflects in cart summary.
        CartItem stores NO price.
        """
        from datetime import timedelta

        from django.utils import timezone

        cart = CartService.get_or_create_cart(user=retail_user)
        CartService.add_item(cart, variant_1, quantity=2)

        # Before sale: 100K x 2 = 200K
        summary_before = CartService.get_cart_summary(cart)
        assert summary_before.subtotal == 200_000
        assert summary_before.total_discount == 0

        # Create active SalePrice at 85K
        now = timezone.now()
        SalePrice.objects.create(
            variant=variant_1,
            price=85_000,
            starts_at=now - timedelta(hours=1),
            ends_at=now + timedelta(hours=24),
            is_active=True,
        )

        # Summary now dynamically calculates using SalePrice
        summary_after = CartService.get_cart_summary(cart)
        assert summary_after.subtotal == 170_000  # 85K * 2
        assert summary_after.total_retail == 200_000  # 100K * 2
        assert summary_after.total_discount == 30_000
        assert summary_after.items[0].price_source == "sale"

    def test_summary_wholesale_tier_shifts_with_quantity(self, wholesale_user, variant_1):
        """
        Wholesale tier prices adjust dynamically based on item quantity in cart.
        Tier 1 (qty >= 1): 90K
        Tier 2 (qty >= 10): 75K
        """
        GroupPrice.objects.create(
            variant=variant_1,
            group=CustomerGroup.WHOLESALE_1,
            min_quantity=1,
            price=90_000,
        )
        GroupPrice.objects.create(
            variant=variant_1,
            group=CustomerGroup.WHOLESALE_1,
            min_quantity=10,
            price=75_000,
        )

        cart = CartService.get_or_create_cart(user=wholesale_user)

        # Quantity = 2 -> Tier 1 (90K)
        CartService.add_item(cart, variant_1, quantity=2)
        summary_1 = CartService.get_cart_summary(cart)
        assert summary_1.items[0].unit_price == 90_000
        assert summary_1.subtotal == 180_000
        assert summary_1.items[0].price_source == "group_tier"

        # Quantity updated to 12 -> Tier 2 (75K)
        item = cart.items.first()
        CartService.update_item_quantity(cart, item.id, quantity=12)
        summary_2 = CartService.get_cart_summary(cart)
        assert summary_2.items[0].unit_price == 75_000
        assert summary_2.subtotal == 900_000  # 75K * 12
        assert summary_2.items[0].price_source == "group_tier"

    def test_summary_flags_stock_issue_if_stock_depleted(self, retail_user, variant_1):
        """If warehouse stock drops below cart quantity, has_stock_issues is True."""
        cart = CartService.get_or_create_cart(user=retail_user)
        CartService.add_item(cart, variant_1, quantity=10)

        # Warehouse stock drops to 5
        variant_1.stock = 5
        variant_1.save(update_fields=["stock"])

        summary = CartService.get_cart_summary(cart)
        assert summary.has_stock_issues is True
        assert summary.items[0].in_stock is False
        assert summary.items[0].available_stock == 5


# ─── CartAdmin Tests ────────────────────────────────────────────────────


@pytest.mark.django_db
class TestCartAdmin:
    def test_cart_admin_queryset_annotations(self, retail_user, variant_1, variant_2):
        """CartAdmin get_queryset properly annotates items count and total quantity."""
        from django.contrib.admin.sites import AdminSite

        from apps.cart.admin import CartAdmin

        cart = CartService.get_or_create_cart(user=retail_user)
        CartService.add_item(cart, variant_1, quantity=2)
        CartService.add_item(cart, variant_2, quantity=3)

        admin = CartAdmin(Cart, AdminSite())
        factory = RequestFactory()
        request = factory.get("/")
        qs = admin.get_queryset(request)
        cart_obj = qs.get(id=cart.id)

        assert admin.items_count(cart_obj) == 2
        assert admin.total_quantity(cart_obj) == 5
        assert "09121111111" in admin.owner_display(cart_obj)


@pytest.mark.django_db
class TestPhase2CartFixes:
    def test_add_item_unpublished_product_rejected(self, retail_user, product, variant_1):
        product.is_published = False
        product.save(update_fields=["is_published"])
        cart = CartService.get_or_create_cart(user=retail_user)
        with pytest.raises(ValidationError, match="غیرفعال است"):
            CartService.add_item(cart, variant_1, quantity=1)

    def test_merge_carts_caps_to_stock_and_emits_clear_warning(
        self, retail_user, variant_2, client
    ):
        """variant_2 has stock=5. Guest has 3, user has 4 -> capped to 5 with warning."""
        guest_cart = CartService.get_or_create_cart(session_key="guest_cap_sess")
        user_cart = CartService.get_or_create_cart(user=retail_user)

        CartService.add_item(guest_cart, variant_2, quantity=3)
        CartService.add_item(user_cart, variant_2, quantity=4)

        merged = CartService.merge_carts(guest_cart, user_cart)
        item = merged.items.get(variant=variant_2)
        assert item.quantity == 5
        assert len(merged._merge_warnings) == 1
        assert "کاهش یافت" in merged._merge_warnings[0]
        assert "7" in merged._merge_warnings[0]
        assert "5" in merged._merge_warnings[0]

    def test_merge_carts_removes_out_of_stock_with_warning(self, retail_user, variant_2):
        guest_cart = CartService.get_or_create_cart(session_key="guest_oos_sess")
        user_cart = CartService.get_or_create_cart(user=retail_user)

        CartService.add_item(guest_cart, variant_2, quantity=2)
        variant_2.stock = 0
        variant_2.save(update_fields=["stock"])

        merged = CartService.merge_carts(guest_cart, user_cart)
        assert merged.items.count() == 0
        assert len(merged._merge_warnings) == 1
        assert "اتمام موجودی" in merged._merge_warnings[0]
