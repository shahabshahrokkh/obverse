"""
Forms for authentication, address management, and wholesale applications.
"""

from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.forms import PasswordChangeForm
from django.core.exceptions import ValidationError

from apps.core.files import validate_wholesale_document
from apps.core.text import normalize_digits
from apps.core.validators import validate_iran_phone_number, validate_iran_postal_code
from apps.shipping.models import City, Province

from .models import Address, User, WholesaleApplication


class UserRegistrationForm(forms.ModelForm):
    """User registration form with Iranian mobile and password confirmation."""

    password = forms.CharField(
        label="رمز عبور",
        widget=forms.PasswordInput(attrs={"dir": "ltr"}),
        min_length=8,
    )
    password_confirm = forms.CharField(
        label="تکرار رمز عبور",
        widget=forms.PasswordInput(attrs={"dir": "ltr"}),
    )

    class Meta:
        model = User
        fields = ["phone_number", "first_name", "last_name", "email"]
        widgets = {
            "phone_number": forms.TextInput(attrs={"dir": "ltr", "placeholder": "۰۹۱۲۱۲۳۴۵۶۷"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["first_name"].required = True
        self.fields["first_name"].error_messages["required"] = "لطفاً نام خود را وارد کنید."
        self.fields["last_name"].required = True
        self.fields["last_name"].error_messages["required"] = "لطفاً نام خانوادگی خود را وارد کنید."

    def clean_first_name(self):
        first_name = (self.cleaned_data.get("first_name") or "").strip()
        if not first_name:
            raise ValidationError("لطفاً نام خود را وارد کنید.", code="required")
        return first_name

    def clean_last_name(self):
        last_name = (self.cleaned_data.get("last_name") or "").strip()
        if not last_name:
            raise ValidationError("لطفاً نام خانوادگی خود را وارد کنید.", code="required")
        return last_name

    def clean_phone_number(self):
        phone = normalize_digits(self.cleaned_data.get("phone_number", ""))
        validate_iran_phone_number(phone)
        if User.objects.filter(phone_number=phone).exists():
            raise ValidationError(
                "کاربری با این شماره موبایل قبلاً ثبت‌نام کرده است.",
                code="phone_taken",
            )
        return phone

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get("password")
        password_confirm = cleaned_data.get("password_confirm")
        if password and password_confirm and password != password_confirm:
            self.add_error(
                "password_confirm",
                "تکرار رمز عبور با رمز عبور وارد شده همخوانی ندارد.",
            )
        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password"])
        if commit:
            user.save()
        return user


class UserLoginForm(forms.Form):
    """User login form with phone_number and password."""

    phone_number = forms.CharField(
        label="شماره موبایل",
        widget=forms.TextInput(attrs={"dir": "ltr", "placeholder": "۰۹۱۲۱۲۳۴۵۶۷"}),
    )
    password = forms.CharField(
        label="رمز عبور",
        widget=forms.PasswordInput(attrs={"dir": "ltr"}),
    )

    def clean_phone_number(self):
        phone = normalize_digits(self.cleaned_data.get("phone_number", ""))
        validate_iran_phone_number(phone)
        return phone

    def clean(self):
        cleaned_data = super().clean()
        phone = cleaned_data.get("phone_number")
        password = cleaned_data.get("password")

        if phone and password:
            user = authenticate(username=phone, password=password)
            if user is None:
                raise ValidationError(
                    "شماره موبایل یا رمز عبور اشتباه است.",
                    code="invalid_credentials",
                )
            if not user.is_active:
                raise ValidationError(
                    "حساب کاربری شما غیرفعال است.",
                    code="inactive_user",
                )
            cleaned_data["user"] = user

        return cleaned_data


class AddressForm(forms.ModelForm):
    """Form for creating and editing user delivery addresses."""

    class Meta:
        model = Address
        fields = [
            "recipient_name",
            "recipient_phone",
            "province",
            "city",
            "postal_code",
            "address_line",
            "is_default",
        ]
        widgets = {
            "recipient_phone": forms.TextInput(attrs={"dir": "ltr"}),
            "postal_code": forms.TextInput(attrs={"dir": "ltr"}),
            "address_line": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["province"].queryset = Province.objects.filter(is_active=True)
        if "province" in self.data:
            try:
                province_id = int(self.data.get("province"))
                self.fields["city"].queryset = City.objects.filter(
                    province_id=province_id, is_active=True
                )
            except (ValueError, TypeError):
                self.fields["city"].queryset = City.objects.none()
        elif self.instance.pk and self.instance.province_id:
            self.fields["city"].queryset = City.objects.filter(
                province_id=self.instance.province_id, is_active=True
            )

    def clean_recipient_phone(self):
        phone = normalize_digits(self.cleaned_data.get("recipient_phone", ""))
        validate_iran_phone_number(phone)
        return phone

    def clean_postal_code(self):
        postal_code = normalize_digits(self.cleaned_data.get("postal_code", ""))
        validate_iran_postal_code(postal_code)
        return postal_code

    def clean(self):
        cleaned_data = super().clean()
        province = cleaned_data.get("province")
        city = cleaned_data.get("city")
        if province and city and city.province_id != province.id:
            self.add_error("city", "شهر انتخاب‌شده متعلق به استان انتخاب‌شده نیست.")
        return cleaned_data


class WholesaleApplicationForm(forms.ModelForm):
    """Form for submitting a B2B wholesale partnership request."""

    class Meta:
        model = WholesaleApplication
        fields = [
            "company_name",
            "registration_number",
            "economic_code",
            "phone",
            "email",
            "address",
            "document",
        ]
        widgets = {
            "registration_number": forms.TextInput(attrs={"dir": "ltr"}),
            "economic_code": forms.TextInput(attrs={"dir": "ltr"}),
            "phone": forms.TextInput(attrs={"dir": "ltr"}),
            "email": forms.EmailInput(attrs={"dir": "ltr"}),
            "address": forms.Textarea(attrs={"rows": 3}),
        }

    def clean_registration_number(self):
        return normalize_digits(self.cleaned_data.get("registration_number", ""))

    def clean_economic_code(self):
        return normalize_digits(self.cleaned_data.get("economic_code", ""))

    def clean_document(self):
        doc = self.cleaned_data.get("document")
        if doc:
            validate_wholesale_document(doc)
        return doc


class UserPasswordChangeForm(PasswordChangeForm):
    """Persian-labeled password change form for authenticated users."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["old_password"].label = "رمز عبور فعلی"
        self.fields["old_password"].widget.attrs.update(
            {"dir": "ltr", "autocomplete": "current-password"}
        )
        self.fields["new_password1"].label = "رمز عبور جدید"
        self.fields["new_password1"].widget.attrs.update(
            {"dir": "ltr", "autocomplete": "new-password"}
        )
        self.fields["new_password2"].label = "تکرار رمز عبور جدید"
        self.fields["new_password2"].widget.attrs.update(
            {"dir": "ltr", "autocomplete": "new-password"}
        )
