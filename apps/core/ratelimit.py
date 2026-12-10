"""
Atomic Rate Limiter implementation using Django cache (Redis in prod / LocMem in dev).

Section 9-1:
- Atomic cache operations (cache.add with initial TTL + cache.incr)
- ValueError handling when key expires between add and incr
- Rightmost untrusted IP extraction from X-Forwarded-For (XFF spoofing prevention)
- Separate keys for IP and phone number
"""

import ipaddress
from dataclasses import dataclass

from django.conf import settings
from django.core.cache import cache
from django.http import HttpRequest

from apps.core.text import normalize_digits


@dataclass
class RateLimitResult:
    """Result of a rate limit check."""

    allowed: bool
    limit: int
    current: int
    retry_after: int  # in seconds


def get_client_ip(request: HttpRequest) -> str:
    """
    Extract client IP address safely (Section 9-1).

    Traverses X-Forwarded-For from right to left, stripping trusted proxy IPs.
    The first untrusted IP encountered is the actual client IP.
    If REMOTE_ADDR itself is not in TRUSTED_PROXY_IPS, X-Forwarded-For is IGNORED completely
    to prevent header spoofing from direct clients.
    """
    remote_addr = request.META.get("REMOTE_ADDR", "127.0.0.1").strip()
    trusted_proxies = getattr(settings, "TRUSTED_PROXY_IPS", ["127.0.0.1"])

    # If the immediate peer connecting to Django is NOT trusted, do NOT trust X-Forwarded-For
    if remote_addr not in trusted_proxies:
        return remote_addr

    xff_header = request.META.get("HTTP_X_FORWARDED_FOR")
    if not xff_header:
        return remote_addr

    # Split and clean the IP chain: client, proxy1, proxy2, ...
    ips = [ip.strip() for ip in xff_header.split(",") if ip.strip()]
    if not ips:
        return remote_addr

    # Traverse from right to left, skipping trusted proxies
    for ip in reversed(ips):
        # Validate that ip is a valid IP address string
        try:
            ipaddress.ip_address(ip)
        except ValueError:
            # If invalid IP is provided, skip or treat as untrusted
            return ip

        if ip not in trusted_proxies:
            return ip

    # If all IPs in XFF were trusted, return the leftmost one
    return ips[0]


class RateLimiter:
    """Atomic rate limiter backed by Django cache."""

    @classmethod
    def check_and_increment(
        cls,
        key: str,
        limit: int,
        window_seconds: int,
    ) -> RateLimitResult:
        """
        Atomically check and increment the rate limit counter for a key.

        Uses cache.add() to initialize counter with TTL.
        Handles ValueError / None if the key expires between add and incr.
        """
        cache_key = f"rl:{key}"

        # Initialize counter with 0 if it doesn't exist
        cache.add(cache_key, 0, timeout=window_seconds)

        # Increment atomically
        try:
            current = cache.incr(cache_key)
        except ValueError:
            # Key may have expired between add and incr, re-add and set
            cache.add(cache_key, 1, timeout=window_seconds)
            current = 1

        allowed = current <= limit
        retry_after = window_seconds if not allowed else 0

        return RateLimitResult(
            allowed=allowed,
            limit=limit,
            current=current,
            retry_after=retry_after,
        )

    @classmethod
    def check_login_rate_limits(
        cls,
        request: HttpRequest,
        phone_number: str,
    ) -> RateLimitResult:
        """Check both IP-based and Phone-based rate limits for login."""
        client_ip = get_client_ip(request)
        normalized_phone = normalize_digits((phone_number or "").strip())

        # 1. Check IP rate limit
        ip_limit = getattr(settings, "RATE_LIMIT_LOGIN_PER_IP", 20)
        ip_window = getattr(settings, "RATE_LIMIT_LOGIN_PER_IP_WINDOW", 900)
        ip_result = cls.check_and_increment(f"login:ip:{client_ip}", ip_limit, ip_window)
        if not ip_result.allowed:
            return ip_result

        # 2. Check Phone rate limit
        phone_limit = getattr(settings, "RATE_LIMIT_LOGIN_PER_PHONE", 5)
        phone_window = getattr(settings, "RATE_LIMIT_LOGIN_PER_PHONE_WINDOW", 900)
        phone_result = cls.check_and_increment(
            f"login:phone:{normalized_phone}", phone_limit, phone_window
        )
        return phone_result

    @classmethod
    def check_register_rate_limit(cls, request: HttpRequest) -> RateLimitResult:
        """Check IP-based rate limit for registration."""
        client_ip = get_client_ip(request)
        ip_limit = getattr(settings, "RATE_LIMIT_REGISTER_PER_IP", 5)
        ip_window = getattr(settings, "RATE_LIMIT_REGISTER_PER_IP_WINDOW", 3600)
        return cls.check_and_increment(f"register:ip:{client_ip}", ip_limit, ip_window)

    @classmethod
    def check_payment_rate_limit(cls, user_id: int) -> RateLimitResult:
        """Check user-based rate limit for payment requests (Section 9-1)."""
        limit = getattr(settings, "RATE_LIMIT_PAYMENT_PER_USER", 10)
        window = getattr(settings, "RATE_LIMIT_PAYMENT_PER_USER_WINDOW", 3600)
        return cls.check_and_increment(f"payment:user:{user_id}", limit, window)
