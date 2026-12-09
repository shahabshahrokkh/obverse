from .base import *  # noqa: F401, F403
from .base import ALLOWED_HOSTS, CACHES, SECRET_KEY, env  # noqa: F811

# Production settings

DEBUG = False

# Redis is strictly required in production (Section 4 & Section 9-1)
# LocMemCache fallback is strictly forbidden in production.
REDIS_URL = env("REDIS_URL", default="")
if not REDIS_URL:
    raise ValueError(  # noqa: EM101
        "REDIS_URL must be explicitly configured in production"
    )

if CACHES.get("default", {}).get("BACKEND") != "django.core.cache.backends.redis.RedisCache":
    raise ValueError(  # noqa: EM101
        "Production cache backend must be django.core.cache.backends.redis.RedisCache"
    )

# Security & Reverse Proxy (Render terminates TLS at proxy)
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
USE_X_FORWARDED_HOST = True
SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=True)
SECURE_REDIRECT_EXEMPT = [r"^healthz/$"]
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SESSION_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SECURE = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])

# SECRET_KEY must be set to a real value in production
if (
    not SECRET_KEY
    or SECRET_KEY == "change-me-to-a-real-secret-key"  # noqa: S105
    or SECRET_KEY.startswith("django-insecure-")  # noqa: S105
):
    raise ValueError(  # noqa: EM101
        "SECRET_KEY must be set to a real value in production"
    )

# ALLOWED_HOSTS must be explicitly configured in production
ALLOWED_HOSTS = [h.strip() for h in ALLOWED_HOSTS if h.strip()]
if not ALLOWED_HOSTS:
    raise ValueError(  # noqa: EM101
        "ALLOWED_HOSTS must be explicitly configured in production"
    )
