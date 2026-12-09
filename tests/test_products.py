"""
Tests for Clothing Catalog, Lookbook, Color × Size Variants, and Persian Search.

Covers:
- Category tree structure and cascading delete
- BrandCollab and Season models with constraints
- Product creation and auto-creation of default variant
- Color × Size ProductVariant unique constraint and CheckConstraints
- Look and LookHotspot validation and constraints
- Search text generation, normalization, and signal auto-rebuild
- Management commands `rebuild_search_text` and `seed_obverse_looks`
- Persian trigram search with pg_trgm
- Query efficiency (N+1 query count tests)
"""

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from apps.products.models import (
    BrandCollab,
    Category,
    Look,
    LookHotspot,
    Product,
    ProductVariant,
    Season,
)


@pytest.fixture
def apparel_category(db):
    """Root category."""
    return Category.objects.create(name="پوشاک فنی", slug="apparel")


@pytest.fixture
def outerwear_category(apparel_category):
    """Child category."""
    return Category.objects.create(
        name="بیرون‌پوش و کاپشن",
        slug="outerwear",
        parent=apparel_category,
    )


@pytest.fixture
def asker_collab(db):
    """Brand collaboration Asker × KODA."""
    return BrandCollab.objects.create(
        name="آسکر × کُدا",
        name_en="Asker × KODA",
        slug="asker-koda",
    )


@pytest.fixture
def vesper_collab(db):
    """Brand collaboration Vesper × RUNE."""
    return BrandCollab.objects.create(
        name="وسپر × رون",
        name_en="Vesper × RUNE",
        slug="vesper-rune",
    )


@pytest.fixture
def aw26_season(db):
    """Season AW26."""
    return Season.objects.create(
        name="پاییز و زمستان ۲۶",
        code="AW26",
        slug="aw26",
    )


@pytest.fixture
def ss27_season(db):
    """Season SS27."""
    return Season.objects.create(
        name="بهار و تابستان ۲۷",
        code="SS27",
        slug="ss27",
    )


@pytest.fixture
def sample_product(outerwear_category, asker_collab, aw26_season):
    """Sample clothing product with auto-created default variant."""
    return Product.objects.create(
        category=outerwear_category,
        brand_collab=asker_collab,
        season=aw26_season,
        code="AK 07",
        title="ترنچ‌کت فنی ضدآب",
        slug="ak-07-tech-trench",
        base_retail_price=12_400_000,
        description="ترنچ‌کت اورسایز ضدطوفان با پارچه ریپ‌استاپ مات",
    )


# ─── Category Tests ─────────────────────────────────────────────────────


@pytest.mark.django_db
class TestCategory:
    def test_category_creation(self, apparel_category):
        assert apparel_category.name == "پوشاک فنی"
        assert apparel_category.parent is None
        assert str(apparel_category) == "پوشاک فنی"

    def test_category_tree_hierarchy(self, apparel_category, outerwear_category):
        assert outerwear_category.parent == apparel_category
        assert list(apparel_category.children.all()) == [outerwear_category]

    def test_category_cascade_delete(self, apparel_category, outerwear_category):
        apparel_category.delete()
        assert not Category.objects.filter(pk=outerwear_category.pk).exists()


# ─── BrandCollab & Season Tests ─────────────────────────────────────────


@pytest.mark.django_db
class TestBrandCollabAndSeason:
    def test_brand_collab_creation(self, asker_collab):
        assert asker_collab.name == "آسکر × کُدا"
        assert asker_collab.resolved_wordmark == "ASKER × KODA"
        assert str(asker_collab) == "آسکر × کُدا (Asker × KODA)"

    def test_season_creation(self, aw26_season):
        assert aw26_season.code == "AW26"
        assert str(aw26_season) == "پاییز و زمستان ۲۶ (AW26)"

    def test_protect_collab_when_has_products(self, asker_collab, sample_product):
        with pytest.raises(ProtectedError):
            asker_collab.delete()


# ─── Product & Color × Size Variant Tests ──────────────────────────────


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
        assert default_variant.effective_price == 12_400_000

    def test_product_positive_base_price_constraint(self, outerwear_category):
        """base_retail_price must be >= 0."""
        with pytest.raises(IntegrityError):
            Product.objects.create(
                category=outerwear_category,
                title="محصول نامعتبر",
                slug="invalid-price-prod",
                base_retail_price=-5000,
            )

    def test_variant_non_negative_stock_constraint(self, sample_product):
        """ProductVariant.stock cannot be negative."""
        with pytest.raises(IntegrityError):
            ProductVariant.objects.create(
                product=sample_product,
                color_name="ذغالی",
                size="M",
                sku="SKU-NEG-STOCK",
                stock=-1,
            )

    def test_variant_color_size_auto_name_and_uniqueness(self, sample_product):
        """Variant auto-builds name from color_name + size and enforces uniqueness."""
        v = ProductVariant.objects.create(
            product=sample_product,
            color_name="ذغالی",
            color_code="#1d1d1d",
            size="M",
            sku="AK07-CARBON-M",
            stock=10,
        )
        assert v.name == "ذغالی / M"
        assert v.display_label == "ذغالی / M"

        with pytest.raises(IntegrityError):
            ProductVariant.objects.create(
                product=sample_product,
                color_name="ذغالی",
                size="M",
                sku="AK07-CARBON-M-DUP",
                stock=5,
            )

    def test_variant_price_override(self, sample_product):
        """Variant with price_override returns override as effective_price."""
        v = ProductVariant.objects.create(
            product=sample_product,
            color_name="طلایی مات",
            size="L",
            sku="SKU-GOLD-L",
            price_override=13_200_000,
            stock=10,
        )
        assert v.effective_price == 13_200_000

    def test_variant_without_override_uses_base_price(self, sample_product):
        """Variant without price_override falls back to product.base_retail_price."""
        v = ProductVariant.objects.create(
            product=sample_product,
            color_name="مشکی",
            size="S",
            sku="SKU-BLK-S",
            price_override=None,
            stock=5,
        )
        assert v.effective_price == 12_400_000

    def test_unique_sku_constraint(self, sample_product):
        """SKU must be globally unique."""
        ProductVariant.objects.create(
            product=sample_product,
            color_name="قرمز",
            size="S",
            sku="SKU-UNIQUE-TEST",
        )
        with pytest.raises(IntegrityError):
            ProductVariant.objects.create(
                product=sample_product,
                color_name="آبی",
                size="M",
                sku="SKU-UNIQUE-TEST",
            )

    def test_variant_normalizes_color_and_size_and_rejects_case_space_duplicate(
        self, sample_product
    ):
        """'m ' and 'M' normalize to 'M', color collapses spaces, and duplicates are rejected."""
        v1 = ProductVariant.objects.create(
            product=sample_product,
            color_name="  طوسی   سنگی ",
            size=" m ",
            sku="SKU-NORM-1",
            stock=5,
        )
        assert v1.color_name == "طوسی سنگی"
        assert v1.size == "M"
        assert v1.name == "طوسی سنگی / M"

        dup = ProductVariant(
            product=sample_product,
            color_name="طوسی  سنگی",
            size="m",
            sku="SKU-NORM-CLEAN-DUP",
            stock=2,
        )
        with pytest.raises(ValidationError):
            dup.full_clean()

        with transaction.atomic(), pytest.raises(IntegrityError):
            ProductVariant.objects.create(
                product=sample_product,
                color_name="طوسی سنگی",
                size="m ",
                sku="SKU-NORM-DUP",
                stock=3,
            )

    def test_variant_save_rebuilds_name_when_color_or_size_changes(self, sample_product):
        """Updating color_name or size automatically updates ProductVariant.name."""
        v = ProductVariant.objects.create(
            product=sample_product,
            color_name="مشکی",
            size="S",
            sku="SKU-REBUILD-NAME",
            stock=4,
        )
        assert v.name == "مشکی / S"

        v.color_name = "ذغالی"
        v.size = "xl"
        v.save()
        v.refresh_from_db()
        assert v.color_name == "ذغالی"
        assert v.size == "XL"
        assert v.name == "ذغالی / XL"

    def test_protect_category_with_products(self, outerwear_category, sample_product):
        """Cannot delete category that has products (on_delete=PROTECT)."""
        with pytest.raises(ProtectedError):
            outerwear_category.delete()


# ─── Look & LookHotspot Tests ───────────────────────────────────────────


@pytest.mark.django_db
class TestLookAndHotspot:
    def test_look_and_hotspot_creation(self, asker_collab, aw26_season, sample_product):
        look = Look.objects.create(
            collab=asker_collab,
            season=aw26_season,
            title="Asker × KODA",
            slug="asker-koda-aw26",
            image_url="https://example.com/look1.png",
            box_x0=0.298,
            box_y0=0.196,
            box_x1=0.727,
            box_y1=0.822,
            display_order=1,
        )
        hotspot = LookHotspot.objects.create(
            look=look,
            product=sample_product,
            x=0.44,
            y=0.38,
            preferred_side=LookHotspot.TagSide.LEFT,
            crop_zoom=2.6,
        )
        assert look.resolved_image_url == "https://example.com/look1.png"
        assert hotspot.look == look
        assert hotspot.product == sample_product

    def test_look_clean_requires_image_or_url(self, asker_collab, aw26_season):
        look = Look(
            collab=asker_collab,
            season=aw26_season,
            title="Empty Look",
            slug="empty-look",
        )
        with pytest.raises(ValidationError):
            look.clean()

    def test_hotspot_invalid_coordinates_rejected(self, asker_collab, aw26_season, sample_product):
        look = Look.objects.create(
            collab=asker_collab,
            season=aw26_season,
            title="Look 01",
            slug="look-01",
            image_url="https://example.com/look1.png",
        )
        with pytest.raises(IntegrityError):
            LookHotspot.objects.create(
                look=look,
                product=sample_product,
                x=1.5,
                y=0.4,
            )

    def test_seed_obverse_looks_command(self):
        call_command("seed_obverse_looks")
        assert Look.objects.count() == 5
        assert LookHotspot.objects.count() == 12
        assert Product.objects.count() == 12
        # Idempotent re-run
        call_command("seed_obverse_looks")
        assert Look.objects.count() == 5
        assert LookHotspot.objects.count() == 12


# ─── Search Text & Rebuild Tests ────────────────────────────────────────


@pytest.mark.django_db
class TestSearchTextAndRebuild:
    def test_search_text_built_on_product_create(self, sample_product):
        """search_text is automatically populated when product is saved."""
        sample_product.refresh_from_db()
        assert sample_product.search_text != ""
        assert "ترنچ" in sample_product.search_text
        assert "ak 07" in sample_product.search_text
        assert "aw26" in sample_product.search_text

    def test_search_text_updated_on_brand_collab_change(self, sample_product, asker_collab):
        """When BrandCollab name changes, related products' search_text updates."""
        asker_collab.name = "آسکر جدید"
        asker_collab.save()

        sample_product.refresh_from_db()
        assert "آسکر جدید" in sample_product.search_text

    def test_search_text_updated_on_variant_addition(self, sample_product):
        """When a new variant is added, its SKU, color, and size are added to search_text."""
        ProductVariant.objects.create(
            product=sample_product,
            color_name="خاکی تیره",
            size="XL",
            sku="AK07-OLIVE-XL",
        )
        sample_product.refresh_from_db()
        assert "ak07-olive-xl" in sample_product.search_text
        assert "خاکی تیره" in sample_product.search_text
        assert "xl" in sample_product.search_text

    def test_rebuild_search_text_management_command(self, sample_product):
        """rebuild_search_text command executes and refreshes all products."""
        Product.objects.filter(pk=sample_product.pk).update(search_text="")
        sample_product.refresh_from_db()
        assert sample_product.search_text == ""

        call_command("rebuild_search_text")

        sample_product.refresh_from_db()
        assert sample_product.search_text != ""
        assert "ترنچ" in sample_product.search_text


# ─── Persian Search with pg_trgm ────────────────────────────────────────


@pytest.mark.django_db
class TestPersianTrigramSearch:
    """Tests pg_trgm similarity search with Persian and Arabic input."""

    @pytest.fixture(autouse=True)
    def setup_catalog(self, outerwear_category, asker_collab, vesper_collab, aw26_season):
        Product.objects.create(
            category=outerwear_category,
            brand_collab=asker_collab,
            season=aw26_season,
            code="AK 07",
            title="ترنچ‌کت فنی مات",
            slug="p1-trench",
            base_retail_price=12_400_000,
        )
        Product.objects.create(
            category=outerwear_category,
            brand_collab=asker_collab,
            season=aw26_season,
            code="AK 08",
            title="پارکای ضدطوفان کلاهدار",
            slug="p2-parka",
            base_retail_price=9_800_000,
        )
        Product.objects.create(
            category=outerwear_category,
            brand_collab=vesper_collab,
            season=aw26_season,
            code="VR 03",
            title="شلوار کارگو مشکی",
            slug="p3-cargo",
            base_retail_price=3_400_000,
        )

    def test_search_exact_match(self):
        from apps.core.text import normalize_persian

        query = normalize_persian("شلوار کارگو")
        results = Product.objects.filter(search_text__icontains=query)
        assert results.count() == 1
        assert "شلوار کارگو" in results.first().title

    def test_search_with_arabic_characters(self):
        from apps.core.text import normalize_persian

        query = normalize_persian("شلوار كارگو مشكي")
        results = Product.objects.filter(search_text__icontains=query)
        assert results.count() == 1
        assert "شلوار کارگو" in results.first().title

    def test_search_by_english_brand_collab(self):
        from apps.core.text import normalize_persian

        query = normalize_persian("Asker")
        results = Product.objects.filter(search_text__icontains=query)
        assert results.count() == 2

    def test_trigram_similarity_ordering(self):
        from django.contrib.postgres.search import TrigramSimilarity

        from apps.core.text import normalize_persian

        query = normalize_persian("ترنچ کت فنی")
        results = (
            Product.objects.annotate(similarity=TrigramSimilarity("search_text", query))
            .filter(similarity__gt=0.1)
            .order_by("-similarity")
        )
        assert results.exists()
        assert "ترنچ" in results.first().title


# ─── Query Efficiency (N+1 Prevention) Tests ────────────────────────────


@pytest.mark.django_db
class TestQueryEfficiency:
    def test_product_list_query_count(
        self, outerwear_category, asker_collab, aw26_season, django_assert_num_queries
    ):
        for i in range(10):
            Product.objects.create(
                category=outerwear_category,
                brand_collab=asker_collab,
                season=aw26_season,
                code=f"OB {i:02d}",
                title=f"لباس تستی شماره {i}",
                slug=f"test-garment-{i}",
                base_retail_price=1_000_000 + i * 100_000,
            )

        # 1. Product + Category + BrandCollab + Season (select_related)
        # 2. ProductVariant (prefetch_related)
        with django_assert_num_queries(2):
            products = list(
                Product.objects.filter(is_active=True)
                .select_related("category", "brand_collab", "season")
                .prefetch_related("variants")
            )
            for p in products:
                _ = p.category.name
                _ = p.brand_collab.name
                _ = p.season.code
                for v in p.variants.all():
                    _ = v.effective_price
