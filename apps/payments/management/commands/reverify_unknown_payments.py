"""
Management command: reverify_unknown_payments.

Finds payments with status=unknown or stalled status=verifying (> 5 minutes),
and re-verifies them with ZarinPal API.

Idempotent: safe to run multiple times, via cron or scheduler.
"""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db.models import Q
from django.utils import timezone

from apps.payments.models import Payment, PaymentStatus
from apps.payments.services import PaymentService


class Command(BaseCommand):
    help = "بررسی مجدد وضعیت تراکنش‌های نامعلوم و بلاتکلیف در درگاه پرداخت"

    def handle(self, *args, **options):
        now = timezone.now()
        stalled_time = now - timedelta(minutes=5)

        # Unknown payments OR verifying payments stalled for > 5 minutes
        unknown_qs = (
            Payment.objects.filter(
                Q(status=PaymentStatus.UNKNOWN)
                | (Q(status=PaymentStatus.VERIFYING) & Q(verify_started_at__lte=stalled_time))
            )
            .exclude(authority__isnull=True)
            .exclude(authority="")
        )

        total = unknown_qs.count()
        if total == 0:
            self.stdout.write(self.style.SUCCESS("هیچ تراکنش نامعلومی یافت نشد."))
            return

        self.stdout.write(f"تعداد {total} تراکنش جهت بررسی مجدد یافت شد.")

        verified_count = 0
        failed_count = 0
        still_unknown_count = 0

        for payment in unknown_qs.iterator():
            self.stdout.write(
                f"در حال بررسی پرداخت #{payment.pk} (سفارش {payment.order.order_number})..."
            )
            result = PaymentService.reverify_payment(payment)

            if result.is_success:
                verified_count += 1
                self.stdout.write(
                    self.style.SUCCESS(
                        f"  ✓ پرداخت #{payment.pk} با موفقیت تأیید شد (Ref ID: {result.ref_id})."
                    )
                )
            elif result.status == PaymentStatus.FAILED:
                failed_count += 1
                self.stdout.write(
                    self.style.WARNING(f"  ✕ پرداخت #{payment.pk} ناموفق بود: {result.message}")
                )
            else:
                still_unknown_count += 1
                self.stdout.write(f"  – وضعیت پرداخت #{payment.pk} همچنان نامعلوم باقی ماند.")

        self.stdout.write(
            self.style.SUCCESS(
                f"نتیجه بررسی: {verified_count} تأیید شد، "
                f"{failed_count} ناموفق، {still_unknown_count} همچنان نامعلوم."
            )
        )
