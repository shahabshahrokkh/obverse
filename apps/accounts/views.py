"""
Views for authentication, user profile, address book, and wholesale requests.
All views enforce strict access controls and IDOR prevention.
"""

from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404, HttpResponse, HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View
from django.views.generic import CreateView, DeleteView, ListView, TemplateView, UpdateView

from apps.core.files import get_document_mime_type
from apps.core.ratelimit import RateLimiter
from apps.core.text import normalize_digits

from .forms import AddressForm, UserLoginForm, UserPasswordChangeForm, UserRegistrationForm
from .models import CustomerGroup, WholesaleApplication


def _get_safe_next_url(request) -> str:
    """Validate ?next= or POST next against allowed host/scheme to prevent open redirects."""
    candidate = request.GET.get("next") or request.POST.get("next") or ""
    if candidate and url_has_allowed_host_and_scheme(
        candidate,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return candidate
    return ""


class RegisterView(View):
    """User registration view with IP-based rate limiting."""

    template_name = "accounts/register.html"

    def get(self, request):
        if request.user.is_authenticated:
            return redirect("accounts:profile")
        form = UserRegistrationForm()
        return render(
            request,
            self.template_name,
            {"form": form, "next_url": _get_safe_next_url(request)},
        )

    def post(self, request):
        if request.user.is_authenticated:
            return redirect("accounts:profile")

        next_url = _get_safe_next_url(request)

        # Rate limiting on registration (per IP)
        rl_result = RateLimiter.check_register_rate_limit(request)
        if not rl_result.allowed:
            messages.error(
                request,
                f"تعداد تلاش‌های ثبت‌نام از این آی‌پی بیش از حد مجاز است. "
                f"لطفاً {rl_result.retry_after // 60} دقیقه دیگر امتحان کنید.",
            )
            return render(
                request,
                self.template_name,
                {"form": UserRegistrationForm(request.POST), "next_url": next_url},
                status=429,
            )

        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, f"خوش آمدید، {user.first_name}!")
            if next_url:
                return redirect(next_url)
            return redirect("accounts:profile")

        return render(request, self.template_name, {"form": form, "next_url": next_url})


class LoginView(View):
    """User login view with IP and phone-based rate limiting."""

    template_name = "accounts/login.html"

    def get(self, request):
        if request.user.is_authenticated:
            return redirect("accounts:profile")
        form = UserLoginForm()
        return render(
            request,
            self.template_name,
            {"form": form, "next_url": _get_safe_next_url(request)},
        )

    def post(self, request):
        if request.user.is_authenticated:
            return redirect("accounts:profile")

        next_url = _get_safe_next_url(request)
        phone_number = normalize_digits(request.POST.get("phone_number", "").strip())

        # Rate limiting on login (both IP and phone)
        rl_result = RateLimiter.check_login_rate_limits(request, phone_number)
        if not rl_result.allowed:
            messages.error(
                request,
                f"تعداد تلاش‌های ناموفق ورود بیش از حد مجاز است. "
                f"دسترسی شما موقتاً به مدت {rl_result.retry_after // 60} دقیقه محدود شد.",
            )
            return render(
                request,
                self.template_name,
                {"form": UserLoginForm(request.POST), "next_url": next_url},
                status=429,
            )

        form = UserLoginForm(request.POST)
        if form.is_valid():
            user = form.cleaned_data["user"]
            login(request, user)
            # User requirement: Successful login does NOT reset the IP counter!
            messages.success(request, f"خوش آمدید، {user.first_name}!")
            if next_url:
                return redirect(next_url)
            return redirect("accounts:profile")

        return render(request, self.template_name, {"form": form, "next_url": next_url})


class LogoutView(View):
    """User logout view — strictly POST only to prevent CSRF logout attacks."""

    def post(self, request):
        logout(request)
        messages.info(
            request,
            "شما با موفقیت خارج شدید. اقلام سبد خرید حساب کاربری شما تا ورود بعدی ذخیره می‌ماند.",
        )
        return redirect("home")

    def get(self, request):
        return HttpResponseNotAllowed(["POST"], "خروج از حساب فقط با متد POST مجاز است.")


class PasswordChangeView(LoginRequiredMixin, View):
    """Allow authenticated users to change their password without dropping their session."""

    template_name = "accounts/password_change.html"

    def get(self, request):
        form = UserPasswordChangeForm(request.user)
        return render(request, self.template_name, {"form": form})

    def post(self, request):
        form = UserPasswordChangeForm(request.user, request.POST)
        if form.is_valid():
            user = form.save()
            update_session_auth_hash(request, user)
            messages.success(request, "رمز عبور شما با موفقیت تغییر یافت.")
            return redirect("accounts:profile")
        return render(request, self.template_name, {"form": form})


class ProfileView(LoginRequiredMixin, TemplateView):
    """User dashboard and profile overview."""

    template_name = "accounts/profile.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        context["user"] = user
        context["addresses"] = user.addresses.select_related("province", "city")
        context["latest_wholesale_app"] = user.wholesale_applications.first()
        return context


# ==================== Address Management (IDOR Protected) ====================


class AddressListView(LoginRequiredMixin, ListView):
    """List addresses belonging strictly to request.user."""

    template_name = "accounts/address_list.html"
    context_object_name = "addresses"

    def get_queryset(self):
        return self.request.user.addresses.select_related("province", "city")


class _AddressProvinceCityMixin:
    """Provide active cities grouped by province ID and safe ?next= redirect handling."""

    def get_context_data(self, **kwargs):
        from apps.shipping.models import City

        context = super().get_context_data(**kwargs)
        grouped: dict[str, list[dict[str, object]]] = {}
        for city in City.objects.filter(is_active=True, province__is_active=True).order_by("name"):
            grouped.setdefault(str(city.province_id), []).append(
                {"id": city.id, "name": city.name}
            )
        context["cities_by_province"] = grouped
        context["next_url"] = _get_safe_next_url(self.request)
        return context

    def get_success_url(self):
        next_url = _get_safe_next_url(self.request)
        if next_url:
            return next_url
        return str(super().get_success_url())


class AddressCreateView(_AddressProvinceCityMixin, LoginRequiredMixin, CreateView):
    """Add a new address for request.user."""

    form_class = AddressForm
    template_name = "accounts/address_form.html"
    success_url = reverse_lazy("accounts:address_list")

    def form_valid(self, form):
        form.instance.user = self.request.user
        messages.success(self.request, "آدرس جدید با موفقیت ثبت شد.")
        return super().form_valid(form)


class AddressUpdateView(_AddressProvinceCityMixin, LoginRequiredMixin, UpdateView):
    """Edit an address strictly belonging to request.user (IDOR protected)."""

    form_class = AddressForm
    template_name = "accounts/address_form.html"
    success_url = reverse_lazy("accounts:address_list")

    def get_queryset(self):
        # IDOR prevention: only query user's own addresses
        return self.request.user.addresses.all()

    def form_valid(self, form):
        messages.success(self.request, "آدرس با موفقیت بروزرسانی شد.")
        return super().form_valid(form)


class AddressDeleteView(LoginRequiredMixin, DeleteView):
    """Delete an address strictly belonging to request.user (IDOR protected)."""

    template_name = "accounts/address_confirm_delete.html"
    success_url = reverse_lazy("accounts:address_list")

    def get_queryset(self):
        # IDOR prevention
        return self.request.user.addresses.all()

    def form_valid(self, form):
        messages.info(self.request, "آدرس با موفقیت حذف شد.")
        return super().form_valid(form)


class AddressSetDefaultView(LoginRequiredMixin, View):
    """Set an address as default for request.user."""

    def post(self, request, pk):
        address = get_object_or_404(request.user.addresses.all(), pk=pk)
        address.is_default = True
        address.save()
        messages.success(request, f"آدرس «{address.recipient_name}» به عنوان پیش‌فرض انتخاب شد.")
        return redirect("accounts:address_list")


# ==================== Wholesale Applications & Private Documents ====================


class WholesaleApplicationCreateView(LoginRequiredMixin, View):
    """Submit B2B wholesale cooperation request."""

    template_name = "accounts/wholesale_form.html"

    def get(self, request):
        from .forms import WholesaleApplicationForm

        # Disallow existing wholesale partners from applying again
        if request.user.customer_group != CustomerGroup.RETAIL:
            group_name = request.user.get_customer_group_display()
            messages.info(
                request,
                f"حساب کاربری شما در حال حاضر به عنوان همکار ({group_name}) فعال است.",
            )
            return redirect("accounts:profile")

        pending_app = request.user.wholesale_applications.filter(
            status=WholesaleApplication.Status.PENDING
        ).first()
        if pending_app:
            return render(
                request,
                self.template_name,
                {"pending_app": pending_app},
            )

        form = WholesaleApplicationForm()
        return render(request, self.template_name, {"form": form})

    def post(self, request):
        from .forms import WholesaleApplicationForm

        # Disallow existing wholesale partners from applying again
        if request.user.customer_group != CustomerGroup.RETAIL:
            group_name = request.user.get_customer_group_display()
            messages.info(
                request,
                f"حساب کاربری شما در حال حاضر به عنوان همکار ({group_name}) فعال است.",
            )
            return redirect("accounts:profile")

        # Disallow duplicate pending applications
        if request.user.wholesale_applications.filter(
            status=WholesaleApplication.Status.PENDING
        ).exists():
            messages.error(request, "شما در حال حاضر یک درخواست در انتظار بررسی دارید.")
            return redirect("accounts:wholesale_create")

        form = WholesaleApplicationForm(request.POST, request.FILES)
        if form.is_valid():
            app = form.save(commit=False)
            app.user = request.user
            app.save()
            messages.success(
                request,
                "درخواست همکاری عمده شما با موفقیت ثبت شد و در صف بررسی قرار گرفت.",
            )
            return redirect("accounts:profile")

        return render(request, self.template_name, {"form": form})


class PrivateDocumentDownloadView(LoginRequiredMixin, View):
    """
    Secure download view for private wholesale application documents (D11).

    Enforces strict access control:
    - Staff members (or users with accounts.view_wholesaleapplication) can view any document.
    - Normal users can ONLY view their own documents (IDOR protected).
    - Unauthenticated requests are rejected by LoginRequiredMixin.
    - Serves with strict security headers:
      - Content-Disposition: attachment; filename="document.<ext>"
      - X-Content-Type-Options: nosniff
      - Validated Content-Type
    """

    def get(self, request, pk):
        app = get_object_or_404(WholesaleApplication, pk=pk)

        # Access check: Owner or reviewer with explicit permission (not merely is_staff)
        is_owner = app.user_id == request.user.id
        has_permission = request.user.has_perm("accounts.view_wholesaleapplication")

        if not (is_owner or has_permission):
            raise PermissionDenied("شما دسترسی مشاهده این مدرک را ندارید.")

        if not app.document:
            raise Http404("مدرکی برای این درخواست یافت نشد.")

        if getattr(settings, "USE_S3_STORAGE", False):
            storage = app.document.storage
            if not storage.exists(app.document.name):
                raise Http404("فایل مدرک در سرور یافت نشد.")

            suffix = Path(app.document.name).suffix.lower()
            mime_type = get_document_mime_type(app.document.name)
            filename = f"wholesale_doc_{app.id}{suffix}"
            if hasattr(storage, "generate_signed_url"):
                signed_url = storage.generate_signed_url(
                    app.document.name,
                    filename=filename,
                    mime_type=mime_type,
                )
            else:
                signed_url = storage.url(app.document.name)

            response = redirect(signed_url)
            response["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
            response["Pragma"] = "no-cache"
            response["X-Content-Type-Options"] = "nosniff"
            return response

        file_path = Path(settings.PRIVATE_MEDIA_ROOT) / app.document.name
        if not file_path.exists():
            raise Http404("فایل مدرک در سرور یافت نشد.")

        # Read first bytes for MIME type validation
        with open(file_path, "rb") as f:
            header = f.read(16)

        mime_type = get_document_mime_type(file_path.name, header=header)
        filename = f"wholesale_doc_{app.id}{file_path.suffix.lower()}"

        # Production X-Accel-Redirect support if configured
        if getattr(settings, "USE_X_ACCEL_REDIRECT", False):
            response = HttpResponse()
            response["X-Accel-Redirect"] = f"/internal_media_private/{app.document.name}"
            response["Content-Type"] = mime_type
            response["Content-Disposition"] = f'attachment; filename="{filename}"'
            response["X-Content-Type-Options"] = "nosniff"
            return response

        # Standard secure FileResponse for dev/test
        response = FileResponse(open(file_path, "rb"), content_type=mime_type)
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        response["X-Content-Type-Options"] = "nosniff"
        return response
