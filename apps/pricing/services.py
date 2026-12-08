"""
Centralized pricing service for Mojanebi (Section 7-2).

PricingService.get_unit_price() is the SINGLE source of truth for pricing.
Prices are NEVER accepted from the browser — only variant_id and quantity.

Algorithm (D3):
1. If an active CustomerPrice exists for (user, variant) → use it.
2. Otherwise, candidates: Retail, active SalePrice, group tier
   (highest min_quantity ≤ quantity). Pick the minimum.
3. Price NEVER exceeds Retail. If invalid data is found in DB
   (bypassed validation), fall back to Retail and log ERROR.
"""

import logging
from dataclasses import dataclass

from django.utils import timezone

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PriceResult:
    """Result of a price calculation."""

    unit_price: int
    source: str  # 'customer', 'group_tier', 'sale', 'retail'


class PricingService:
    """
    Centralized pricing engine.

    All price calculations MUST go through this service.
    """

    # Valid source labels matching OrderLine.price_source choices
    SOURCE_RETAIL = "retail"
    SOURCE_CUSTOMER = "customer"
    SOURCE_GROUP_TIER = "group_tier"
    SOURCE_SALE = "sale"

    @classmethod
    def get_unit_price(
        cls,
        variant,
        user=None,
        quantity: int = 1,
    ) -> PriceResult:
        """
        Calculate the unit price for a variant given user and quantity.

        Args:
            variant: ProductVariant instance (must have product loaded).
            user: User instance or None (anonymous/guest).
            quantity: Number of units being purchased.

        Returns:
            PriceResult with unit_price (int, Toman) and source label.
        """
        retail_price = variant.effective_price

        # --- Step 1: CustomerPrice (absolute override) ---
        if user and user.is_authenticated:
            customer_price = cls._get_active_customer_price(
                variant,
                user,
            )
            if customer_price is not None:
                if customer_price > retail_price:
                    logger.error(
                        "CustomerPrice %d > Retail %d for variant pk=%s, "
                        "user pk=%s. Falling back to Retail.",
                        customer_price,
                        retail_price,
                        variant.pk,
                        user.pk,
                    )
                    return PriceResult(
                        unit_price=retail_price,
                        source=cls.SOURCE_RETAIL,
                    )
                return PriceResult(
                    unit_price=customer_price,
                    source=cls.SOURCE_CUSTOMER,
                )

        # --- Step 2: Collect candidates ---
        best_price = retail_price
        best_source = cls.SOURCE_RETAIL

        # 2a. SalePrice
        sale_price = cls._get_active_sale_price(variant)
        if sale_price is not None:
            if sale_price > retail_price:
                logger.error(
                    "SalePrice %d > Retail %d for variant pk=%s. Ignoring sale price.",
                    sale_price,
                    retail_price,
                    variant.pk,
                )
            elif sale_price < best_price:
                best_price = sale_price
                best_source = cls.SOURCE_SALE

        # 2b. GroupPrice (only for authenticated users with a group)
        if user and user.is_authenticated:
            group_price = cls._get_group_price(
                variant,
                user.customer_group,
                quantity,
            )
            if group_price is not None:
                if group_price > retail_price:
                    logger.error(
                        "GroupPrice %d > Retail %d for variant pk=%s, "
                        "group=%s. Ignoring group price.",
                        group_price,
                        retail_price,
                        variant.pk,
                        user.customer_group,
                    )
                elif group_price < best_price:
                    best_price = group_price
                    best_source = cls.SOURCE_GROUP_TIER

        return PriceResult(unit_price=best_price, source=best_source)

    @classmethod
    def _get_active_customer_price(
        cls,
        variant,
        user,
    ) -> int | None:
        """Find active, currently valid CustomerPrice for user+variant."""
        from apps.pricing.models import CustomerPrice

        now = timezone.now()
        # Filter active prices within time range
        qs = (
            CustomerPrice.objects.filter(
                variant=variant,
                user=user,
                is_active=True,
            )
            .filter(
                # starts_at is null or <= now
                models_q_starts_valid(now),
            )
            .filter(
                # ends_at is null or >= now
                models_q_ends_valid(now),
            )
            .order_by("price")
        )

        cp = qs.first()
        if cp:
            return cp.price
        return None

    @classmethod
    def _get_active_sale_price(
        cls,
        variant,
    ) -> int | None:
        """Find the lowest active SalePrice currently in effect."""
        from apps.pricing.models import SalePrice

        now = timezone.now()
        sp = (
            SalePrice.objects.filter(
                variant=variant,
                is_active=True,
                starts_at__lte=now,
                ends_at__gte=now,
            )
            .order_by("price")
            .values_list("price", flat=True)
            .first()
        )
        return sp

    @classmethod
    def _get_group_price(
        cls,
        variant,
        customer_group: str,
        quantity: int,
    ) -> int | None:
        """
        Find the best group price for the user's group and quantity.

        Selects the tier with the highest min_quantity ≤ quantity
        (i.e., the most specific applicable tier).
        """
        from apps.pricing.models import GroupPrice

        gp = (
            GroupPrice.objects.filter(
                variant=variant,
                group=customer_group,
                min_quantity__lte=quantity,
            )
            .order_by("-min_quantity")
            .values_list("price", flat=True)
            .first()
        )
        return gp


def models_q_starts_valid(now):
    """Q filter: starts_at is null OR starts_at <= now."""
    from django.db.models import Q

    return Q(starts_at__isnull=True) | Q(starts_at__lte=now)


def models_q_ends_valid(now):
    """Q filter: ends_at is null OR ends_at >= now."""
    from django.db.models import Q

    return Q(ends_at__isnull=True) | Q(ends_at__gte=now)
