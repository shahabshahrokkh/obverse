"""
Management command to rebuild search_text for all products.

Usage:
    python manage.py rebuild_search_text
"""

from django.core.management.base import BaseCommand

from apps.products.services import rebuild_search_text_for_all


class Command(BaseCommand):
    help = "بازسازی فیلد search_text برای تمام محصولات"

    def handle(self, *args, **options):
        self.stdout.write("شروع بازسازی search_text...")
        updated = rebuild_search_text_for_all()
        self.stdout.write(self.style.SUCCESS(f"بازسازی کامل شد — {updated} محصول به‌روزرسانی شد."))
