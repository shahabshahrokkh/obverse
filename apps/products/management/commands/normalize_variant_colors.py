"""
Idempotent management command to normalize duplicate color_name values on existing
ProductVariant rows (e.g. "ذغالی (Carbon)" -> "ذغالی", "مشکی (Black)" -> "مشکی")
and clean internal keys ("swatches", "usd_reference") if needed.

Usage:
    python manage.py normalize_variant_colors --dry-run
    python manage.py normalize_variant_colors
"""

import re

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.products.models import ProductVariant

CANONICAL_COLOR_MAP = {
    "ذغالی (Carbon)": "ذغالی",
    "مشکی (Black)": "مشکی",
    "طوسی سنگی (Slate)": "طوسی سنگی",
    "زیتونی تیره (Olive Black)": "زیتونی تیره",
    "استخوانی (Bone)": "استخوانی",
    "سفید گچی": "گچی",
    "گچی (Chalk)": "گچی",
    "کرمی (Cream)": "کرمی",
    "سرمه‌ای عمیق (Deep Navy)": "سرمه‌ای عمیق",
}

_PAREN_LATIN_RE = re.compile(r"\s*\([A-Za-z0-9\s\-/]+\)\s*$")


def normalize_color_label(color_name: str) -> str:
    raw = (color_name or "").strip()
    if not raw:
        return raw
    if raw in CANONICAL_COLOR_MAP:
        return CANONICAL_COLOR_MAP[raw]
    return _PAREN_LATIN_RE.sub("", raw).strip() or raw


class Command(BaseCommand):
    help = "یکسان‌سازی نام رنگ‌های تکراری در واریانت‌های محصولات (Idempotent با پشتیبانی dry-run)"

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="فقط نمایش تغییرات پیشنهادی بدون اعمال در دیتابیس",
        )

    def handle(self, *args, **options):
        dry_run = bool(options["dry_run"])
        updated_count = 0
        skipped_collisions = 0

        with transaction.atomic():
            variants = ProductVariant.objects.select_related("product").order_by("id")
            for variant in variants:
                normalized = normalize_color_label(variant.color_name)
                if not normalized or normalized == variant.color_name:
                    continue

                # Guard against UniqueConstraint(product, color_name, size) collisions
                collision_exists = (
                    ProductVariant.objects.filter(
                        product_id=variant.product_id,
                        color_name=normalized,
                        size=variant.size,
                    )
                    .exclude(pk=variant.pk)
                    .exists()
                )
                if collision_exists:
                    skipped_collisions += 1
                    self.stdout.write(
                        self.style.WARNING(
                            f"[SKIP collision] variant={variant.pk} "
                            f"{variant.color_name!r} -> {normalized!r} "
                            f"(size={variant.size!r})"
                        )
                    )
                    continue

                self.stdout.write(
                    f"{'[DRY-RUN] ' if dry_run else ''}variant={variant.pk} "
                    f"({variant.sku}): {variant.color_name!r} -> {normalized!r}"
                )
                if not dry_run:
                    variant.color_name = normalized
                    variant.name = f"{normalized} / {variant.size}" if variant.size else normalized
                    variant.save(update_fields=["color_name", "name", "updated_at"])
                updated_count += 1

            if dry_run:
                transaction.set_rollback(True)

        mode = "DRY-RUN" if dry_run else "APPLIED"
        self.stdout.write(
            self.style.SUCCESS(
                f"[{mode}] بررسی کامل شد — {updated_count} واریانت به‌روزرسانی، "
                f"{skipped_collisions} تداخل رد شد."
            )
        )
