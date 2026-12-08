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


@receiver(post_save, sender="products.BrandCollab")
def update_search_text_on_brand_collab_change(sender, instance, **kwargs):
    """Rebuild search_text for all products when a BrandCollab changes."""
    from apps.products.services import rebuild_search_text_for_brand_collab

    try:
        rebuild_search_text_for_brand_collab(instance)
    except Exception:
        logger.exception(
            "Failed to rebuild search_text for brand_collab pk=%s",
            instance.pk,
        )


@receiver(post_save, sender="products.Season")
def update_search_text_on_season_change(sender, instance, **kwargs):
    """Rebuild search_text for all products when a Season changes."""
    from apps.products.services import rebuild_search_text_for_season

    try:
        rebuild_search_text_for_season(instance)
    except Exception:
        logger.exception(
            "Failed to rebuild search_text for season pk=%s",
            instance.pk,
        )
