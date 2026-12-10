"""Core template context processors for store-wide branding and shipping metadata."""

from django.conf import settings
from django.db import DatabaseError


def _get_free_shipping_threshold() -> int:
    """Return active default shipping free-over threshold in Toman (0 if unset)."""
    try:
        from apps.shipping.services import ShippingService

        est = ShippingService.estimate_default_shipping(subtotal=0, is_empty=True)
        return int(est.get("free_over_amount") or 0)
    except (DatabaseError, RuntimeError):
        return 0


def store_branding(request):
    """Expose centralized store identity constants and shipping threshold to all templates."""
    return {
        "STORE_NAME": settings.STORE_NAME,
        "STORE_NAME_FA": settings.STORE_NAME_FA,
        "STORE_TAGLINE": settings.STORE_TAGLINE,
        "STORE_SEASON_LABEL": settings.STORE_SEASON_LABEL,
        "FREE_SHIPPING_THRESHOLD": _get_free_shipping_threshold(),
    }
