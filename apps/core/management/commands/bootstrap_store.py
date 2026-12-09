"""
Idempotent startup bootstrap command for zero-Shell free-tier deployments.

Populates initial data ONLY when missing:
- Iranian provinces & cities (if Province table is empty)
- Default ShippingMethod (if ShippingMethod table is empty)
- Initial 5 OBVERSE/SHABSHAH Lookbook slides (if AUTO_SEED_LOOKBOOK=True and Look is empty)
- Initial superuser (if DJANGO_SUPERUSER_PHONE & DJANGO_SUPERUSER_PASSWORD env vars are set)
"""

import os

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand

from apps.products.models import Look
from apps.shipping.models import Province, ShippingMethod


class Command(BaseCommand):
    help = "راه‌اندازی خودکار داده‌های اولیه فروشگاه در استارتاپ (Idempotent)"

    def handle(self, *args, **options):
        if not Province.objects.exists():
            self.stdout.write("بارگذاری استان‌ها و شهرهای ایران...")
            call_command("load_iran_cities")

        if not ShippingMethod.objects.exists():
            ShippingMethod.objects.create(
                code="post_express",
                name="پست پیشتاز",
                cost=250_000,
                delivery_min_days=1,
                delivery_max_days=3,
                free_over_amount=5_000_000,
                is_active=True,
                display_order=1,
            )
            self.stdout.write("روش ارسال پیش‌فرض ثبت شد.")

        auto_seed = os.environ.get("AUTO_SEED_LOOKBOOK", "False").strip().lower() in (
            "1",
            "true",
            "yes",
        )
        if auto_seed and not Look.objects.exists():
            self.stdout.write("بارگذاری ۵ لوک اولیه...")
            call_command("seed_obverse_looks")

        su_phone = os.environ.get("DJANGO_SUPERUSER_PHONE", "").strip()
        su_pass = os.environ.get("DJANGO_SUPERUSER_PASSWORD", "").strip()
        if su_phone and su_pass:
            User = get_user_model()
            if not User.objects.filter(phone_number=su_phone).exists():
                User.objects.create_superuser(
                    phone_number=su_phone,
                    password=su_pass,
                    first_name="مدیر",
                    last_name="فروشگاه",
                )
                self.stdout.write(self.style.SUCCESS(f"سوپریوزر {su_phone} ساخته شد."))

        self.stdout.write(self.style.SUCCESS("bootstrap_store کامل شد."))
