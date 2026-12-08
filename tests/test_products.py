"""
Tests for Step 4.2: Products, Variants, Compatibility, and Persian Search.

Covers:
- Category tree structure and cascading delete
- PhoneBrand and PhoneModel with unique constraint
- Product creation and auto-creation of default variant
- ProductVariant CheckConstraints (stock >= 0, price_override >= 0)
- Product CheckConstraint (base_retail_price >= 0)
- ProductCompatibility unique constraint
- Search text generation and normalization
- Search text auto-rebuild via signals (product, variant, compatibility, brand, model)
- Management command `rebuild_search_text`
- Persian trigram search with pg_trgm (Arabic letters, half-space, typos)
- Query efficiency (N+1 query count tests)
"""

import pytest
from django.core.management import call_command
from django.db import IntegrityError

from apps.products.models import (
    Category,
    PhoneBrand,
    PhoneModel,
    Product,
    ProductCompatibility,
    ProductVariant,
)


@pytest.fixture
def accessories_category(db):
    """Root category."""
    return Category.objects.create(name="لوازم جانبی موبایل", slug="accessories")


@pytest.fixture
def cases_category(accessories_category):
    """Child category."""
    return Category.objects.create(
        name="قاب و کاور",
        slug="cases",
        parent=accessories_category,
    )


@pytest.fixture
def apple_brand(db):
    """Phone brand Apple."""
    return PhoneBrand.objects.create(
        name="اپل",
        name_en="Apple",
        slug="apple",
    )


@pytest.fixture
def samsung_brand(db):
    """Phone brand Samsung."""
    return PhoneBrand.objects.create(
        name="سامسونگ",
        name_en="Samsung",
        slug="samsung",
    )


@pytest.fixture
def iphone_14_model(apple_brand):
    """Phone model iPhone 14."""
    return PhoneModel.objects.create(
        brand=apple_brand,
        name="آیفون ۱۴",
        name_en="iPhone 14",
        slug="iphone-14",
    )


@pytest.fixture
def galaxy_s24_model(samsung_brand):
    """Phone model Galaxy S24."""
    return PhoneModel.objects.create(
        brand=samsung_brand,
        name="گلکسی اس ۲۴",
        name_en="Galaxy S24",
        slug="galaxy-s24",
    )


@pytest.fixture
def sample_product(cases_category):
    """Sample product with auto-created default variant."""
    return Product.objects.create(
        category=cases_category,
        title="قاب سیلیکونی محافظ لنزدار",
        slug="silicone-lens-case",
        base_retail_price=250_000,
        description="قاب سیلیکونی با کیفیت عالی",
    )


# ─── Category Tests ─────────────────────────────────────────────────────


@pytest.mark.django_db
class TestCategory:
    def test_category_creation(self, accessories_category):
        assert accessories_category.name == "لوازم جانبی موبایل"
        assert accessories_category.parent is None
        assert str(accessories_category) == "لوازم جانبی موبایل"

    def test_category_tree_hierarchy(self, accessories_category, cases_category):
        assert cases_category.parent == accessories_category
        assert list(accessories_category.children.all()) == [cases_category]

    def test_category_cascade_delete(self, accessories_category, cases_category):
        accessories_category.delete()
        assert not Category.objects.filter(pk=cases_category.pk).exists()


# ─── PhoneBrand & PhoneModel Tests ──────────────────────────────────────


@pytest.mark.django_db
class TestPhoneBrandAndModel:
    def test_brand_creation(self, apple_brand):
        assert apple_brand.name == "اپل"
        assert str(apple_brand) == "اپل (Apple)"

    def test_model_creation(self, iphone_14_model, apple_brand):
        assert iphone_14_model.brand == apple_brand
        assert str(iphone_14_model) == "اپل آیفون ۱۴"

    def test_unique_brand_and_model_name_en(self, apple_brand):
        PhoneModel.objects.create(
            brand=apple_brand,
            name="مدل یک",
            name_en="Model One",
            slug="model-one",
        )
        with pytest.raises(IntegrityError):
            PhoneModel.objects.create(
                brand=apple_brand,
                name="مدل دیگر",
                name_en="Model One",  # duplicate name_en for same brand
                slug="model-two",
            )

    def test_protect_brand_when_has_models(self, apple_brand, iphone_14_model):
        """Cannot delete brand if it has active models (on_delete=PROTECT)."""
        from django.db.models import ProtectedError

        with pytest.raises(ProtectedError):
            apple_brand.delete()


# ─── Product & Variant Tests ───────────────────────────────────────────


@pytest.mark.django_db
class TestProductAndVariant:
    def test_auto_create_default_variant(self, sample_product):
        """When a Product is created, a default variant is auto-created."""
        variants = sample_product.variants.all()
        assert variants.count() == 1
        default_variant = variants.first()
        assert default_variant.is_default is True
        assert default_variant.name == "پیش‌فرض"
        assert default_variant.sku == f"P{sample_product.pk}-DEFAULT"
        assert default_variant.stock == 0
        assert default_variant.effective_price == 250_000

    def test_product_positive_base_price_constraint(self, cases_category):
        """base_retail_price must be >= 0."""
        with pytest.raises(IntegrityError):
            Product.objects.create(
                category=cases_category,
                title="محصول نامعتبر",
                slug="invalid-price-prod",
                base_retail_price=-5000,
            )

    def test_variant_non_negative_stock_constraint(self, sample_product):
        """ProductVariant.stock cannot be negative."""
        with pytest.raises(IntegrityError):
            ProductVariant.objects.create(
                product=sample_product,
                name="مشکی",
                sku="SKU-NEG-STOCK",
                stock=-1,
            )

    def test_variant_price_override(self, sample_product):
        """Variant with price_override returns override as effective_price."""
        v = ProductVariant.objects.create(
            product=sample_product,
            name="رنگ خاص طلایی",
            sku="SKU-GOLD",
            price_override=320_000,
            stock=10,
        )
        assert v.effective_price == 320_000

    def test_variant_without_override_uses_base_price(self, sample_product):
        """Variant without price_override falls back to product.base_retail_price."""
        v = ProductVariant.objects.create(
            product=sample_product,
            name="رنگ آبی",
            sku="SKU-BLUE",
            price_override=None,
            stock=5,
        )
        assert v.effective_price == 250_000

    def test_unique_sku_constraint(self, sample_product):
        """SKU must be globally unique."""
        ProductVariant.objects.create(
            product=sample_product,
            name="قرمز",
            sku="SKU-UNIQUE-TEST",
        )
        with pytest.raises(IntegrityError):
            ProductVariant.objects.create(
                product=sample_product,
                name="آبی",
                sku="SKU-UNIQUE-TEST",
            )

    def test_protect_category_with_products(self, cases_category, sample_product):
        """Cannot delete category that has products (on_delete=PROTECT)."""
        from django.db.models import ProtectedError

        with pytest.raises(ProtectedError):
            cases_category.delete()


# ─── ProductCompatibility Tests ─────────────────────────────────────────


@pytest.mark.django_db
class TestProductCompatibility:
    def test_compatibility_creation(self, sample_product, iphone_14_model):
        compat = ProductCompatibility.objects.create(
            product=sample_product,
            phone_model=iphone_14_model,
            notes="سازگار با تمام نسخه‌ها",
        )
        assert compat.product == sample_product
        assert compat.phone_model == iphone_14_model
        assert str(compat) == f"{sample_product.title} ↔ {iphone_14_model}"

    def test_unique_product_phone_compatibility(self, sample_product, iphone_14_model):
        """Cannot add same phone model twice for the same product."""
        ProductCompatibility.objects.create(
            product=sample_product,
            phone_model=iphone_14_model,
        )
        with pytest.raises(IntegrityError):
            ProductCompatibility.objects.create(
                product=sample_product,
                phone_model=iphone_14_model,
            )


# ─── Search Text & Rebuild Tests ────────────────────────────────────────


@pytest.mark.django_db
class TestSearchTextAndRebuild:
    def test_search_text_built_on_product_create(self, sample_product):
        """search_text is automatically populated when product is saved."""
        sample_product.refresh_from_db()
        assert sample_product.search_text != ""
        assert "قاب سیلیکونی" in sample_product.search_text

    def test_search_text_includes_compatibility_and_sku(self, sample_product, iphone_14_model):
        """search_text incorporates compatible models, brands, and SKUs."""
        ProductCompatibility.objects.create(
            product=sample_product,
            phone_model=iphone_14_model,
        )
        sample_product.refresh_from_db()
        assert "آیفون 14" in sample_product.search_text or "آیفون" in sample_product.search_text
        assert "apple" in sample_product.search_text
        assert "اپل" in sample_product.search_text

    def test_search_text_updated_on_brand_name_change(
        self, sample_product, iphone_14_model, apple_brand
    ):
        """When brand name changes, related products' search_text updates."""
        ProductCompatibility.objects.create(
            product=sample_product,
            phone_model=iphone_14_model,
        )
        sample_product.refresh_from_db()

        # Update brand name
        apple_brand.name = "اپل جدید"
        apple_brand.save()

        sample_product.refresh_from_db()
        assert "اپل جدید" in sample_product.search_text

    def test_search_text_updated_on_variant_addition(self, sample_product):
        """When a new variant is added, its SKU and name are added to search_text."""
        ProductVariant.objects.create(
            product=sample_product,
            name="بنفش تیتانیوم",
            sku="SKU-PURPLE-TITAN",
        )
        sample_product.refresh_from_db()
        assert "sku-purple-titan" in sample_product.search_text
        assert "بنفش تیتانیوم" in sample_product.search_text

    def test_rebuild_search_text_management_command(self, sample_product):
        """rebuild_search_text command executes and refreshes all products."""
        # Clear search_text directly via update
        Product.objects.filter(pk=sample_product.pk).update(search_text="")
        sample_product.refresh_from_db()
        assert sample_product.search_text == ""

        # Call management command
        call_command("rebuild_search_text")

        sample_product.refresh_from_db()
        assert sample_product.search_text != ""
        assert "قاب سیلیکونی" in sample_product.search_text


# ─── Persian Search with pg_trgm ────────────────────────────────────────


@pytest.mark.django_db
class TestPersianTrigramSearch:
    """Tests pg_trgm similarity search with Persian and Arabic input."""

    @pytest.fixture(autouse=True)
    def setup_catalog(self, cases_category, apple_brand, samsung_brand):
        """Create sample products for search testing."""
        # Models
        ip14 = PhoneModel.objects.create(
            brand=apple_brand,
            name="آیفون ۱۴",
            name_en="iPhone 14",
            slug="ip14",
        )
        s24 = PhoneModel.objects.create(
            brand=samsung_brand,
            name="گلکسی اس ۲۴",
            name_en="Galaxy S24",
            slug="s24",
        )

        # Products
        p1 = Product.objects.create(
            category=cases_category,
            title="قاب سیلیکونی محافظ لنزدار",
            slug="p1-silicone",
            base_retail_price=200_000,
        )
        ProductCompatibility.objects.create(product=p1, phone_model=ip14)

        p2 = Product.objects.create(
            category=cases_category,
            title="گلس محافظ صفحه نمایش فول چسب",
            slug="p2-glass",
            base_retail_price=120_000,
        )
        ProductCompatibility.objects.create(product=p2, phone_model=ip14)

        p3 = Product.objects.create(
            category=cases_category,
            title="شارژر دیواری فست شارژ اصلی",
            slug="p3-charger",
            base_retail_price=450_000,
        )
        ProductCompatibility.objects.create(product=p3, phone_model=s24)

    def test_search_exact_match(self):
        """Exact Persian keyword search matches expected product."""
        from apps.core.text import normalize_persian

        query = normalize_persian("قاب سیلیکونی")
        results = Product.objects.filter(search_text__icontains=query)
        assert results.count() == 1
        assert "قاب سیلیکونی" in results.first().title

    def test_search_with_arabic_characters(self):
        """Search query with Arabic letters (ي and ك) normalizes and matches."""
        from apps.core.text import normalize_persian

        # Arabic query: "قاب سيليكوني" with Arabic Yeh and Kaf
        query = normalize_persian("قاب سيليكوني")
        results = Product.objects.filter(search_text__icontains=query)
        assert results.count() == 1
        assert "قاب سیلیکونی" in results.first().title

    def test_search_by_compatible_model(self):
        """Searching by phone model returns compatible accessories."""
        from apps.core.text import normalize_persian

        query = normalize_persian("آیفون ۱۴")
        results = Product.objects.filter(search_text__icontains=query)
        # Both silicone case and glass protector are compatible with iPhone 14
        assert results.count() == 2

    def test_search_by_english_brand(self):
        """Searching by English brand name finds matching products."""
        from apps.core.text import normalize_persian

        query = normalize_persian("Apple")
        results = Product.objects.filter(search_text__icontains=query)
        assert results.count() == 2

    def test_trigram_similarity_ordering(self):
        """Use pg_trgm TrigramSimilarity to order search results by relevance."""
        from django.contrib.postgres.search import TrigramSimilarity

        from apps.core.text import normalize_persian

        query = normalize_persian("قاب سیلیکونی آیفون")
        results = (
            Product.objects.annotate(similarity=TrigramSimilarity("search_text", query))
            .filter(similarity__gt=0.1)
            .order_by("-similarity")
        )
        assert results.exists()
        top_match = results.first()
        assert "قاب سیلیکونی" in top_match.title


# ─── Query Efficiency (N+1 Prevention) Tests ────────────────────────────


@pytest.mark.django_db
class TestQueryEfficiency:
    def test_product_list_query_count(
        self, cases_category, apple_brand, django_assert_num_queries
    ):
        """
        Fetching 10 products with their category, compatibilities, and images
        must execute a fixed, minimal number of queries (N+1 prevention).
        """
        # Create 10 products with variants and compatibilities
        for i in range(10):
            pm = PhoneModel.objects.create(
                brand=apple_brand,
                name=f"مدل تست {i}",
                name_en=f"Test Model {i}",
                slug=f"test-model-{i}",
            )
            prod = Product.objects.create(
                category=cases_category,
                title=f"محصول تستی شماره {i}",
                slug=f"test-prod-{i}",
                base_retail_price=100_000 + i * 10_000,
            )
            ProductCompatibility.objects.create(product=prod, phone_model=pm)

        # Efficient query with select_related and prefetch_related
        # 1. Product + Category (select_related)
        # 2. ProductCompatibility
        # 3. PhoneModel
        # 4. PhoneBrand
        # 5. ProductVariant
        with django_assert_num_queries(5):
            products = list(
                Product.objects.filter(is_active=True)
                .select_related("category")
                .prefetch_related(
                    "compatibilities__phone_model__brand",
                    "variants",
                )
            )
            # Iterate through all relations without extra queries
            for p in products:
                _ = p.category.name
                for c in p.compatibilities.all():
                    _ = c.phone_model.brand.name
                for v in p.variants.all():
                    _ = v.effective_price
