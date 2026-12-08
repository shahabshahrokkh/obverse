"""
Product signals for auto-creating default variants and updating search_text.

Connected in ProductsConfig.ready().
"""

import logging

from django.db.models.signals import post_save
from django.dispatch import receiver

logger = logging.getLogger(__name__)


@receiver(post_save, sender="products.Product")
def auto_create_default_variant(sender, instance, created, **kwargs):
    """
    After creating a Product, ensure it has a default variant.
    Also rebuilds search_text after save.
    """
    if created:
        from apps.products.services import ensure_default_variant

        ensure_default_variant(instance)

    from apps.products.services import rebuild_search_text_for_product

    rebuild_search_text_for_product(instance)


@receiver(post_save, sender="products.ProductVariant")
def update_search_text_on_variant_change(sender, instance, created, **kwargs):
    """
    Rebuild parent product's search_text when a variant is saved.
    Also clean up auto-created dummy variant if a custom variant is added.
    """
    if created and instance.sku != f"P{instance.product_id}-DEFAULT":
        sender.objects.filter(
            product_id=instance.product_id,
            sku=f"P{instance.product_id}-DEFAULT",
            stock=0,
        ).delete()

    from apps.products.services import rebuild_search_text_for_product

    try:
        rebuild_search_text_for_product(instance.product)
    except Exception:
        logger.exception(
            "Failed to rebuild search_text for product pk=%s",
            instance.product_id,
        )


@receiver(post_save, sender="products.ProductCompatibility")
def update_search_text_on_compatibility_change(sender, instance, **kwargs):
    """Rebuild product's search_text when compatibility is added/changed."""
    from apps.products.services import rebuild_search_text_for_product

    try:
        from apps.products.models import Product

        product = Product.objects.select_related("category").get(pk=instance.product_id)
        rebuild_search_text_for_product(product)
    except Exception:
        logger.exception(
            "Failed to rebuild search_text on compatibility change for product pk=%s",
            instance.product_id,
        )


@receiver(post_save, sender="products.PhoneBrand")
def update_search_text_on_brand_name_change(sender, instance, **kwargs):
    """Rebuild search_text for all products when a brand name changes."""
    from apps.products.services import rebuild_search_text_for_phone_brand

    try:
        rebuild_search_text_for_phone_brand(instance)
    except Exception:
        logger.exception(
            "Failed to rebuild search_text for brand pk=%s",
            instance.pk,
        )


@receiver(post_save, sender="products.PhoneModel")
def update_search_text_on_model_name_change(sender, instance, **kwargs):
    """Rebuild search_text for all products when a phone model name changes."""
    from apps.products.services import rebuild_search_text_for_phone_model

    try:
        rebuild_search_text_for_phone_model(instance)
    except Exception:
        logger.exception(
            "Failed to rebuild search_text for phone model pk=%s",
            instance.pk,
        )
