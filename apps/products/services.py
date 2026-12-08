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
