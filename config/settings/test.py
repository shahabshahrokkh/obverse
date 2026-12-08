from .base import *  # noqa: F401, F403

# Test settings

DEBUG = False

# Use a fast hasher for tests
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.MD5PasswordHasher",
]

# In-memory cache for tests (no Redis dependency)
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
    }
}

# Session backed by DB for test isolation
SESSION_ENGINE = "django.contrib.sessions.backends.db"

# Disable CSP in tests
CONTENT_SECURITY_POLICY = None
