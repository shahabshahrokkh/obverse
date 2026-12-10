from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

from apps.core.views import HealthCheckView, InternalCronMaintenanceView
from apps.products.views import HomeView

admin.site.site_header = f"پنل مدیریت {settings.STORE_NAME}"
admin.site.site_title = f"مدیریت {settings.STORE_NAME}"
admin.site.index_title = "مدیریت فروشگاه پوشاک و لوک‌بوک"

urlpatterns = [
    path("healthz/", HealthCheckView.as_view(), name="healthz"),
    path(
        "internal/cron/maintenance/",
        InternalCronMaintenanceView.as_view(),
        name="internal_cron_maintenance",
    ),
    path("favicon.ico", RedirectView.as_view(url="/static/favicon.svg", permanent=False)),
    path(settings.ADMIN_URL, admin.site.urls),
    path("accounts/", include("apps.accounts.urls")),
    path("products/", include("apps.products.urls")),
    path("cart/", include("apps.cart.urls")),
    path("orders/", include("apps.orders.urls")),
    path("payments/", include("apps.payments.urls")),
    path("", HomeView.as_view(), name="home"),
]

if not getattr(settings, "USE_S3_STORAGE", False):
    if settings.DEBUG:
        from django.conf.urls.static import static

        urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    elif getattr(settings, "SERVE_MEDIA", False):
        from django.urls import re_path
        from django.views.static import serve

        urlpatterns += [
            re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
        ]
