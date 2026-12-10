"""Phase 6 infrastructure tests: protected cron endpoint and S3/local storage fallback."""

import json
import logging
import os
import subprocess
import sys
import uuid
from datetime import timedelta
from unittest.mock import MagicMock, patch

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.storage import FileSystemStorage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import Address, WholesaleApplication
from apps.cart.models import Cart
from apps.cart.services import CartService
from apps.core.files import PrivateFileSystemStorage, private_storage
from apps.orders.models import Order, OrderStatus, StockMovement, StockMovementReason
from apps.orders.services import OrderService
from apps.products.models import Category, Product, ProductVariant
from apps.shipping.models import City, Province, ShippingMethod

User = get_user_model()


# ---------------------------------------------------------------------------
# 1. Protected Internal Cron Maintenance Endpoint
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestInternalCronMaintenanceView:
    def test_get_method_not_allowed(self, client):
        resp = client.get(reverse("internal_cron_maintenance"))
        assert resp.status_code == 405

    @override_settings(CRON_SECRET="")
    def test_post_rejected_when_secret_not_configured(self, client, caplog):
        with caplog.at_level(logging.WARNING):
            resp = client.post(
                reverse("internal_cron_maintenance"),
                headers={"X-Cron-Secret": "anything"},
            )
        assert resp.status_code == 403
        assert resp["Cache-Control"] == "no-store"

    @override_settings(CRON_SECRET="super-secret-cron-token-123")
    def test_post_missing_or_wrong_secret_returns_403_without_logging_secret(self, client, caplog):
        with caplog.at_level(logging.DEBUG):
            resp_missing = client.post(reverse("internal_cron_maintenance"))
            resp_wrong = client.post(
                reverse("internal_cron_maintenance"),
                headers={"X-Cron-Secret": "wrong-token"},
            )
        assert resp_missing.status_code == 403
        assert resp_wrong.status_code == 403
        assert "super-secret-cron-token-123" not in caplog.text
        assert "wrong-token" not in caplog.text

    @override_settings(CRON_SECRET="super-secret-cron-token-123")
    def test_post_valid_secret_runs_idempotent_maintenance(self, client, caplog):
        user = User.objects.create_user(phone_number="09120001122", password="pass")
        province = Province.objects.create(name="تهران", code="01")
        city = City.objects.create(province=province, name="تهران")
        address = Address.objects.create(
            user=user,
            recipient_name="کاربر تست",
            recipient_phone="09120001122",
            province=province,
            city=city,
            postal_code="1234567890",
            address_line="خیابان آزادی، پلاک ۱",
        )
        shipping = ShippingMethod.objects.create(
            name="پست پیشتاز",
            code="pishtaz-cron",
            cost=50_000,
            is_active=True,
        )
        cat = Category.objects.create(name="تیشرت", slug="tshirt-cron")
        product = Product.objects.create(
            category=cat,
            title="تیشرت تست",
            slug="tshirt-cron-item",
            base_retail_price=500_000,
            is_active=True,
            is_published=True,
        )
        variant = ProductVariant.objects.create(
            product=product,
            name="مشکی M",
            sku="CRON-SKU-1",
            stock=10,
            is_active=True,
        )
        cart = Cart.objects.create(user=user)
        CartService.add_item(cart=cart, variant=variant, quantity=2)
        order = OrderService.create_from_cart(
            cart=cart,
            user=user,
            address=address,
            shipping_method=shipping,
            checkout_token=uuid.uuid4().hex,
        )
        Order.objects.filter(pk=order.pk).update(
            reserved_until=timezone.now() - timedelta(minutes=5)
        )

        secret = "super-secret-cron-token-123"
        with caplog.at_level(logging.DEBUG):
            resp1 = client.post(
                reverse("internal_cron_maintenance"),
                headers={"X-Cron-Secret": secret},
            )
            # Second invocation using Bearer header must be idempotent
            resp2 = client.post(
                reverse("internal_cron_maintenance"),
                headers={"Authorization": f"Bearer {secret}"},
            )

        assert resp1.status_code == 200
        assert resp2.status_code == 200
        assert resp1["Cache-Control"] == "no-store"
        assert resp1.json()["status"] == "ok"

        order.refresh_from_db()
        variant.refresh_from_db()
        assert order.status == OrderStatus.EXPIRED
        assert variant.stock == 10
        assert (
            StockMovement.objects.filter(order=order, reason=StockMovementReason.RELEASE).count()
            == 1
        )
        assert secret not in caplog.text


# ---------------------------------------------------------------------------
# 2. Storage S3 Backend & Local Fallback + Private Presigned URLs
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestStorageAndPrivateMedia:
    def test_private_storage_deconstruct_preserves_migration_path(self):
        path, args, kwargs = private_storage.deconstruct()
        assert path == "apps.core.files.PrivateFileSystemStorage"
        assert args == []
        assert kwargs == {}

    @override_settings(USE_S3_STORAGE=False)
    def test_local_fallback_uses_filesystem_without_public_url(self, tmp_path):
        with override_settings(PRIVATE_MEDIA_ROOT=tmp_path):
            backend = PrivateFileSystemStorage()._get_backend()
            assert isinstance(backend, FileSystemStorage)
            assert str(tmp_path) == str(backend.location)
            assert backend._base_url is None

    @override_settings(
        USE_S3_STORAGE=True,
        AWS_STORAGE_BUCKET_NAME="shabshah-bucket",
        AWS_ACCESS_KEY_ID="test-key",
        AWS_SECRET_ACCESS_KEY="test-secret",
        AWS_S3_ENDPOINT_URL="https://s3.example.com",
        AWS_S3_REGION_NAME="default",
        AWS_S3_PRIVATE_LOCATION="media_private",
        AWS_PRIVATE_URL_EXPIRY=180,
    )
    def test_s3_private_backend_configures_private_signed_urls(self):
        mock_backend = MagicMock()
        mock_backend.url.return_value = "https://s3.example.com/signed-url"

        with patch("storages.backends.s3.S3Storage", return_value=mock_backend) as mock_cls:
            storage = PrivateFileSystemStorage()
            url = storage.generate_signed_url(
                "wholesale_docs/2026/01/doc.pdf",
                filename="wholesale_doc_1.pdf",
                mime_type="application/pdf",
            )

        assert url == "https://s3.example.com/signed-url"
        mock_cls.assert_called_once()
        init_kwargs = mock_cls.call_args.kwargs
        assert init_kwargs["custom_domain"] is None
        assert init_kwargs["location"] == "media_private"
        assert init_kwargs["querystring_auth"] is True
        assert init_kwargs["querystring_expire"] == 180
        mock_backend.url.assert_called_once_with(
            "wholesale_docs/2026/01/doc.pdf",
            parameters={
                "ResponseContentDisposition": 'attachment; filename="wholesale_doc_1.pdf"',
                "ResponseContentType": "application/pdf",
            },
            expire=180,
        )

    def test_private_document_download_redirects_to_signed_url_in_s3_mode(self, client, tmp_path):
        owner = User.objects.create_user(phone_number="09125550001", password="pass")
        other = User.objects.create_user(phone_number="09125550002", password="pass")
        reviewer = User.objects.create_user(
            phone_number="09125550003", password="pass", is_staff=True
        )
        perm = Permission.objects.get(
            codename="view_wholesaleapplication", content_type__app_label="accounts"
        )
        reviewer.user_permissions.add(perm)

        # Create app record using temp local storage, then simulate S3 mode on download
        pdf = SimpleUploadedFile("doc.pdf", b"%PDF-1.4 sample", content_type="application/pdf")
        with override_settings(PRIVATE_MEDIA_ROOT=tmp_path):
            app = WholesaleApplication.objects.create(
                user=owner,
                company_name="شرکت شبشه",
                registration_number="111",
                economic_code="222",
                phone="02188888888",
                address="تهران",
                document=pdf,
            )

        mock_s3 = MagicMock()
        mock_s3.exists.return_value = True
        mock_s3.url.return_value = (
            "https://s3.example.com/media_private/doc.pdf?X-Amz-Signature=abc"
        )

        with (
            override_settings(
                USE_S3_STORAGE=True,
                AWS_STORAGE_BUCKET_NAME="shabshah-bucket",
                AWS_ACCESS_KEY_ID="key",
                AWS_SECRET_ACCESS_KEY="secret",
            ),
            patch("storages.backends.s3.S3Storage", return_value=mock_s3),
        ):
            download_url = reverse("accounts:wholesale_document_download", kwargs={"pk": app.pk})

            # Unauthorized user still gets 403
            client.force_login(other)
            assert client.get(download_url).status_code == 403

            # Owner receives temporary signed redirect with no-store headers
            client.force_login(owner)
            resp_owner = client.get(download_url)
            assert resp_owner.status_code == 302
            assert resp_owner["Location"] == mock_s3.url.return_value
            assert "no-store" in resp_owner["Cache-Control"]
            assert resp_owner["X-Content-Type-Options"] == "nosniff"

            # Reviewer with permission also receives signed redirect
            client.force_login(reviewer)
            resp_reviewer = client.get(download_url)
            assert resp_reviewer.status_code == 302

            # Missing object in S3 returns 404
            mock_s3.exists.return_value = False
            assert client.get(download_url).status_code == 404

    def test_base_settings_enables_s3_and_csp_when_env_configured(self):
        env = os.environ.copy()
        env["DJANGO_SETTINGS_MODULE"] = "config.settings.base"
        env["AWS_STORAGE_BUCKET_NAME"] = "shabshah-prod-media"
        env["AWS_ACCESS_KEY_ID"] = "AKIA_TEST"
        env["AWS_SECRET_ACCESS_KEY"] = "SECRET_TEST"
        env["AWS_S3_ENDPOINT_URL"] = "https://s3.ir-thr-at1.arvanstorage.ir"
        env["AWS_S3_CUSTOM_DOMAIN"] = "cdn.shabshah.ir"
        env.pop("USE_S3_STORAGE", None)

        code = (
            "import json; from django.conf import settings; "
            "print(json.dumps({"
            "'use_s3': settings.USE_S3_STORAGE, "
            "'backend': settings.STORAGES['default']['BACKEND'], "
            "'media_url': settings.MEDIA_URL, "
            "'img_src': settings.CONTENT_SECURITY_POLICY['DIRECTIVES']['img-src']"
            "}))"
        )
        proc = subprocess.run(  # noqa: S603
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            env=env,
            check=True,
        )
        data = json.loads(proc.stdout.strip())
        assert data["use_s3"] is True
        assert data["backend"] == "storages.backends.s3.S3Storage"
        assert data["media_url"] == "https://cdn.shabshah.ir/media/"
        assert "https://cdn.shabshah.ir" in data["img_src"]
        assert "https://s3.ir-thr-at1.arvanstorage.ir" in data["img_src"]
