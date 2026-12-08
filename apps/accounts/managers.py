"""
Custom UserManager for phone-number-based authentication.

Handles normalization, validation, and creation of users and superusers.
"""

from django.contrib.auth.models import BaseUserManager
from django.core.exceptions import ValidationError

from apps.core.text import normalize_digits
from apps.core.validators import validate_iran_phone_number


class UserManager(BaseUserManager):
    """Manager for User model with phone_number as the identifier."""

    def _normalize_phone(self, phone_number: str) -> str:
        """Normalize and validate phone number."""
        if not phone_number:
            raise ValueError("شماره موبایل الزامی است.")
        phone_number = normalize_digits(phone_number.strip())
        try:
            validate_iran_phone_number(phone_number)
        except ValidationError as e:
            raise ValueError(str(e.message)) from e
        return phone_number

    def create_user(self, phone_number, password=None, **extra_fields):
        """Create and return a regular user."""
        phone_number = self._normalize_phone(phone_number)
        email = extra_fields.pop("email", "")
        if email:
            email = self.normalize_email(email)

        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)

        user = self.model(phone_number=phone_number, email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, phone_number, password=None, **extra_fields):
        """Create and return a superuser."""
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("سوپریوزر باید is_staff=True داشته باشد.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("سوپریوزر باید is_superuser=True داشته باشد.")

        if not password:
            raise ValueError("سوپریوزر باید رمز عبور داشته باشد.")

        phone_number = self._normalize_phone(phone_number)

        return self.create_user(phone_number, password, **extra_fields)
