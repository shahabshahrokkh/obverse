"""
Management command: expire_unpaid_orders.

Finds orders with status=pending_payment whose reserved_until has passed,
and expires them one by one (releases stock, marks as expired).

Idempotent: safe to run multiple times, via cron, or concurrently.
"""

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.orders.models import Order, OrderStatus
from apps.orders.services import OrderService


class Command(BaseCommand):
    help = "انقضای سفارش‌های پرداخت‌نشده و آزادسازی موجودی رزروشده"

    def handle(self, *args, **options):
        now = timezone.now()
        expired_qs = Order.objects.filter(
            status=OrderStatus.PENDING_PAYMENT,
            reserved_until__lte=now,
        )

        total = expired_qs.count()
        if total == 0:
            self.stdout.write(self.style.SUCCESS("هیچ سفارش منقضی‌ای یافت نشد."))
            return

        self.stdout.write(f"یافت شد: {total} سفارش منقضی‌شده.")

        expired_count = 0
        skipped_count = 0

        for order in expired_qs.iterator():
            result = OrderService.expire_order(order)
            if result:
                expired_count += 1
                self.stdout.write(f"  ✓ سفارش {order.order_number} منقضی شد.")
            else:
                skipped_count += 1
                self.stdout.write(f"  – سفارش {order.order_number} قبلاً پردازش شده بود.")

        self.stdout.write(
            self.style.SUCCESS(f"نتیجه: {expired_count} منقضی شد، {skipped_count} رد شد.")
        )
