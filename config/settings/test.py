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

# Always use local FileSystemStorage in tests unless explicitly overridden
USE_S3_STORAGE = False
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    },
}

# Disable CSP in tests
CONTENT_SECURITY_POLICY = None
