"""
Core validators for Iranian data formats.

All validators normalize Persian/Arabic digits to Latin before validation.
"""

import re

from django.core.exceptions import ValidationError

from .text import normalize_digits


def validate_iran_phone_number(value: str) -> None:
    """
    Validate Iranian mobile number: must match ^09\\d{9}$.
    Accepts Persian/Arabic digits and normalizes them first.
    """
    normalized = normalize_digits(str(value))
    if not re.match(r"^09\d{9}$", normalized):
        raise ValidationError(
            "شماره موبایل باید ۱۱ رقم و با ۰۹ شروع شود.",
            code="invalid_phone",
        )


def validate_iran_postal_code(value: str) -> None:
    """
    Validate Iranian postal code:
    - Exactly 10 digits
    - First digit 1-9
    - Not all digits the same
    Accepts Persian/Arabic digits.
    """
    normalized = normalize_digits(str(value))
    if not re.match(r"^\d{10}$", normalized):
        raise ValidationError(
            "کد پستی باید دقیقاً ۱۰ رقم باشد.",
            code="invalid_postal_code",
        )
    if normalized[0] == "0":
        raise ValidationError(
            "رقم اول کد پستی نمی‌تواند صفر باشد.",
            code="invalid_postal_code_first_digit",
        )
    if len(set(normalized)) == 1:
        raise ValidationError(
            "کد پستی نمی‌تواند همه ارقام یکسان باشد.",
            code="invalid_postal_code_all_same",
        )
