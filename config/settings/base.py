from pathlib import Path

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

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    },
}

# Media files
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

# Trusted proxy for X-Forwarded-For (Section 9-1)
TRUSTED_PROXY_IPS = env.list("TRUSTED_PROXY_IPS", default=["127.0.0.1"])

# Content Security Policy (django-csp)
CONTENT_SECURITY_POLICY = {
    "DIRECTIVES": {
        "default-src": ["'self'"],
        "script-src": ["'self'"],
        "style-src": ["'self'", "'unsafe-inline'", "https://fonts.googleapis.com"],
        "img-src": ["'self'", "data:", "https://images.higgs.ai", "https://*.cloudfront.net"],
        "font-src": ["'self'", "https://fonts.gstatic.com"],
        "connect-src": ["'self'"],
        "frame-ancestors": ["'none'"],
        "base-uri": ["'self'"],
        "form-action": ["'self'"],
    },
}
