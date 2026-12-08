"""
Views for Products and Lookbook domain (OBVERSE).

- HomeView: Landing page (full Lookbook integration in Phase 3).
- ProductListView: Catalog with search, collab/season/size/color/category filters, ordering.
- ProductDetailView: Product page with Color × Size variants, size guide, and dynamic pricing.
"""

from django.contrib.postgres.search import TrigramSimilarity
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, render
from django.views import View

from apps.cart.services import CartService
from apps.cart.views import serialize_cart_summary
from apps.core.text import normalize_persian
from apps.pricing.services import PricingService
from apps.products.models import BrandCollab, Category, Product, ProductVariant, Season
from apps.products.services import build_lookbook_payload


class HomeView(View):
    """Storefront homepage: Full-viewport OBVERSE Lookbook Slider when looks exist."""

    template_name = "home.html"

    def get(self, request):
        user = request.user if request.user.is_authenticated else None
        lookbook_data = build_lookbook_payload(user=user)
        cart = CartService.get_cart_for_request(request)
        cart_data = serialize_cart_summary(cart, user=user)

        if lookbook_data:
            return render(
                request,
                "lookbook.html",
                {
                    "lookbook_data": lookbook_data,
                    "cart_data": cart_data,
                    "looks_count": len(lookbook_data),
                },
            )

        categories = Category.objects.filter(is_active=True, parent__isnull=True).order_by(
            "display_order", "name"
        )[:8]
        brands = BrandCollab.objects.filter(is_active=True).order_by("display_order", "name")[:6]
        seasons = Season.objects.filter(is_active=True).order_by("display_order", "code")
        latest_products = (
            Product.objects.filter(is_active=True, is_published=True)
            .select_related("category", "brand_collab", "season")
            .prefetch_related("images", "variants")
            .order_by("-created_at")[:8]
        )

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
            "seasons": seasons,
            "latest_products": products_with_pricing,
        }
        return render(request, self.template_name, context)


class ProductListView(View):
    """
    Product catalog list with search and clothing multi-facet filtering.

    Supported GET parameters:
    - q: Search query (Persian normalized + trigram)
    - category: Category slug
    - brand: BrandCollab slug
    - season: Season slug or code
    - size: Variant size (e.g. M, L)
    - color: Variant color_name
    - ordering: 'price_asc', 'price_desc', 'newest' (default)
    - in_stock: '1' or 'true'
    - page: Page number
    """

    template_name = "products/product_list.html"
    paginate_by = 12

    def get(self, request):
        qs = (
            Product.objects.filter(is_active=True, is_published=True)
            .select_related("category", "brand_collab", "season")
            .prefetch_related("images", "variants")
        )

        query = request.GET.get("q", "").strip()
        category_slug = request.GET.get("category", "").strip()
        brand_slug = request.GET.get("brand", "").strip()
        season_param = request.GET.get("season", "").strip()
        size_filter = request.GET.get("size", "").strip()
        color_filter = request.GET.get("color", "").strip()
        ordering = request.GET.get("ordering", "newest").strip()
        in_stock_only = request.GET.get("in_stock", "").strip() in ("1", "true")

        # ── Search ────────────────────────────────────────────────────────
        if query:
            normalized_q = normalize_persian(query)
            qs = qs.annotate(similarity=TrigramSimilarity("search_text", normalized_q)).filter(
                Q(similarity__gt=0.1)
                | Q(search_text__icontains=normalized_q)
                | Q(title__icontains=normalized_q)
                | Q(code__icontains=query)
            )

        # ── Category filter ───────────────────────────────────────────────
        selected_category = None
        if category_slug:
            selected_category = Category.objects.filter(slug=category_slug).first()
            if selected_category:
                cat_ids = [selected_category.id] + list(
                    selected_category.children.values_list("id", flat=True)
                )
                qs = qs.filter(category_id__in=cat_ids)

        # ── BrandCollab & Season filters ──────────────────────────────────
        selected_brand = None
        if brand_slug:
            selected_brand = BrandCollab.objects.filter(slug=brand_slug).first()
            if selected_brand:
                qs = qs.filter(brand_collab=selected_brand)

        selected_season = None
        if season_param:
            selected_season = Season.objects.filter(
                Q(slug=season_param) | Q(code__iexact=season_param)
            ).first()
            if selected_season:
                qs = qs.filter(season=selected_season)

        # ── Clothing Size & Color filters ─────────────────────────────────
        if size_filter:
            qs = qs.filter(variants__size__iexact=size_filter, variants__is_active=True)

        if color_filter:
            qs = qs.filter(variants__color_name__iexact=color_filter, variants__is_active=True)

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
            qs = qs.order_by("-similarity", "-created_at")
        else:
            qs = qs.order_by("-created_at")

        # ── Pagination ────────────────────────────────────────────────────
        paginator = Paginator(qs, self.paginate_by)
        page_number = request.GET.get("page", 1)
        page_obj = paginator.get_page(page_number)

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

        categories = Category.objects.filter(is_active=True, parent__isnull=True).prefetch_related(
            "children"
        )
        brands = BrandCollab.objects.filter(is_active=True).order_by("display_order", "name")
        seasons = Season.objects.filter(is_active=True).order_by("display_order", "code")
        available_sizes = list(
            ProductVariant.objects.filter(is_active=True, product__is_active=True)
            .exclude(size="")
            .values_list("size", flat=True)
            .distinct()
            .order_by("size")
        )
        available_colors = list(
            ProductVariant.objects.filter(is_active=True, product__is_active=True)
            .exclude(color_name="")
            .values_list("color_name", flat=True)
            .distinct()
            .order_by("color_name")
        )

        context = {
            "products_data": products_data,
            "page_obj": page_obj,
            "paginator": paginator,
            "query": query,
            "category_slug": category_slug,
            "selected_category": selected_category,
            "brand_slug": brand_slug,
            "selected_brand": selected_brand,
            "season_param": season_param,
            "selected_season": selected_season,
            "size_filter": size_filter,
            "color_filter": color_filter,
            "ordering": ordering,
            "in_stock_only": in_stock_only,
            "categories": categories,
            "brands": brands,
            "seasons": seasons,
            "available_sizes": available_sizes,
            "available_colors": available_colors,
            "total_results": paginator.count,
        }
        return render(request, self.template_name, context)


class ProductDetailView(View):
    """Product detail page with Color × Size variants, size guide, and dynamic user pricing."""

    template_name = "products/product_detail.html"

    def get(self, request, slug):
        product = get_object_or_404(
            Product.objects.select_related("category", "brand_collab", "season").prefetch_related(
                "images",
                "variants",
            ),
            slug=slug,
            is_active=True,
            is_published=True,
        )

        variants = list(
            product.variants.filter(is_active=True).order_by("-is_default", "color_name", "size")
        )
        active_real_variants = [
            v for v in variants if not (v.sku == f"P{product.pk}-DEFAULT" and v.stock == 0)
        ]
        if active_real_variants:
            variants = active_real_variants

        user = request.user if request.user.is_authenticated else None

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

        selected_variant_info = (
            next((vi for vi in variant_info if vi["variant"].is_default and vi["in_stock"]), None)
            or next((vi for vi in variant_info if vi["in_stock"]), None)
            or next((vi for vi in variant_info if vi["variant"].is_default), None)
            or (variant_info[0] if variant_info else None)
        )

        images = list(product.images.all().order_by("-is_main", "display_order"))

        context = {
            "product": product,
            "variants": variants,
            "variant_info": variant_info,
            "selected_variant_info": selected_variant_info,
            "images": images,
            "specs": product.specs if isinstance(product.specs, dict) else {},
        }
        return render(request, self.template_name, context)
