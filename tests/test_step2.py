"""
Initial tests for Step 2 (Infrastructure).

Tests:
1. get_user_model() returns accounts.User
2. Create user with valid phone number
3. Create superuser
4. Invalid phone number is rejected
5. Duplicate phone number is rejected
6. Non-interactive createsuperuser works
7. Homepage returns 200
"""

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

User = get_user_model()


class TestUserModel:
    """Tests for custom User model (D1/D2)."""

    def test_user_model_is_accounts_user(self):
        """get_user_model() should return accounts.User."""
        assert User.__name__ == "User"
        assert User._meta.app_label == "accounts"
        assert User._meta.label == "accounts.User"

    @pytest.mark.django_db
    def test_create_user_with_phone(self):
        """Can create a regular user with a valid phone number."""
        user = User.objects.create_user(
            phone_number="09121234567",
            password="securepass123",
            first_name="تست",
            last_name="کاربر",
        )
        assert user.phone_number == "09121234567"
        assert user.check_password("securepass123")
        assert user.is_active is True
        assert user.is_staff is False
        assert user.is_superuser is False
        assert user.customer_group == "retail"

    @pytest.mark.django_db
    def test_create_user_normalizes_persian_digits(self):
        """Persian/Arabic digits in phone number are normalized to Latin."""
        user = User.objects.create_user(
            phone_number="۰۹۱۲۱۲۳۴۵۶۷",
            password="securepass123",
        )
        assert user.phone_number == "09121234567"

    @pytest.mark.django_db
    def test_create_superuser(self):
        """Can create a superuser with is_staff and is_superuser True."""
        user = User.objects.create_superuser(
            phone_number="09351234567",
            password="superpass123",
            first_name="ادمین",
            last_name="سایت",
        )
        assert user.is_staff is True
        assert user.is_superuser is True
        assert user.check_password("superpass123")

    @pytest.mark.django_db
    def test_create_superuser_without_password_raises(self):
        """Superuser without password should raise ValueError."""
        with pytest.raises(ValueError, match="رمز عبور"):
            User.objects.create_superuser(
                phone_number="09351234568",
                password="",
            )

    @pytest.mark.django_db
    def test_create_user_invalid_phone_raises(self):
        """Invalid phone number should raise ValueError."""
        with pytest.raises(ValueError):
            User.objects.create_user(
                phone_number="1234",
                password="securepass123",
            )

    @pytest.mark.django_db
    def test_create_user_no_phone_raises(self):
        """Empty phone number should raise ValueError."""
        with pytest.raises(ValueError, match="الزامی"):
            User.objects.create_user(
                phone_number="",
                password="securepass123",
            )

    @pytest.mark.django_db
    def test_duplicate_phone_raises(self):
        """Duplicate phone number should raise IntegrityError."""
        from django.db import IntegrityError

        User.objects.create_user(phone_number="09121234567", password="pass1")
        with pytest.raises(IntegrityError):
            User.objects.create_user(phone_number="09121234567", password="pass2")

    @pytest.mark.django_db
    def test_user_str(self):
        """User string representation is the phone number."""
        user = User.objects.create_user(phone_number="09121234567", password="pass")
        assert str(user) == "09121234567"

    @pytest.mark.django_db
    def test_default_customer_group_is_retail(self):
        """New users default to retail group (D2)."""
        user = User.objects.create_user(phone_number="09121234567", password="pass")
        assert user.customer_group == "retail"

    @pytest.mark.django_db
    def test_email_is_optional(self):
        """User can be created without email."""
        user = User.objects.create_user(phone_number="09121234567", password="pass")
        assert user.email == ""

    @pytest.mark.django_db
    def test_email_is_normalized(self):
        """Email domain is lowercased."""
        user = User.objects.create_user(
            phone_number="09121234567",
            password="pass",
            email="User@EXAMPLE.COM",
        )
        assert user.email == "User@example.com"

    @pytest.mark.django_db
    def test_db_check_constraint_rejects_invalid_phone_directly(self):
        """Database CheckConstraint rejects invalid phone numbers when bypassing manager/clean."""
        from django.db import IntegrityError

        # bulk_create does NOT call manager.create_user() or model.clean()
        invalid_user = User(
            phone_number="0912",  # violates regex ^09\d{9}$
            password="somepassword",
        )
        with pytest.raises(IntegrityError):
            User.objects.bulk_create([invalid_user])

    @pytest.mark.django_db
    def test_permission_change_customer_group_exists_and_assignable(self):
        """Custom permission 'change_customer_group' exists and functions correctly (D2)."""
        from django.contrib.auth.models import Permission

        perm = Permission.objects.filter(
            codename="change_customer_group",
            content_type__app_label="accounts",
        ).first()
        assert perm is not None
        assert perm.name == "تغییر گروه مشتری"

        user = User.objects.create_user(phone_number="09121234567", password="pass")
        assert not user.has_perm("accounts.change_customer_group")

        user.user_permissions.add(perm)
        # Refresh user from DB to clear cached perms
        refreshed_user = User.objects.get(pk=user.pk)
        assert refreshed_user.has_perm("accounts.change_customer_group")


class TestHomepage:
    """Test that the homepage is accessible."""

    @pytest.mark.django_db
    def test_homepage_returns_200(self):
        """Homepage should return HTTP 200."""
        client = Client()
        response = client.get("/")
        assert response.status_code == 200
