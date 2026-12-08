from .base import *  # noqa: F401, F403
from .base import env

# Development settings

DEBUG = True

ALLOWED_HOSTS = ["localhost", "127.0.0.1", "0.0.0.0"]  # noqa: S104

# In dev, fall back to in-memory cache and db sessions if Redis is unavailable locally
try:
    import redis

    _redis_url = env("REDIS_URL", default="redis://127.0.0.1:6379/0")
    _r = redis.from_url(_redis_url, socket_connect_timeout=0.5)
    _r.ping()
except Exception:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        }
    }
    SESSION_ENGINE = "django.contrib.sessions.backends.db"
