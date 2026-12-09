"""Core template context processors for store-wide branding."""

from django.conf import settings


def store_branding(request):
    """Expose centralized store identity constants to all templates."""
    return {
        "STORE_NAME": settings.STORE_NAME,
        "STORE_NAME_FA": settings.STORE_NAME_FA,
        "STORE_TAGLINE": settings.STORE_TAGLINE,
        "STORE_SEASON_LABEL": settings.STORE_SEASON_LABEL,
    }
