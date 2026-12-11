"""
Product domain services for OBVERSE clothing store.

- Default variant auto-creation for simple products
- Search text rebuilding across clothing metadata
"""

import logging

logger = logging.getLogger(__name__)


def ensure_default_variant(product):
    """
    Ensure a product has at least one default variant.
    Creates one with ``is_default=True`` and ``name='پیش‌فرض'`` if none exists.

    Returns the default variant (existing or newly created).
    """
    from apps.products.models import ProductVariant

    default = product.variants.filter(is_default=True).first()
    if default:
        return default

    sku = f"P{product.pk}-DEFAULT"
    variant = ProductVariant.objects.create(
        product=product,
        name="پیش‌فرض",
        sku=sku,
        is_default=True,
        is_active=True,
        stock=0,
    )
    logger.info(
        "Auto-created default variant SKU=%s for product pk=%s",
        sku,
        product.pk,
    )
    return variant


def rebuild_search_text_for_product(product):
    """Rebuild and persist search_text for a single product."""
    from apps.products.models import Product

    new_text = product.build_search_text()
    if new_text != product.search_text:
        Product.objects.filter(pk=product.pk).update(search_text=new_text)
        product.search_text = new_text
    return new_text


def rebuild_search_text_for_all(batch_size=500):
    """
    Rebuild search_text for ALL products.

    Used by the ``rebuild_search_text`` management command.
    Returns count of updated products.
    """
    from apps.products.models import Product

    updated = 0
    products = (
        Product.objects.select_related("category", "brand_collab", "season")
        .prefetch_related("variants")
        .all()
    )

    for product in products.iterator(chunk_size=batch_size):
        new_text = product.build_search_text()
        if new_text != product.search_text:
            Product.objects.filter(pk=product.pk).update(search_text=new_text)
            updated += 1

    return updated


def rebuild_search_text_for_brand_collab(brand_collab):
    """Rebuild search_text for all products belonging to a BrandCollab."""
    from apps.products.models import Product

    products = (
        Product.objects.filter(brand_collab=brand_collab)
        .select_related("category", "brand_collab", "season")
        .prefetch_related("variants")
    )
    for product in products:
        rebuild_search_text_for_product(product)


def rebuild_search_text_for_season(season):
    """Rebuild search_text for all products belonging to a Season."""
    from apps.products.models import Product

    products = (
        Product.objects.filter(season=season)
        .select_related("category", "brand_collab", "season")
        .prefetch_related("variants")
    )
    for product in products:
        rebuild_search_text_for_product(product)


SIZE_ORDER = {"XS": 0, "S": 1, "M": 2, "L": 3, "XL": 4, "XXL": 5}


def size_sort_key(size_str: str) -> tuple[int, int, str]:
    """Sort standard garment sizes first, then numeric sizes numerically, then any custom label."""
    clean = (size_str or "").strip()
    upper = clean.upper()
    if upper in SIZE_ORDER:
        return (0, SIZE_ORDER[upper], clean)
    if clean.isdigit():
        return (1, int(clean), clean)
    return (2, 999, clean)


def build_product_image_maps(
    images,
) -> tuple[dict[int, str], dict[str, str], str, bool]:
    """
    Build variant/color image lookup maps from ordered ``ProductImage`` records.

    Returns ``(variant_image_map, color_image_map, fallback_url, has_general_image)``.
    """
    variant_image_map: dict[int, str] = {}
    color_image_map: dict[str, str] = {}
    general_url = ""
    first_url = ""

    for img in images:
        if not img.image:
            continue
        url = img.image.url
        if not first_url:
            first_url = url
        if img.variant_id and img.variant_id not in variant_image_map:
            variant_image_map[img.variant_id] = url
        clean_color = (img.color_name or "").strip()
        if clean_color and clean_color not in color_image_map:
            color_image_map[clean_color] = url
        if not img.variant_id and not clean_color and not general_url:
            general_url = url

    return variant_image_map, color_image_map, (general_url or first_url), bool(general_url)


def build_lookbook_payload(user=None) -> list[dict]:
    """
    Build structured Lookbook JSON payload for the OBVERSE interactive slider.

    Includes all active Looks ordered by display_order, their hotspots,
    Color × Size variant matrices, live stock counts, and PricingService prices.
    """
    from apps.pricing.services import PricingService
    from apps.products.models import Look

    looks = (
        Look.objects.filter(is_active=True)
        .select_related("collab", "season")
        .prefetch_related(
            "hotspots__product__category",
            "hotspots__product__brand_collab",
            "hotspots__product__season",
            "hotspots__product__variants",
            "hotspots__product__images",
        )
        .order_by("display_order", "id")
    )

    effective_user = user if (user and user.is_authenticated) else None
    payload: list[dict] = []

    for idx, look in enumerate(looks, start=1):
        collab_en = look.collab.name_en
        collab_fa = look.collab.name
        wordmark = look.collab.resolved_wordmark
        season_code = look.season.code if look.season else ""

        items_data: list[dict] = []
        look_total = 0

        for hs in look.hotspots.all():
            product = hs.product
            if not (product.is_active and product.is_published):
                continue

            variants = [v for v in product.variants.all() if v.is_active]
            real_variants = [
                v for v in variants if not (v.sku == f"P{product.pk}-DEFAULT" and v.stock == 0)
            ]
            if real_variants:
                variants = real_variants

            colors_dict: dict[str, dict] = {}
            all_sizes_set: set[str] = set()
            min_price: int | None = None
            variant_image_map, color_image_map, _, _ = build_product_image_maps(
                list(product.images.all())
            )

            for v in variants:
                price_res = PricingService.get_unit_price(
                    variant=v,
                    user=effective_user,
                    quantity=1,
                )
                unit_price = price_res.unit_price
                if min_price is None or unit_price < min_price:
                    min_price = unit_price

                color_key = v.color_name or "پیش‌فرض"
                clean_color = (v.color_name or "").strip()
                color_code = v.color_code or "#1d1d1d"
                size_label = v.size or "M"
                all_sizes_set.add(size_label)

                explicit_color_img = color_image_map.get(clean_color, "")
                explicit_variant_img = variant_image_map.get(v.id) or explicit_color_img

                if color_key not in colors_dict:
                    colors_dict[color_key] = {
                        "name": color_key,
                        "code": color_code,
                        "image_url": explicit_color_img,
                        "variants": [],
                    }
                elif not colors_dict[color_key]["image_url"] and explicit_variant_img:
                    colors_dict[color_key]["image_url"] = explicit_variant_img

                colors_dict[color_key]["variants"].append(
                    {
                        "id": v.id,
                        "sku": v.sku,
                        "size": size_label,
                        "stock": v.stock,
                        "price": unit_price,
                        "retail_price": v.effective_price,
                        "image_url": explicit_variant_img,
                    }
                )

            item_price = min_price if min_price is not None else product.base_retail_price
            look_total += item_price

            ordered_sizes = sorted(
                all_sizes_set or {"S", "M", "L", "XL"},
                key=size_sort_key,
            )

            specs = product.specs if isinstance(product.specs, dict) else {}
            usd_ref = specs.get("usd_reference")

            items_data.append(
                {
                    "hotspot_id": hs.id,
                    "product_id": product.id,
                    "slug": product.slug,
                    "detail_url": f"/products/{product.slug}/",
                    "code": product.code or f"OB {product.id:02d}",
                    "name": product.title,
                    "category": product.category.name if product.category else "",
                    "collab": collab_en,
                    "collab_fa": collab_fa,
                    "season": season_code,
                    "price": item_price,
                    "retail_price": product.base_retail_price,
                    "usd_price": float(usd_ref) if usd_ref else round(item_price / 10_000, 2),
                    "x": hs.x,
                    "y": hs.y,
                    "side": hs.preferred_side,
                    "z": hs.crop_zoom,
                    "description": product.description,
                    "composition": product.composition,
                    "fit_care": product.fit_care,
                    "size_guide": product.size_guide,
                    "sizes": ordered_sizes,
                    "colors": list(colors_dict.values()),
                }
            )

        payload.append(
            {
                "id": look.id,
                "num": f"{idx:02d}",
                "slug": look.slug,
                "collab": collab_en,
                "collab_fa": collab_fa,
                "wordmark": wordmark,
                "season": season_code,
                "image_url": look.resolved_image_url,
                "box": [look.box_x0, look.box_y0, look.box_x1, look.box_y1],
                "total": look_total,
                "items": items_data,
            }
        )

    return payload
