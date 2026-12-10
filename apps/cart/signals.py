"""
Cart signals.

Handles automatic merging of guest cart into user cart on login.
"""

import logging

from django.contrib import messages
from django.contrib.auth.signals import user_logged_in
from django.contrib.messages.api import MessageFailure
from django.dispatch import receiver

from apps.cart.models import Cart, CartStatus
from apps.cart.services import CartService

logger = logging.getLogger(__name__)


@receiver(user_logged_in)
def merge_guest_cart_on_login(sender, request, user, **kwargs):
    """
    When a user logs in, merge their guest session cart into their user cart.
    """
    if not request or not hasattr(request, "session"):
        return

    guest_cart = None

    # Check 1: cart_id saved in session
    cart_id = request.session.get("cart_id")
    if cart_id:
        guest_cart = Cart.objects.filter(
            id=cart_id,
            status=CartStatus.OPEN,
            user__isnull=True,
        ).first()

    # Check 2: guest_session_key saved in session before cycle_key()
    if not guest_cart:
        guest_session_key = request.session.get("guest_session_key")
        if guest_session_key:
            guest_cart = Cart.objects.filter(
                session_key=guest_session_key,
                status=CartStatus.OPEN,
                user__isnull=True,
            ).first()

    # Check 3: _pre_login_session_key attribute on request
    if not guest_cart:
        pre_key = getattr(request, "_pre_login_session_key", None)
        if pre_key:
            guest_cart = Cart.objects.filter(
                session_key=pre_key,
                status=CartStatus.OPEN,
                user__isnull=True,
            ).first()

    # Check 4: current session_key (if cycle_key wasn't called)
    if not guest_cart and request.session.session_key:
        guest_cart = Cart.objects.filter(
            session_key=request.session.session_key,
            status=CartStatus.OPEN,
            user__isnull=True,
        ).first()

    if not guest_cart or guest_cart.is_empty:
        return

    user_cart = CartService.get_or_create_cart(user=user)
    if guest_cart.id != user_cart.id:
        logger.info(
            "Merging guest cart %s into user cart %s for user %s",
            guest_cart.id,
            user_cart.id,
            user.phone_number,
        )
        CartService.merge_carts(guest_cart, user_cart)
        request.session.pop("cart_id", None)
        request.session.pop("guest_session_key", None)
        for msg in getattr(user_cart, "_merge_warnings", []):
            try:
                messages.warning(request, msg)
            except MessageFailure:
                break
