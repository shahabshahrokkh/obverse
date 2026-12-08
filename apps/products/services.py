"""
Product domain services.

- Default variant auto-creation for simple products
- Search text rebuilding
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

    # Auto-generate SKU from product PK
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
        Product.objects.select_related("category")
        .prefetch_related(
            "compatibilities__phone_model__brand",
            "variants",
        )
        .all()
    )

    for product in products.iterator(chunk_size=batch_size):
        new_text = product.build_search_text()
        if new_text != product.search_text:
            Product.objects.filter(pk=product.pk).update(search_text=new_text)
            updated += 1

    return updated


def rebuild_search_text_for_phone_brand(brand):
    """
    Rebuild search_text for all products compatible with any model of the given brand.
    Called when a brand name changes.
    """
    from apps.products.models import Product

    product_ids = (
        brand.models.values_list("compatible_products__product_id", flat=True)
        .exclude(compatible_products__product_id=None)
        .distinct()
    )
    products = (
        Product.objects.filter(pk__in=product_ids)
        .select_related("category")
        .prefetch_related("compatibilities__phone_model__brand", "variants")
    )
    for product in products:
        rebuild_search_text_for_product(product)


def rebuild_search_text_for_phone_model(phone_model):
    """
    Rebuild search_text for all products compatible with the given phone model.
    Called when a model name changes.
    """
    from apps.products.models import Product

    product_ids = phone_model.compatible_products.values_list(
        "product_id",
        flat=True,
    )
    products = (
        Product.objects.filter(pk__in=product_ids)
        .select_related("category")
        .prefetch_related("compatibilities__phone_model__brand", "variants")
    )
    for product in products:
        rebuild_search_text_for_product(product)
