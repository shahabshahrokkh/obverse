"""
Views for Products domain (Section 7-3, Section 10, Section 12).

- HomeView: Landing page with featured categories, brands, and latest products.
- ProductListView: Catalog with search, brand/model filter, category tree, ordering.
- ProductDetailView: Product page with variants, specs, compatibility, and user-specific pricing.
"""

from django.contrib.postgres.search import TrigramSimilarity
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, render
from django.views import View

from apps.core.text import normalize_persian
from apps.pricing.services import PricingService
from apps.products.models import Category, PhoneBrand, PhoneModel, Product


class HomeView(View):
    """Storefront homepage."""

    template_name = "home.html"

    def get(self, request):
        categories = Category.objects.filter(is_active=True, parent__isnull=True).order_by(
            "display_order", "name"
        )[:8]
        brands = PhoneBrand.objects.filter(is_active=True).order_by("display_order", "name")[:6]
        latest_products = (
            Product.objects.filter(is_active=True, is_published=True)
            .select_related("category")
            .prefetch_related("images", "variants")
            .order_by("-created_at")[:8]
        )

        # Attach calculated prices for current user
        user = request.user if request.user.is_authenticated else None
        products_with_pricing = []
        for p in latest_products:
            default_variant = p.variants.filter(is_active=True).first()
            user_price = None
            if default_variant:
                price_res = PricingService.get_unit_price(
                    variant=default_variant,
                    user=user,
                    quantity=1,
                )
                user_price = price_res.unit_price

            products_with_pricing.append(
                {
                    "product": p,
                    "default_variant": default_variant,
                    "user_price": user_price,
                    "retail_price": p.base_retail_price,
                    "has_discount": user_price is not None and user_price < p.base_retail_price,
                }
            )

        context = {
            "categories": categories,
            "brands": brands,
            "latest_products": products_with_pricing,
        }
        return render(request, self.template_name, context)


class ProductListView(View):
    """
    Product catalog list with search and multi-facet filtering.

    Supported GET parameters:
    - q: Search query (Persian normalized + trigram)
    - category: Category slug
    - brand: PhoneBrand slug
    - model: PhoneModel slug
    - ordering: 'price_asc', 'price_desc', 'newest' (default)
    - in_stock: '1' or 'true'
    - page: Page number
    """

    template_name = "products/product_list.html"
    paginate_by = 12

    def get(self, request):
        qs = (
            Product.objects.filter(is_active=True, is_published=True)
            .select_related("category")
            .prefetch_related("images", "variants")
        )

        query = request.GET.get("q", "").strip()
        category_slug = request.GET.get("category", "").strip()
        brand_slug = request.GET.get("brand", "").strip()
        model_slug = request.GET.get("model", "").strip()
        ordering = request.GET.get("ordering", "newest").strip()
        in_stock_only = request.GET.get("in_stock", "").strip() in ("1", "true")

        # ── Search ────────────────────────────────────────────────────────
        if query:
            normalized_q = normalize_persian(query)
            qs = qs.annotate(similarity=TrigramSimilarity("search_text", normalized_q)).filter(
                Q(similarity__gt=0.1)
                | Q(search_text__icontains=normalized_q)
                | Q(title__icontains=normalized_q)
            )

        # ── Category filter ───────────────────────────────────────────────
        selected_category = None
        if category_slug:
            selected_category = Category.objects.filter(slug=category_slug).first()
            if selected_category:
                # Include child categories as well
                cat_ids = [selected_category.id] + list(
                    selected_category.children.values_list("id", flat=True)
                )
                qs = qs.filter(category_id__in=cat_ids)

        # ── Phone Brand & Model filters ──────────────────────────────────
        selected_brand = None
        if brand_slug:
            selected_brand = PhoneBrand.objects.filter(slug=brand_slug).first()
            if selected_brand:
                qs = qs.filter(compatibilities__phone_model__brand=selected_brand)

        selected_model = None
        if model_slug:
            selected_model = PhoneModel.objects.filter(slug=model_slug).first()
            if selected_model:
                qs = qs.filter(compatibilities__phone_model=selected_model)

        # ── In-Stock filter ───────────────────────────────────────────────
        if in_stock_only:
            qs = qs.filter(variants__stock__gt=0, variants__is_active=True)

        qs = qs.distinct()

        # ── Ordering ──────────────────────────────────────────────────────
        if ordering == "price_asc":
            qs = qs.order_by("base_retail_price", "-created_at")
        elif ordering == "price_desc":
            qs = qs.order_by("-base_retail_price", "-created_at")
        elif query:
            # If search query, order by similarity descending first
            qs = qs.order_by("-similarity", "-created_at")
        else:
            qs = qs.order_by("-created_at")

        # ── Pagination ────────────────────────────────────────────────────
        paginator = Paginator(qs, self.paginate_by)
        page_number = request.GET.get("page", 1)
        page_obj = paginator.get_page(page_number)

        # ── Calculate user prices for paginated products ───────────────────
        user = request.user if request.user.is_authenticated else None
        products_data = []
        for p in page_obj:
            default_variant = p.variants.filter(is_active=True).first()
            user_price = None
            if default_variant:
                price_res = PricingService.get_unit_price(
                    variant=default_variant,
                    user=user,
                    quantity=1,
                )
                user_price = price_res.unit_price

            products_data.append(
                {
                    "product": p,
                    "default_variant": default_variant,
                    "user_price": user_price,
                    "retail_price": p.base_retail_price,
                    "has_discount": user_price is not None and user_price < p.base_retail_price,
                }
            )

        # Available filters for sidebar
        categories = Category.objects.filter(is_active=True, parent__isnull=True).prefetch_related(
            "children"
        )
        brands = PhoneBrand.objects.filter(is_active=True).order_by("display_order", "name")
        brand_models = []
        if selected_brand:
            brand_models = selected_brand.models.filter(is_active=True).order_by("name")

        context = {
            "products_data": products_data,
            "page_obj": page_obj,
            "paginator": paginator,
            "query": query,
            "category_slug": category_slug,
            "selected_category": selected_category,
            "brand_slug": brand_slug,
            "selected_brand": selected_brand,
            "model_slug": model_slug,
            "selected_model": selected_model,
            "ordering": ordering,
            "in_stock_only": in_stock_only,
            "categories": categories,
            "brands": brands,
            "brand_models": brand_models,
            "total_results": paginator.count,
        }
        return render(request, self.template_name, context)


class ProductDetailView(View):
    """Product detail page with variants, specs, and dynamic user pricing."""

    template_name = "products/product_detail.html"

    def get(self, request, slug):
        product = get_object_or_404(
            Product.objects.select_related("category").prefetch_related(
                "images",
                "variants",
                "compatibilities__phone_model__brand",
            ),
            slug=slug,
            is_active=True,
            is_published=True,
        )

        variants = list(product.variants.filter(is_active=True).order_by("-is_default", "name"))
        # If product has other variants, exclude any auto-generated 0-stock dummy placeholder
        active_real_variants = [
            v for v in variants if not (v.sku == f"P{product.pk}-DEFAULT" and v.stock == 0)
        ]
        if active_real_variants:
            variants = active_real_variants

        user = request.user if request.user.is_authenticated else None

        # Build variant pricing and stock info
        variant_info = []
        for v in variants:
            price_res = PricingService.get_unit_price(variant=v, user=user, quantity=1)
            variant_info.append(
                {
                    "variant": v,
                    "user_price": price_res.unit_price,
                    "price_source": price_res.source,
                    "retail_price": v.effective_price,
                    "has_discount": price_res.unit_price < v.effective_price,
                    "in_stock": v.stock > 0,
                    "stock": v.stock,
                }
            )

        # Smart default selection:
        # Prefer: in-stock default -> any in-stock -> any default -> first
        selected_variant_info = (
            next((vi for vi in variant_info if vi["variant"].is_default and vi["in_stock"]), None)
            or next((vi for vi in variant_info if vi["in_stock"]), None)
            or next((vi for vi in variant_info if vi["variant"].is_default), None)
            or (variant_info[0] if variant_info else None)
        )

        # Compatible models
        compatibilities = (
            product.compatibilities.select_related("phone_model__brand")
            .order_by("phone_model__brand__name", "phone_model__name")
            .all()
        )

        # Images
        images = list(product.images.all().order_by("-is_main", "display_order"))

        context = {
            "product": product,
            "variants": variants,
            "variant_info": variant_info,
            "selected_variant_info": selected_variant_info,
            "images": images,
            "compatibilities": compatibilities,
            "specs": product.specs if isinstance(product.specs, dict) else {},
        }
        return render(request, self.template_name, context)
