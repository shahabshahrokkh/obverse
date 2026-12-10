"""
Comprehensive tests for accounts domain (Step 4.1):
1. Rate Limiting (XFF spoofing prevention, ValueError recovery on incr,
   IP counter persistence, registration limit)
2. User Registration, Login Open-Redirect Prevention, POST-only Logout
3. Address CRUD, City/Province validation, and IDOR Prevention (using load_iran_cities)
4. Wholesale Applications, 12MP/48MP acceptance, >50MP rejection, Magic Bytes validation
5. Private Document Download Access Control
   (Staff with explicit perm vs staff without perm vs owner)
6. Wholesale Review Business Service (select_for_update, double-approval prevention)
7. Customer group permission enforcement in UserAdmin
"""

import io
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, RequestFactory
from django.urls import reverse
from PIL import Image

from apps.accounts.admin import UserAdmin
from apps.accounts.models import Address, CustomerGroup, WholesaleApplication
from apps.accounts.services import WholesaleService
from apps.core.files import MAX_FILE_SIZE_BYTES, validate_wholesale_document
from apps.core.ratelimit import RateLimiter, get_client_ip
from apps.shipping.models import City, Province

User = get_user_model()


@pytest.fixture(autouse=True)
def clear_cache():
    """Clear cache before each test to ensure isolated rate limit counters."""
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def provinces_and_cities(db):
    """Load official 31 provinces and cities via management command."""
    call_command("load_iran_cities")
    tehran_prov = Province.objects.get(code="021")
    fars_prov = Province.objects.get(code="071")
    tehran_city = City.objects.get(province=tehran_prov, name="تهران")
    shiraz_city = City.objects.get(province=fars_prov, name="شیراز")

    return {
        "tehran_prov": tehran_prov,
        "fars_prov": fars_prov,
        "tehran_city": tehran_city,
        "shiraz_city": shiraz_city,
    }


def create_test_image(format="JPEG", size=(100, 100), color=(255, 0, 0)) -> bytes:
    """Helper to generate in-memory valid image bytes."""
    buf = io.BytesIO()
    img = Image.new("RGB", size, color=color)
    img.save(buf, format=format)
    return buf.getvalue()


def create_test_pdf() -> bytes:
    """Helper to generate in-memory valid minimal PDF bytes."""
    return b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"


# ==============================================================================
# 1. RATE LIMITING TESTS
# ==============================================================================


class TestRateLimiting:
    """Tests for Section 9-1 rate limiting and XFF security."""

    def test_xff_spoofing_prevented_when_remote_addr_not_trusted(self):
        """Untrusted remote_addr must ignore X-Forwarded-For header completely."""
        rf = RequestFactory()
        request = rf.get(
            "/",
            REMOTE_ADDR="198.51.100.1",  # Public/Untrusted client
            HTTP_X_FORWARDED_FOR="1.1.1.1, 2.2.2.2",  # Spoofed header
        )
        client_ip = get_client_ip(request)
        assert client_ip == "198.51.100.1"

    def test_xff_parsed_right_to_left_stripping_trusted_proxies(self, settings):
        """XFF chain is parsed right-to-left, taking the rightmost untrusted IP."""
        settings.TRUSTED_PROXY_IPS = ["127.0.0.1", "10.0.0.1", "10.0.0.2"]
        rf = RequestFactory()
        request = rf.get(
            "/",
            REMOTE_ADDR="10.0.0.1",
            HTTP_X_FORWARDED_FOR="198.51.100.5, 203.0.113.195, 10.0.0.2",
        )
        client_ip = get_client_ip(request)
        assert client_ip == "203.0.113.195"

    def test_ratelimiter_handles_value_error_on_incr_gracefully(self):
        """Simulate key expiration between add and incr causing ValueError."""
        with patch.object(cache, "incr", side_effect=ValueError("Key does not exist")):
            result = RateLimiter.check_and_increment("test_key", limit=5, window_seconds=60)
            assert result.allowed is True
            assert result.current == 1

    @pytest.mark.django_db
    def test_successful_login_does_not_reset_ip_counter(self):
        """Successful login must not clear or reset the IP rate limiter counter."""
        User.objects.create_user(phone_number="09121111111", password="validpass123")
        client = Client(REMOTE_ADDR="192.168.1.50")

        # Increment IP counter
        RateLimiter.check_and_increment("login:ip:192.168.1.50", limit=20, window_seconds=900)
        initial_ip_count = cache.get("rl:login:ip:192.168.1.50")
        assert initial_ip_count >= 1

        # Successful login
        response = client.post(
            "/accounts/login/",
            {"phone_number": "09121111111", "password": "validpass123"},
        )
        assert response.status_code == 302

        # IP counter is still intact (NOT reset)
        after_login_count = cache.get("rl:login:ip:192.168.1.50")
        assert after_login_count >= initial_ip_count

    @pytest.mark.django_db
    def test_login_rate_limit_blocks_excessive_attempts(self):
        """Exceeding phone rate limit returns HTTP 429."""
        client = Client()
        for _ in range(5):
            client.post("/accounts/login/", {"phone_number": "09129999999", "password": "wrong"})

        # 6th attempt should be blocked
        response = client.post(
            "/accounts/login/",
            {"phone_number": "09129999999", "password": "wrong"},
        )
        assert response.status_code == 429

    @pytest.mark.django_db
    def test_registration_rate_limit_blocks_excessive_attempts(self, settings):
        """Exceeding IP limit on registration returns HTTP 429."""
        settings.RATE_LIMIT_REGISTER_PER_IP = 2
        client = Client()

        # 2 registration attempts from same IP
        for i in range(2):
            client.post(
                "/accounts/register/",
                {
                    "phone_number": f"0912000000{i}",
                    "first_name": "نام",
                    "last_name": "فامیلی",
                    "password": "Password123!",
                    "password_confirm": "Password123!",
                },
                REMOTE_ADDR="192.168.1.88",
            )
            client.logout()

        # 3rd attempt from same IP is blocked by rate limiter
        response = client.post(
            "/accounts/register/",
            {
                "phone_number": "09120000009",
                "first_name": "نام",
                "last_name": "فامیلی",
                "password": "Password123!",
                "password_confirm": "Password123!",
            },
            REMOTE_ADDR="192.168.1.88",
        )
        assert response.status_code == 429


# ==============================================================================
# 2. USER REGISTRATION, LOGIN (OPEN-REDIRECT) & LOGOUT
# ==============================================================================


@pytest.mark.django_db
class TestAuthentication:
    """Tests for registration, login, open-redirect prevention and POST-only logout."""

    def test_user_registration_success(self):
        client = Client()
        response = client.post(
            "/accounts/register/",
            {
                "phone_number": "09123334455",
                "first_name": "علی",
                "last_name": "محمدی",
                "email": "ali@example.com",
                "password": "strongPassword123",
                "password_confirm": "strongPassword123",
            },
        )
        assert response.status_code == 302
        assert User.objects.filter(phone_number="09123334455").exists()

    def test_user_registration_password_mismatch(self):
        client = Client()
        response = client.post(
            "/accounts/register/",
            {
                "phone_number": "09123334456",
                "first_name": "علی",
                "last_name": "محمدی",
                "password": "strongPassword123",
                "password_confirm": "mismatchedPassword",
            },
        )
        assert response.status_code == 200
        assert not User.objects.filter(phone_number="09123334456").exists()

    def test_user_registration_requires_first_and_last_name(self):
        client = Client()
        response = client.post(
            "/accounts/register/",
            {
                "phone_number": "09123334499",
                "first_name": "   ",
                "last_name": "",
                "password": "strongPassword123",
                "password_confirm": "strongPassword123",
            },
        )
        assert response.status_code == 200
        html = response.content.decode("utf-8")
        assert "لطفاً نام خود را وارد کنید." in html
        assert "لطفاً نام خانوادگی خود را وارد کنید." in html
        assert not User.objects.filter(phone_number="09123334499").exists()

    def test_existing_user_without_names_can_still_login_and_view_profile(self):
        User.objects.create_user(phone_number="09123334488", password="strongPassword123")
        client = Client()
        login_res = client.post(
            "/accounts/login/",
            {"phone_number": "09123334488", "password": "strongPassword123"},
        )
        assert login_res.status_code == 302
        prof_res = client.get("/accounts/profile/")
        assert prof_res.status_code == 200

    def test_user_login_safe_next_redirect(self):
        """Safe relative next URL redirects to that target."""
        User.objects.create_user(phone_number="09124445566", password="mySecretPassword")
        client = Client()

        response = client.post(
            "/accounts/login/?next=/accounts/addresses/",
            {"phone_number": "09124445566", "password": "mySecretPassword"},
        )
        assert response.status_code == 302
        assert response.url == "/accounts/addresses/"

    def test_user_login_blocks_open_redirect(self):
        """Malicious external next URL is rejected; falls back to profile."""
        User.objects.create_user(phone_number="09124445567", password="mySecretPassword")
        client = Client()

        response = client.post(
            "/accounts/login/?next=https://attacker-phishing.com/steal",
            {"phone_number": "09124445567", "password": "mySecretPassword"},
        )
        assert response.status_code == 302
        # Redirects to profile instead of the external attacker URL
        assert response.url == "/accounts/profile/"

    def test_logout_view_rejects_get_method(self):
        """Logout must reject GET requests with 405 Method Not Allowed."""
        User.objects.create_user(phone_number="09124445568", password="pass")
        client = Client()
        client.login(phone_number="09124445568", password="pass")

        get_resp = client.get("/accounts/logout/")
        assert get_resp.status_code == 405

        post_resp = client.post("/accounts/logout/")
        assert post_resp.status_code == 302
        assert "_auth_user_id" not in client.session


# ==============================================================================
# 3. ADDRESS CRUD & IDOR PREVENTION
# ==============================================================================


@pytest.mark.django_db
class TestAddressBook:
    """Tests for Address model, CRUD and IDOR prevention using load_iran_cities."""

    def test_create_address_and_default_switching(self, provinces_and_cities):
        user = User.objects.create_user(phone_number="09125556677", password="pass")
        tehran = provinces_and_cities["tehran_prov"]
        tehran_city = provinces_and_cities["tehran_city"]

        addr1 = Address.objects.create(
            user=user,
            recipient_name="تحویل‌گیرنده ۱",
            recipient_phone="09121111111",
            province=tehran,
            city=tehran_city,
            postal_code="1234567890",
            address_line="خیابان آزادی",
            is_default=True,
        )
        assert addr1.is_default is True

        addr2 = Address.objects.create(
            user=user,
            recipient_name="تحویل‌گیرنده ۲",
            recipient_phone="09122222222",
            province=tehran,
            city=tehran_city,
            postal_code="9876543210",
            address_line="خیابان انقلاب",
            is_default=True,
        )
        addr1.refresh_from_db()
        assert addr2.is_default is True
        assert addr1.is_default is False

    def test_address_city_province_mismatch_raises(self, provinces_and_cities):
        user = User.objects.create_user(phone_number="09125556678", password="pass")
        tehran = provinces_and_cities["tehran_prov"]
        shiraz_city = provinces_and_cities["shiraz_city"]  # Shiraz belongs to Fars, not Tehran!

        addr = Address(
            user=user,
            recipient_name="تست نامعتبر",
            recipient_phone="09121111111",
            province=tehran,
            city=shiraz_city,
            postal_code="1234567890",
            address_line="نشانی",
        )
        with pytest.raises(ValidationError):
            addr.clean()

    def test_idor_prevented_on_address_operations(self, provinces_and_cities):
        """User B cannot view, update, delete, or set default User A's address."""
        user_a = User.objects.create_user(phone_number="09120000001", password="pass")
        user_b = User.objects.create_user(phone_number="09120000002", password="pass")
        tehran = provinces_and_cities["tehran_prov"]
        tehran_city = provinces_and_cities["tehran_city"]

        address_a = Address.objects.create(
            user=user_a,
            recipient_name="کاربر الف",
            recipient_phone="09121111111",
            province=tehran,
            city=tehran_city,
            postal_code="1234567890",
            address_line="خیابان اول",
        )

        client_b = Client()
        client_b.force_login(user_b)

        # Update attempt by User B
        update_resp = client_b.post(
            f"/accounts/addresses/{address_a.pk}/edit/",
            {
                "recipient_name": "هکر",
                "recipient_phone": "09122222222",
                "province": tehran.pk,
                "city": tehran_city.pk,
                "postal_code": "1234567890",
                "address_line": "خیابان هک",
            },
        )
        assert update_resp.status_code == 404
        address_a.refresh_from_db()
        assert address_a.recipient_name == "کاربر الف"

        # Delete attempt by User B
        delete_resp = client_b.post(f"/accounts/addresses/{address_a.pk}/delete/")
        assert delete_resp.status_code == 404
        assert Address.objects.filter(pk=address_a.pk).exists()

        # Set default attempt by User B
        set_default_resp = client_b.post(f"/accounts/addresses/{address_a.pk}/set-default/")
        assert set_default_resp.status_code == 404


# ==============================================================================
# 4. WHOLESALE APPLICATION & DOCUMENT SECURITY
# ==============================================================================


@pytest.mark.django_db
class TestWholesaleApplicationSecurity:
    """Tests for wholesale cooperation, image resolutions (12MP, 48MP, >50MP) and security."""

    def test_valid_wholesale_document_pdf_and_image(self):
        pdf_file = SimpleUploadedFile(
            "license.pdf", create_test_pdf(), content_type="application/pdf"
        )
        validate_wholesale_document(pdf_file)

        img_file = SimpleUploadedFile(
            "license.jpg", create_test_image("JPEG"), content_type="image/jpeg"
        )
        validate_wholesale_document(img_file)

    def test_mobile_photo_resolutions_12mp_and_48mp_accepted(self):
        """Standard 12MP (4000x3000) and 48MP (8000x6000) smartphone photos must be accepted."""
        # 12 Megapixels: 4000 x 3000 = 12,000,000 pixels
        img_12mp_bytes = create_test_image("JPEG", size=(4000, 3000))
        img_12mp = SimpleUploadedFile("12mp.jpg", img_12mp_bytes, content_type="image/jpeg")
        validate_wholesale_document(img_12mp)

        # 48 Megapixels: 8000 x 6000 = 48,000,000 pixels (below 50,000,000 limit)
        img_48mp_bytes = create_test_image("JPEG", size=(8000, 6000))
        img_48mp = SimpleUploadedFile("48mp.jpg", img_48mp_bytes, content_type="image/jpeg")
        validate_wholesale_document(img_48mp)

    def test_image_exceeding_50mp_rejected(self):
        """Images with pixel count > 50MP must be rejected."""
        # 56 Megapixels: 8000 x 7000 = 56,000,000 pixels > 50,000,000 limit
        bomb_bytes = create_test_image("JPEG", size=(8000, 7000))
        bomb_file = SimpleUploadedFile("too_large.jpg", bomb_bytes, content_type="image/jpeg")
        with pytest.raises(ValidationError, match="Decompression Bomb"):
            validate_wholesale_document(bomb_file)

    def test_file_size_exceeding_5mb_rejected(self):
        large_content = b"%PDF-" + b"0" * (MAX_FILE_SIZE_BYTES + 10)
        large_file = SimpleUploadedFile("big.pdf", large_content, content_type="application/pdf")
        with pytest.raises(ValidationError, match="حجم فایل"):
            validate_wholesale_document(large_file)

    def test_fake_extension_rejected_by_magic_bytes(self):
        """Text file disguised as .pdf must be rejected by magic bytes."""
        fake_pdf = SimpleUploadedFile(
            "fake.pdf", b"This is plain text, not a real PDF", content_type="application/pdf"
        )
        with pytest.raises(ValidationError, match="محتوای فایل"):
            validate_wholesale_document(fake_pdf)

    def test_single_pending_application_constraint(self):
        """User cannot have two applications in pending status simultaneously."""
        from django.db import IntegrityError

        user = User.objects.create_user(phone_number="09127778899", password="pass")
        pdf_file = SimpleUploadedFile(
            "doc1.pdf", create_test_pdf(), content_type="application/pdf"
        )

        WholesaleApplication.objects.create(
            user=user,
            company_name="شرکت اول",
            registration_number="12345",
            economic_code="1234567890",
            phone="02188888888",
            address="نشانی ۱",
            document=pdf_file,
            status=WholesaleApplication.Status.PENDING,
        )

        with pytest.raises(IntegrityError):
            WholesaleApplication.objects.create(
                user=user,
                company_name="شرکت دوم",
                registration_number="67890",
                economic_code="0987654321",
                phone="02188888889",
                address="نشانی ۲",
                document=pdf_file,
                status=WholesaleApplication.Status.PENDING,
            )

    def test_document_download_requires_explicit_permission(self):
        """
        Document download permission rules:
        - Owner can download.
        - Staff WITHOUT 'accounts.view_wholesaleapplication' is FORBIDDEN (403).
        - Staff WITH 'accounts.view_wholesaleapplication' is ALLOWED (200).
        - Another normal user is FORBIDDEN (403).
        """
        user_owner = User.objects.create_user(phone_number="09128889901", password="pass")
        user_other = User.objects.create_user(phone_number="09128889902", password="pass")

        # Staff without specific view permission
        staff_without_perm = User.objects.create_user(
            phone_number="09128889903", password="pass", is_staff=True
        )

        # Staff with specific view permission
        staff_with_perm = User.objects.create_user(
            phone_number="09128889904", password="pass", is_staff=True
        )
        perm = Permission.objects.get(
            codename="view_wholesaleapplication", content_type__app_label="accounts"
        )
        staff_with_perm.user_permissions.add(perm)

        pdf_file = SimpleUploadedFile(
            "test_doc.pdf", create_test_pdf(), content_type="application/pdf"
        )
        app = WholesaleApplication.objects.create(
            user=user_owner,
            company_name="پخش لوازم جانبی",
            registration_number="554433",
            economic_code="1122334455",
            phone="02177777777",
            address="تهران",
            document=pdf_file,
        )

        # 1. Other normal user -> 403
        client_other = Client()
        client_other.force_login(user_other)
        assert client_other.get(f"/accounts/wholesale/document/{app.pk}/").status_code == 403

        # 2. Staff without specific view permission -> 403
        client_staff_no_perm = Client()
        client_staff_no_perm.force_login(staff_without_perm)
        assert (
            client_staff_no_perm.get(f"/accounts/wholesale/document/{app.pk}/").status_code == 403
        )

        # 3. Staff WITH specific view permission -> 200
        client_staff_with_perm = Client()
        client_staff_with_perm.force_login(staff_with_perm)
        resp_staff = client_staff_with_perm.get(f"/accounts/wholesale/document/{app.pk}/")
        assert resp_staff.status_code == 200
        assert resp_staff["X-Content-Type-Options"] == "nosniff"

        # 4. Owner -> 200
        client_owner = Client()
        client_owner.force_login(user_owner)
        assert client_owner.get(f"/accounts/wholesale/document/{app.pk}/").status_code == 200


# ==============================================================================
# 5. WHOLESALE REVIEW SERVICE & CONCURRENCY
# ==============================================================================


@pytest.mark.django_db
class TestWholesaleService:
    """Tests for WholesaleService business logic and concurrency protection."""

    def test_approve_application_updates_user_group(self):
        applicant = User.objects.create_user(phone_number="09126667788", password="pass")
        admin_user = User.objects.create_superuser(phone_number="09126667789", password="pass")
        pdf_file = SimpleUploadedFile("app.pdf", create_test_pdf(), content_type="application/pdf")

        app = WholesaleApplication.objects.create(
            user=applicant,
            company_name="موبایل قائم",
            registration_number="123",
            economic_code="1234567890",
            phone="02166666666",
            address="نشانی",
            document=pdf_file,
        )

        WholesaleService.approve_application(
            application=app,
            target_group=CustomerGroup.WHOLESALE_1,
            reviewer=admin_user,
        )

        app.refresh_from_db()
        applicant.refresh_from_db()

        assert app.status == WholesaleApplication.Status.APPROVED
        assert app.target_group == CustomerGroup.WHOLESALE_1
        assert app.reviewed_by == admin_user
        assert applicant.customer_group == CustomerGroup.WHOLESALE_1

    def test_double_approval_or_rejection_blocked_by_status_check(self):
        """Calling approve or reject on an already approved application raises ValidationError."""
        applicant = User.objects.create_user(phone_number="09126667792", password="pass")
        admin_user = User.objects.create_superuser(phone_number="09126667793", password="pass")
        pdf_file = SimpleUploadedFile("app.pdf", create_test_pdf(), content_type="application/pdf")

        app = WholesaleApplication.objects.create(
            user=applicant,
            company_name="موبایل قائم",
            registration_number="123",
            economic_code="1234567890",
            phone="02166666666",
            address="نشانی",
            document=pdf_file,
        )

        WholesaleService.approve_application(
            application=app,
            target_group=CustomerGroup.WHOLESALE_1,
            reviewer=admin_user,
        )

        # Attempting second approval raises ValidationError
        with pytest.raises(ValidationError, match="در انتظار بررسی"):
            WholesaleService.approve_application(
                application=app,
                target_group=CustomerGroup.WHOLESALE_2,
                reviewer=admin_user,
            )

        # Attempting rejection on approved application raises ValidationError
        with pytest.raises(ValidationError, match="در انتظار بررسی"):
            WholesaleService.reject_application(
                application=app,
                reason="تست رد",
                reviewer=admin_user,
            )

    def test_existing_wholesale_partner_redirected_from_apply_view(self, client):
        """Users already in wholesale groups (wholesale_1, wholesale_2, vip) are redirected."""
        user = User.objects.create_user(
            phone_number="09128889901",
            password="pass",
            customer_group=CustomerGroup.WHOLESALE_1,
        )
        client.force_login(user)

        # GET request redirects to profile
        resp = client.get(reverse("accounts:wholesale_create"))
        assert resp.status_code == 302
        assert resp.url == reverse("accounts:profile")

        # POST request also redirects to profile
        resp_post = client.post(reverse("accounts:wholesale_create"), {"company_name": "تست"})
        assert resp_post.status_code == 302
        assert resp_post.url == reverse("accounts:profile")

    def test_profile_view_wholesale_status_display(self, client):
        """Profile view shows active badge for wholesale users and apply button for retail."""
        # Wholesale user
        wholesale_user = User.objects.create_user(
            phone_number="09128889902",
            password="pass",
            customer_group=CustomerGroup.WHOLESALE_1,
        )
        client.force_login(wholesale_user)
        resp = client.get(reverse("accounts:profile"))
        assert resp.status_code == 200
        content = resp.content.decode("utf-8")
        assert "همکار فعال" in content
        assert "حساب همکار شما فعال است" in content
        assert "ثبت درخواست همکاری عمده" not in content

        # Retail user
        retail_user = User.objects.create_user(
            phone_number="09128889903",
            password="pass",
            customer_group=CustomerGroup.RETAIL,
        )
        client.force_login(retail_user)
        resp_retail = client.get(reverse("accounts:profile"))
        assert resp_retail.status_code == 200
        content_retail = resp_retail.content.decode("utf-8")
        assert "ثبت درخواست همکاری عمده" in content_retail


# ==============================================================================
# 6. ADMIN CUSTOMER GROUP PERMISSION ENFORCEMENT
# ==============================================================================


@pytest.mark.django_db
class TestAdminPermissions:
    """Tests for permission enforcement in Django Admin."""

    def test_customer_group_readonly_without_change_customer_group_permission(self):
        """Staff without 'accounts.change_customer_group' sees customer_group as readonly."""
        rf = RequestFactory()
        staff_user = User.objects.create_user(
            phone_number="09129990001", password="pass", is_staff=True
        )
        target_user = User.objects.create_user(phone_number="09129990002", password="pass")

        admin = UserAdmin(User, None)
        request = rf.get("/admin/accounts/user/")
        request.user = staff_user

        readonly_fields = admin.get_readonly_fields(request, obj=target_user)
        assert "customer_group" in readonly_fields

    def test_customer_group_editable_with_change_customer_group_permission(self):
        """Staff with 'accounts.change_customer_group' can edit customer_group."""
        rf = RequestFactory()
        staff_user = User.objects.create_user(
            phone_number="09129990003", password="pass", is_staff=True
        )
        perm = Permission.objects.get(
            codename="change_customer_group", content_type__app_label="accounts"
        )
        staff_user.user_permissions.add(perm)

        target_user = User.objects.create_user(phone_number="09129990004", password="pass")

        admin = UserAdmin(User, None)
        request = rf.get("/admin/accounts/user/")
        request.user = staff_user

        readonly_fields = admin.get_readonly_fields(request, obj=target_user)
        assert "customer_group" not in readonly_fields

    def test_address_form_exposes_cities_by_province_json_for_cascading_filter(self, client):
        user = User.objects.create_user(phone_number="09128887766", password="pass")
        tehran = Province.objects.create(name="تهران", code="021")
        isfahan = Province.objects.create(name="اصفهان", code="031")
        City.objects.create(province=tehran, name="شهریار")
        City.objects.create(province=isfahan, name="کاشان")

        client.force_login(user)
        resp = client.get(reverse("accounts:address_create"))
        assert resp.status_code == 200
        html = resp.content.decode("utf-8")
        assert "cities-by-province-data" in html
        assert "address_form.js" in html
        assert f'"{tehran.id}"' in html
        assert "شهریار" in html
        assert "کاشان" in html

    def test_logout_flash_message_explains_saved_account_cart(self, client):
        user = User.objects.create_user(phone_number="09128887755", password="pass")
        client.force_login(user)
        resp = client.post(reverse("accounts:logout"), follow=True)
        assert resp.status_code == 200
        html = resp.content.decode("utf-8")
        assert "حساب کاربری شما تا ورود بعدی ذخیره می‌ماند" in html

    def test_address_create_and_update_reject_mismatched_city_province_server_side(
        self, client, provinces_and_cities
    ):
        user = User.objects.create_user(phone_number="09128887744", password="pass")
        tehran_prov = provinces_and_cities["tehran_prov"]
        tehran_city = provinces_and_cities["tehran_city"]
        fars_prov = provinces_and_cities["fars_prov"]
        shiraz_city = provinces_and_cities["shiraz_city"]

        client.force_login(user)

        # POST create with Tehran province + Shiraz city (belongs to Fars)
        bad_create = client.post(
            reverse("accounts:address_create"),
            {
                "recipient_name": "تست سمت سرور",
                "recipient_phone": "09123334455",
                "province": tehran_prov.id,
                "city": shiraz_city.id,
                "postal_code": "1234567890",
                "address_line": "تهران خیابان ولیعصر",
            },
        )
        assert bad_create.status_code == 200
        assert not Address.objects.filter(user=user).exists()
        assert bad_create.context["form"].errors.get("city")

        # Valid address creation first, then invalid update attempt (Fars + Tehran city)
        valid_addr = Address.objects.create(
            user=user,
            recipient_name="آدرس معتبر",
            recipient_phone="09123334455",
            province=fars_prov,
            city=shiraz_city,
            postal_code="1234567890",
            address_line="شیراز خیابان زند",
        )
        bad_update = client.post(
            reverse("accounts:address_update", kwargs={"pk": valid_addr.pk}),
            {
                "recipient_name": "آدرس معتبر",
                "recipient_phone": "09123334455",
                "province": fars_prov.id,
                "city": tehran_city.id,
                "postal_code": "1234567890",
                "address_line": "تغییر نامعتبر",
            },
        )
        assert bad_update.status_code == 200
        assert bad_update.context["form"].errors.get("city")
        valid_addr.refresh_from_db()
        assert valid_addr.city_id == shiraz_city.id


@pytest.mark.django_db
class TestPhase4AccountsFixes:
    def test_login_rate_limiter_normalizes_persian_and_latin_digits(self):
        User.objects.create_user(phone_number="09125551122", password="ValidPassword123!")
        c = Client(REMOTE_ADDR="192.168.10.20")
        # 3 failed attempts with Latin digits + 2 with Persian digits = 5 total (limit=5)
        for _ in range(3):
            res = c.post(
                reverse("accounts:login"),
                {"phone_number": "09125551122", "password": "wrong"},
            )
            assert res.status_code == 200
        for _ in range(2):
            res = c.post(
                reverse("accounts:login"),
                {"phone_number": "۰۹۱۲۵۵۵۱۱۲۲", "password": "wrong"},
            )
            assert res.status_code == 200

        # 6th attempt (either digit style) must trigger 429 rate limit
        blocked = c.post(
            reverse("accounts:login"),
            {"phone_number": "۰۹۱۲۵۵۵۱۱۲۲", "password": "ValidPassword123!"},
        )
        assert blocked.status_code == 429

    def test_address_create_honors_safe_next_redirect_and_blocks_external(
        self, client, provinces_and_cities
    ):
        user = User.objects.create_user(phone_number="09125553344", password="ValidPassword123!")
        client.force_login(user)
        prov = provinces_and_cities["tehran_prov"]
        city = provinces_and_cities["tehran_city"]

        get_res = client.get(reverse("accounts:address_create") + "?next=/orders/checkout/")
        assert get_res.status_code == 200
        html = get_res.content.decode("utf-8")
        assert 'name="next" value="/orders/checkout/"' in html
        assert 'href="/orders/checkout/"' in html

        post_res = client.post(
            reverse("accounts:address_create") + "?next=/orders/checkout/",
            {
                "recipient_name": "کاربر آزمایش",
                "recipient_phone": "09125553344",
                "province": prov.id,
                "city": city.id,
                "postal_code": "1234567890",
                "address_line": "تهران، خیابان آزادی، پلاک ۱",
                "next": "/orders/checkout/",
            },
        )
        assert post_res.status_code == 302
        assert post_res.url == "/orders/checkout/"

        # External ?next= must be ignored (open redirect prevention)
        ext_res = client.post(
            reverse("accounts:address_create"),
            {
                "recipient_name": "کاربر آزمایش ۲",
                "recipient_phone": "09125553344",
                "province": prov.id,
                "city": city.id,
                "postal_code": "1234567890",
                "address_line": "تهران، خیابان آزادی، پلاک ۲",
                "next": "https://evil.example.com/",
            },
        )
        assert ext_res.status_code == 302
        assert ext_res.url == reverse("accounts:address_list")

    def test_password_change_updates_password_and_keeps_session(self, client):
        user = User.objects.create_user(
            phone_number="09125556677",
            password="OldPassword123!",
            first_name="مریم",
            last_name="نوری",
        )
        client.force_login(user)

        url = reverse("accounts:password_change")
        res_get = client.get(url)
        assert res_get.status_code == 200
        assert "تغییر رمز عبور" in res_get.content.decode("utf-8")

        res_post = client.post(
            url,
            {
                "old_password": "OldPassword123!",
                "new_password1": "NewStrongPass456!",
                "new_password2": "NewStrongPass456!",
            },
        )
        assert res_post.status_code == 302
        assert res_post.url == reverse("accounts:profile")

        user.refresh_from_db()
        assert user.check_password("NewStrongPass456!")
        # Session remains authenticated after password change
        profile_res = client.get(reverse("accounts:profile"))
        assert profile_res.status_code == 200
        assert profile_res.context["user"].is_authenticated

    def test_wholesale_pending_date_renders_shamsi_in_profile_and_form(
        self, client, settings, tmp_path
    ):
        from apps.core.templatetags.core_tags import shamsi_date

        settings.PRIVATE_MEDIA_ROOT = tmp_path
        user = User.objects.create_user(
            phone_number="09125558899",
            password="ValidPassword123!",
            first_name="امیر",
            last_name="راد",
        )
        app = WholesaleApplication.objects.create(
            user=user,
            company_name="بوتیک شب‌شه",
            registration_number="123456",
            economic_code="1010101010",
            phone="02144445555",
            address="تهران",
            document=SimpleUploadedFile(
                "doc.pdf", create_test_pdf(), content_type="application/pdf"
            ),
        )
        client.force_login(user)

        expected_shamsi = shamsi_date(app.created_at)
        gregorian_date = app.created_at.strftime("%Y/%m/%d")
        profile_html = client.get(reverse("accounts:profile")).content.decode("utf-8")
        form_html = client.get(reverse("accounts:wholesale_create")).content.decode("utf-8")
        assert expected_shamsi in profile_html
        assert expected_shamsi in form_html
        assert gregorian_date not in profile_html
        assert gregorian_date not in form_html
