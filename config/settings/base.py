from pathlib import Path
from urllib.parse import urlparse

import environ

# Build paths
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# Environment
env = environ.Env()
env.read_env(BASE_DIR / ".env")

# SECURITY
SECRET_KEY = env("SECRET_KEY", default="django-insecure-build-placeholder-key-replace-in-env-file")
DEBUG = env.bool("DEBUG", default=False)
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=[])

# Custom user model — MUST be set before any migration
AUTH_USER_MODEL = "accounts.User"

# Application definition
DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
]

THIRD_PARTY_APPS = [
    "csp",
]

LOCAL_APPS = [
    "apps.core",
    "apps.accounts",
    "apps.products",
    "apps.pricing",
    "apps.cart",
    "apps.orders",
    "apps.shipping",
    "apps.payments",
]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "csp.middleware.CSPMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.core.context_processors.store_branding",
                "apps.cart.context_processors.cart",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Database — PostgreSQL with psycopg3
DATABASES = {
    "default": env.db("DATABASE_URL"),
}
DATABASES["default"]["ENGINE"] = "django.db.backends.postgresql"

# Cache — Redis
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": env("REDIS_URL", default="redis://127.0.0.1:6379/0"),
    }
}

# Session — Redis
SESSION_ENGINE = "django.contrib.sessions.backends.cache"
SESSION_CACHE_ALIAS = "default"

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Internationalization — Persian / RTL
LANGUAGE_CODE = "fa"
TIME_ZONE = "Asia/Tehran"
USE_I18N = True
USE_TZ = True

# Static files
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

# Object Storage (S3-compatible via django-storages) with local FileSystem fallback
AWS_STORAGE_BUCKET_NAME = env("AWS_STORAGE_BUCKET_NAME", default="").strip()
AWS_ACCESS_KEY_ID = env("AWS_ACCESS_KEY_ID", default="").strip()
AWS_SECRET_ACCESS_KEY = env("AWS_SECRET_ACCESS_KEY", default="").strip()
AWS_S3_ENDPOINT_URL = env("AWS_S3_ENDPOINT_URL", default="").strip() or None
AWS_S3_REGION_NAME = env("AWS_S3_REGION_NAME", default="").strip() or None
AWS_S3_CUSTOM_DOMAIN = env("AWS_S3_CUSTOM_DOMAIN", default="").strip() or None
AWS_S3_SIGNATURE_VERSION = env("AWS_S3_SIGNATURE_VERSION", default="s3v4").strip() or "s3v4"
AWS_S3_ADDRESSING_STYLE = env("AWS_S3_ADDRESSING_STYLE", default="auto").strip() or "auto"
AWS_S3_MEDIA_LOCATION = env("AWS_S3_MEDIA_LOCATION", default="media").strip() or "media"
AWS_S3_PRIVATE_LOCATION = (
    env("AWS_S3_PRIVATE_LOCATION", default="media_private").strip() or "media_private"
)
AWS_S3_PUBLIC_ACL = env("AWS_S3_PUBLIC_ACL", default="").strip() or None
AWS_S3_PRIVATE_ACL = env("AWS_S3_PRIVATE_ACL", default="").strip() or None
AWS_S3_QUERYSTRING_AUTH = env.bool("AWS_S3_QUERYSTRING_AUTH", default=False)
AWS_PRIVATE_URL_EXPIRY = env.int("AWS_PRIVATE_URL_EXPIRY", default=300)

USE_S3_STORAGE = env.bool(
    "USE_S3_STORAGE",
    default=bool(AWS_STORAGE_BUCKET_NAME and AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY),
)

if USE_S3_STORAGE:
    _DEFAULT_STORAGE = {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "bucket_name": AWS_STORAGE_BUCKET_NAME,
            "access_key": AWS_ACCESS_KEY_ID,
            "secret_key": AWS_SECRET_ACCESS_KEY,
            "endpoint_url": AWS_S3_ENDPOINT_URL,
            "region_name": AWS_S3_REGION_NAME,
            "custom_domain": AWS_S3_CUSTOM_DOMAIN,
            "location": AWS_S3_MEDIA_LOCATION,
            "default_acl": AWS_S3_PUBLIC_ACL,
            "querystring_auth": AWS_S3_QUERYSTRING_AUTH,
            "signature_version": AWS_S3_SIGNATURE_VERSION,
            "addressing_style": AWS_S3_ADDRESSING_STYLE,
            "file_overwrite": False,
        },
    }
else:
    _DEFAULT_STORAGE = {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    }

STORAGES = {
    "default": _DEFAULT_STORAGE,
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    },
}

# Media files
if USE_S3_STORAGE and AWS_S3_CUSTOM_DOMAIN:
    MEDIA_URL = f"https://{AWS_S3_CUSTOM_DOMAIN}/{AWS_S3_MEDIA_LOCATION}/"
else:
    MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"
SERVE_MEDIA = env.bool("SERVE_MEDIA", default=False)

# Private media (wholesale documents — D11)
PRIVATE_MEDIA_ROOT = BASE_DIR / "media_private"

# Default primary key
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Store / Brand Identity (Single Source of Truth)
STORE_NAME = env("STORE_NAME", default="SHABSHAH")
STORE_NAME_FA = env("STORE_NAME_FA", default="SHABSHAH")
STORE_TAGLINE = env("STORE_TAGLINE", default="آرشیو پوشاک")
STORE_SEASON_LABEL = env("STORE_SEASON_LABEL", default="AW26 / SS27")

# Admin URL
ADMIN_URL = env("ADMIN_URL", default="admin/")

# ZarinPal
ZARINPAL_MERCHANT_ID = env("ZARINPAL_MERCHANT_ID", default="")
ZARINPAL_SANDBOX = env.bool("ZARINPAL_SANDBOX", default=True)
ZARINPAL_CALLBACK_BASE_URL = env("ZARINPAL_CALLBACK_BASE_URL", default="http://localhost:8000")

# Rate limiting settings (Section 9-1)
RATE_LIMIT_LOGIN_PER_PHONE = env.int("RATE_LIMIT_LOGIN_PER_PHONE", default=5)
RATE_LIMIT_LOGIN_PER_PHONE_WINDOW = env.int(
    "RATE_LIMIT_LOGIN_PER_PHONE_WINDOW",
    default=900,  # 15 min
)
RATE_LIMIT_LOGIN_PER_IP = env.int("RATE_LIMIT_LOGIN_PER_IP", default=20)
RATE_LIMIT_LOGIN_PER_IP_WINDOW = env.int("RATE_LIMIT_LOGIN_PER_IP_WINDOW", default=900)
RATE_LIMIT_REGISTER_PER_IP = env.int("RATE_LIMIT_REGISTER_PER_IP", default=5)
RATE_LIMIT_REGISTER_PER_IP_WINDOW = env.int(
    "RATE_LIMIT_REGISTER_PER_IP_WINDOW",
    default=3600,  # 1 hour
)
RATE_LIMIT_PAYMENT_PER_USER = env.int("RATE_LIMIT_PAYMENT_PER_USER", default=10)
RATE_LIMIT_PAYMENT_PER_USER_WINDOW = env.int("RATE_LIMIT_PAYMENT_PER_USER_WINDOW", default=3600)

# Internal Cron Maintenance Secret (X-Cron-Secret / Authorization: Bearer)
CRON_SECRET = env("CRON_SECRET", default="").strip()

# Trusted proxy for X-Forwarded-For (Section 9-1)
TRUSTED_PROXY_IPS = env.list("TRUSTED_PROXY_IPS", default=["127.0.0.1"])

# Content Security Policy (django-csp)
_CSP_IMG_SRC = ["'self'", "data:", "https://images.higgs.ai", "https://*.cloudfront.net"]
if AWS_S3_CUSTOM_DOMAIN:
    _CSP_IMG_SRC.append(f"https://{AWS_S3_CUSTOM_DOMAIN}")
if AWS_S3_ENDPOINT_URL:
    _parsed_endpoint = urlparse(AWS_S3_ENDPOINT_URL)
    if _parsed_endpoint.scheme and _parsed_endpoint.netloc:
        _CSP_IMG_SRC.append(f"{_parsed_endpoint.scheme}://{_parsed_endpoint.netloc}")
        _CSP_IMG_SRC.append(f"{_parsed_endpoint.scheme}://*.{_parsed_endpoint.netloc}")

CONTENT_SECURITY_POLICY = {
    "DIRECTIVES": {
        "default-src": ["'self'"],
        "script-src": ["'self'"],
        "style-src": ["'self'", "'unsafe-inline'"],
        "img-src": list(dict.fromkeys(_CSP_IMG_SRC)),
        "font-src": ["'self'"],
        "connect-src": ["'self'"],
        "frame-ancestors": ["'none'"],
        "base-uri": ["'self'"],
        "form-action": ["'self'"],
    },
}
