"""
Accounts models for Mojanebi.

Includes:
- User (Custom User with phone_number as USERNAME_FIELD)
- CustomerGroupConfig (D9: Minimum order amount per customer group)
- Address (User address book with Iranian mobile/postal code validation)
- WholesaleApplication (B2B cooperation request with private document storage)
"""

import re

from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models, transaction

from apps.core.files import private_storage, validate_wholesale_document, wholesale_doc_upload_to
from apps.core.models import TimeStampedModel
from apps.core.text import normalize_digits
from apps.core.validators import validate_iran_phone_number, validate_iran_postal_code

from .managers import UserManager


class CustomerGroup(models.TextChoices):
    """Customer group levels (D2). Stored as TextChoices, not a separate table."""

    RETAIL = "retail", "خرده"
    WHOLESALE_1 = "wholesale_1", "عمده سطح ۱"
    WHOLESALE_2 = "wholesale_2", "عمده سطح ۲"
    VIP = "vip", "ویژه"


class CustomerGroupConfig(TimeStampedModel):
    """
    Configuration for customer groups (D9).
    Stores rules such as minimum order amount per group.
    """

    group = models.CharField(
        "گروه مشتری",
        max_length=20,
        unique=True,
        choices=CustomerGroup.choices,
    )
    min_order_amount = models.PositiveBigIntegerField(
        "حداقل مبلغ سفارش (تومان)",
        default=0,
        help_text="حداقل مبلغ کل سبد خرید برای ثبت سفارش (۰ به معنی بدون محدودیت)",
    )
    description = models.CharField("توضیحات", max_length=255, blank=True)

    class Meta:
        verbose_name = "تنظیمات گروه مشتری"
        verbose_name_plural = "تنظیمات گروه‌های مشتریان"

    def __str__(self):
        return f"{self.get_group_display()} - حداقل سفارش: {self.min_order_amount:,} تومان"


class User(AbstractUser):
    """
    Custom user model.

    - username field removed; phone_number is the USERNAME_FIELD.
    - Email is optional.
    - customer_group is directly on User (D2).
    """

    username = None

    phone_number = models.CharField(
        "شماره موبایل",
        max_length=11,
        unique=True,
        validators=[validate_iran_phone_number],
        help_text="شماره موبایل ایران (مثال: ۰۹۱۲۱۲۳۴۵۶۷)",
        error_messages={
            "unique": "کاربری با این شماره موبایل قبلاً ثبت‌نام کرده است.",
        },
    )

    email = models.EmailField("ایمیل", blank=True, default="")

    customer_group = models.CharField(
        "گروه مشتری",
        max_length=20,
        choices=CustomerGroup.choices,
        default=CustomerGroup.RETAIL,
    )

    USERNAME_FIELD = "phone_number"
    REQUIRED_FIELDS = ["first_name", "last_name"]

    objects = UserManager()

    class Meta:
        verbose_name = "کاربر"
        verbose_name_plural = "کاربران"
        permissions = [
            ("change_customer_group", "تغییر گروه مشتری"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(phone_number__regex=r"^09\d{9}$"),
                name="accounts_user_valid_phone",
            ),
        ]

    def __str__(self):
        return self.phone_number

    def clean(self):
        """Normalize phone number digits and validate."""
        super().clean()
        if self.phone_number:
            self.phone_number = normalize_digits(self.phone_number)
            validate_iran_phone_number(self.phone_number)
        if self.email:
            self.email = self.__class__.objects.normalize_email(self.email)


class Address(TimeStampedModel):
    """
    User address book entry.
    All address records are scoped to a specific user to prevent IDOR.
    """

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="addresses",
        verbose_name="کاربر",
    )
    recipient_name = models.CharField("نام تحویل‌گیرنده", max_length=150)
    recipient_phone = models.CharField(
        "شماره موبایل تحویل‌گیرنده",
        max_length=11,
        validators=[validate_iran_phone_number],
    )
    province = models.ForeignKey(
        "shipping.Province",
        on_delete=models.PROTECT,
        related_name="addresses",
        verbose_name="استان",
    )
    city = models.ForeignKey(
        "shipping.City",
        on_delete=models.PROTECT,
        related_name="addresses",
        verbose_name="شهر",
    )
    postal_code = models.CharField(
        "کد پستی",
        max_length=10,
        validators=[validate_iran_postal_code],
    )
    address_line = models.TextField("نشانی دقیق پستی")
    is_default = models.BooleanField("آدرس پیش‌فرض", default=False)

    class Meta:
        verbose_name = "آدرس"
        verbose_name_plural = "آدرس‌ها"
        ordering = ["-is_default", "-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(recipient_phone__regex=r"^09\d{9}$"),
                name="accounts_address_valid_phone",
            ),
            models.CheckConstraint(
                condition=models.Q(postal_code__regex=r"^\d{10}$"),
                name="accounts_address_valid_postal_code",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "is_default"]),
        ]

    def __str__(self):
        return f"{self.recipient_name} - {self.province.name}، {self.city.name}"

    def clean(self):
        """Normalize digits and validate that city belongs to province."""
        super().clean()
        if self.recipient_phone:
            self.recipient_phone = normalize_digits(self.recipient_phone)
            validate_iran_phone_number(self.recipient_phone)
        if self.postal_code:
            self.postal_code = normalize_digits(self.postal_code)
            validate_iran_postal_code(self.postal_code)

        if hasattr(self, "province") and hasattr(self, "city"):
            if self.city.province_id != self.province_id:
                raise ValidationError(
                    {"city": "شهر انتخاب‌شده متعلق به این استان نیست."},
                    code="city_province_mismatch",
                )

    def save(self, *args, **kwargs):
        """When marked as default, unset default on other addresses of this user."""
        self.clean()
        with transaction.atomic():
            if self.is_default and self.user_id:
                Address.objects.filter(user_id=self.user_id, is_default=True).exclude(
                    pk=self.pk
                ).update(is_default=False)
            super().save(*args, **kwargs)


class WholesaleApplication(TimeStampedModel):
    """
    B2B wholesale partnership application.
    Documents are stored securely in private storage (D11).
    """

    class Status(models.TextChoices):
        PENDING = "pending", "در انتظار بررسی"
        APPROVED = "approved", "تأیید شده"
        REJECTED = "rejected", "رد شده"

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="wholesale_applications",
        verbose_name="کاربر",
    )
    company_name = models.CharField("نام فروشگاه یا شرکت", max_length=200)
    registration_number = models.CharField(
        "شماره ثبت / پروانه کسب",
        max_length=50,
        help_text="فقط ارقام مجاز است",
    )
    economic_code = models.CharField(
        "شناسه ملی / کد اقتصادی",
        max_length=50,
        help_text="حداقل ۱۰ رقم",
    )
    phone = models.CharField("تلفن ثابت فروشگاه", max_length=20)
    email = models.EmailField("ایمیل سازمانی", blank=True, default="")
    address = models.TextField("نشانی فروشگاه یا انبار")
    document = models.FileField(
        "مدرک یا جواز کسب",
        upload_to=wholesale_doc_upload_to,
        storage=private_storage,
        validators=[validate_wholesale_document],
        help_text="حداکثر ۵ مگابایت (PDF، JPG یا PNG)",
    )
    status = models.CharField(
        "وضعیت",
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    target_group = models.CharField(
        "سطح عمده تخصیص‌یافته",
        max_length=20,
        choices=[
            (CustomerGroup.WHOLESALE_1, "عمده سطح ۱"),
            (CustomerGroup.WHOLESALE_2, "عمده سطح ۲"),
            (CustomerGroup.VIP, "ویژه"),
        ],
        blank=True,
    )
    reviewed_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_applications",
        verbose_name="بررسی‌شده توسط",
    )
    reviewed_at = models.DateTimeField("زمان بررسی", null=True, blank=True)
    rejection_reason = models.TextField("دلیل رد درخواست", blank=True)

    class Meta:
        verbose_name = "درخواست همکاری عمده"
        verbose_name_plural = "درخواست‌های همکاری عمده"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user"],
                condition=models.Q(status="pending"),
                name="unique_pending_wholesale_app",
            ),
        ]
        indexes = [
            models.Index(fields=["status", "created_at"]),
        ]

    def __str__(self):
        return f"{self.company_name} ({self.user.phone_number}) - {self.get_status_display()}"

    def clean(self):
        """Validate registration number and economic code format."""
        super().clean()
        if self.registration_number:
            self.registration_number = normalize_digits(self.registration_number)
            if not re.match(r"^\d+$", self.registration_number):
                raise ValidationError(
                    {"registration_number": "شماره ثبت باید فقط شامل ارقام باشد."},
                    code="invalid_registration_number",
                )

        if self.economic_code:
            self.economic_code = normalize_digits(self.economic_code)
            if not re.match(r"^\d{10,}$", self.economic_code):
                raise ValidationError(
                    {"economic_code": "شناسه ملی / کد اقتصادی باید حداقل ۱۰ رقم باشد."},
                    code="invalid_economic_code",
                )
