"""
Management command to seed the 5 initial OBVERSE lookbook slides, collaborations,
seasons, clothing categories, 12 products, Color × Size variants, and hotspots.

Usage:
    python manage.py seed_obverse_looks
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.products.models import (
    BrandCollab,
    Category,
    Look,
    LookHotspot,
    Product,
    ProductVariant,
    Season,
)

LOOKS_DATA = [
    {
        "order": 1,
        "slug": "asker-koda-aw26",
        "collab_name": "آسکر × کُدا",
        "collab_en": "Asker × KODA",
        "collab_slug": "asker-koda",
        "season": "AW26",
        "image_url": (
            "https://images.higgs.ai/?default=1&output=webp&url=https%3A%2F%2Fd8j0ntlcm91z4.cloudfront.net"
            "%2Fuser_38xzZboKViGWJOttwIXH07lWA1P%2Fhf_20261115_045212_ac4848bb-f365-4841-af88-2aeed5407ae1.png"
            "&w=1400&q=85"
        ),
        "box": (0.298, 0.196, 0.727, 0.822),
        "items": [
            {
                "code": "AK 07",
                "title": "ترنچ‌کت فنی AK 07",
                "slug": "ak-07-tech-trench",
                "category_slug": "outerwear",
                "price_toman": 12_400_000,
                "usd_price": 1240,
                "x": 0.44,
                "y": 0.38,
                "side": LookHotspot.TagSide.LEFT,
                "z": 2.6,
                "swatches": [
                    {"name": "ذغالی", "code": "#1d1d1d"},
                    {"name": "خاکی تیره", "code": "#4a4c48"},
                    {"name": "برنز مات", "code": "#6b5d4a"},
                ],
                "description": (
                    "ترنچ‌کت اورسایز ضدطوفان با پارچه ریپ‌استاپ مات، بندهای ماژولار، "
                    "آستین‌های ارگونومیک و یقه جمع‌شونده."
                ),
                "composition": "۱۰۰٪ نایلون ریپ‌استاپ سه‌لایه ضدآب با پوشش DWR",
                "fit_care": "قواره آزاد (Oversized). شست‌وشو با آب سرد، بدون خشک‌کن.",
            },
            {
                "code": "AK 07",
                "title": "بوت بنددار AK 07",
                "slug": "ak-07-strap-boot",
                "category_slug": "footwear",
                "price_toman": 5_600_000,
                "usd_price": 560,
                "x": 0.64,
                "y": 0.80,
                "side": LookHotspot.TagSide.RIGHT,
                "z": 3.4,
                "swatches": [
                    {"name": "مشکی", "code": "#141414"},
                    {"name": "خاکستری", "code": "#5a5a5a"},
                ],
                "description": (
                    "بوت ساق‌بلند چرمی-تکنیکال با زیره Vibram ضدلغزش و سگک‌های قفل سریع."
                ),
                "composition": "چرم طبیعی مات و کوردورا، زیره ترموپلاستیک مقاوم",
                "fit_care": "قواره استاندارد. تمیز کردن با دستمال مرطوب.",
            },
        ],
    },
    {
        "order": 2,
        "slug": "vesper-rune-ss27",
        "collab_name": "وسپر × رون",
        "collab_en": "Vesper × RUNE",
        "collab_slug": "vesper-rune",
        "season": "SS27",
        "image_url": (
            "https://images.higgs.ai/?default=1&output=webp&url=https%3A%2F%2Fd8j0ntlcm91z4.cloudfront.net"
            "%2Fuser_38xzZboKViGWJOttwIXH07lWA1P%2Fhf_20261115_045214_3657bb3f-99c0-4369-998c-8b5197604f41.png"
            "&w=1400&q=85"
        ),
        "box": (0.308, 0.134, 0.702, 0.882),
        "items": [
            {
                "code": "VR 03",
                "title": "پارکای پددار VR 03",
                "slug": "vr-03-padded-parka",
                "category_slug": "outerwear",
                "price_toman": 9_800_000,
                "usd_price": 980,
                "x": 0.47,
                "y": 0.27,
                "side": LookHotspot.TagSide.LEFT,
                "z": 2.6,
                "swatches": [
                    {"name": "طوسی سنگی", "code": "#596068"},
                    {"name": "مشکی", "code": "#1a1a1a"},
                ],
                "description": (
                    "پارکای عایق سبک با لایه میانی تنفس‌پذیر، جیب‌های مخفی سینه و زیپ دوطرفه ضدآب."
                ),
                "composition": "پلی‌آمید مات با عایق الیاف بازیافتی سبک",
                "fit_care": "قواره ریلکس. شست‌وشوی ملایم ۳۰ درجه.",
            },
            {
                "code": "VR 03",
                "title": "شلوار کارگو VR 03",
                "slug": "vr-03-cargo-trouser",
                "category_slug": "trousers",
                "price_toman": 3_400_000,
                "usd_price": 340,
                "x": 0.60,
                "y": 0.62,
                "side": LookHotspot.TagSide.RIGHT,
                "z": 2.8,
                "swatches": [
                    {"name": "مشکی", "code": "#151515"},
                    {"name": "ذغالی", "code": "#383838"},
                ],
                "description": ("شلوار کارگو کشسان با جیب‌های سه‌بعدی بغل و تنظیم‌کننده مچ پا."),
                "composition": "۹۲٪ نایلون کشسان، ۸٪ الاستان",
                "fit_care": "قواره آزاد در ران، جمع‌شونده در مچ.",
            },
            {
                "code": "VR 03",
                "title": "کتانی رانینگ VR 03",
                "slug": "vr-03-track-runner",
                "category_slug": "footwear",
                "price_toman": 2_900_000,
                "usd_price": 290,
                "x": 0.43,
                "y": 0.85,
                "side": LookHotspot.TagSide.LEFT,
                "z": 3.4,
                "swatches": [
                    {"name": "مشکی", "code": "#121212"},
                ],
                "description": ("کتانی فنی روزمره با رویه مش تنفس‌پذیر و زیره فوم دوچگالی."),
                "composition": "مش مهندسی‌شده و زیره EVA فشرده",
                "fit_care": "قواره استاندارد.",
            },
        ],
    },
    {
        "order": 3,
        "slug": "morrow-tekton-aw26",
        "collab_name": "مورو × تکتون",
        "collab_en": "Morrow × TEKTON",
        "collab_slug": "morrow-tekton",
        "season": "AW26",
        "image_url": (
            "https://images.higgs.ai/?default=1&output=webp&url=https%3A%2F%2Fd8j0ntlcm91z4.cloudfront.net"
            "%2Fuser_38xzZboKViGWJOttwIXH07lWA1P%2Fhf_20261115_045216_ac1176b8-e8d4-468d-88be-328498028c08.png"
            "&w=1400&q=85"
        ),
        "box": (0.329, 0.118, 0.652, 0.908),
        "items": [
            {
                "code": "MT 11",
                "title": "سرهمی کاربردی MT 11",
                "slug": "mt-11-utility-jumpsuit",
                "category_slug": "jumpsuits",
                "price_toman": 11_200_000,
                "usd_price": 1120,
                "x": 0.48,
                "y": 0.29,
                "side": LookHotspot.TagSide.LEFT,
                "z": 2.5,
                "swatches": [
                    {"name": "زیتونی تیره", "code": "#2b2f26"},
                    {"name": "مشکی", "code": "#161616"},
                ],
                "description": (
                    "سرهمی صنعتی-فنی با هارنس کمری یکپارچه، زانوهای تقویت‌شده و جیب‌های ابزار."
                ),
                "composition": "تویل کتان-نایلون سنگین مقاوم در برابر سایش",
                "fit_care": "قواره راسته و آزاد. خشکشویی یا شست‌وشوی سرد.",
            },
            {
                "code": "MT 11",
                "title": "بوت صحرایی MT 11",
                "slug": "mt-11-field-boot",
                "category_slug": "footwear",
                "price_toman": 4_800_000,
                "usd_price": 480,
                "x": 0.56,
                "y": 0.89,
                "side": LookHotspot.TagSide.RIGHT,
                "z": 3.4,
                "swatches": [
                    {"name": "مشکی", "code": "#131313"},
                ],
                "description": ("بوت صحرایی مقاوم با بندکشی سرعتی و محافظ پنجه لاستیکی."),
                "composition": "چرم نوبوک ضدآب و زیره لاستیکی عاج‌دار",
                "fit_care": "قواره استاندارد.",
            },
        ],
    },
    {
        "order": 4,
        "slug": "lumen-aiso-ss27",
        "collab_name": "لومن × آیسو",
        "collab_en": "Lumen × AISO",
        "collab_slug": "lumen-aiso",
        "season": "SS27",
        "image_url": (
            "https://images.higgs.ai/?default=1&output=webp&url=https%3A%2F%2Fd8j0ntlcm91z4.cloudfront.net"
            "%2Fuser_38xzZboKViGWJOttwIXH07lWA1P%2Fhf_20261115_045217_f3be0027-62dd-4889-af3e-fc1181d1458f.png"
            "&w=1400&q=85"
        ),
        "box": (0.335, 0.107, 0.680, 0.907),
        "items": [
            {
                "code": "LA 05",
                "title": "پالتوی لایه‌دار LA 05",
                "slug": "la-05-layered-coat",
                "category_slug": "outerwear",
                "price_toman": 14_600_000,
                "usd_price": 1460,
                "x": 0.44,
                "y": 0.33,
                "side": LookHotspot.TagSide.LEFT,
                "z": 2.5,
                "swatches": [
                    {"name": "استخوانی", "code": "#e3dfd7"},
                    {"name": "گچی", "code": "#efefef"},
                ],
                "description": ("کت بلند لایه‌دار با برش معماری، یقه نامتقارن و درزهای حرارتی."),
                "composition": "گاباردین فنی سه‌لایه با بافت نرم",
                "fit_care": "قواره آزاد و بلند. خشکشویی توصیه می‌شود.",
            },
            {
                "code": "LA 05",
                "title": "شلوار واید LA 05",
                "slug": "la-05-wide-trouser",
                "category_slug": "trousers",
                "price_toman": 3_800_000,
                "usd_price": 380,
                "x": 0.57,
                "y": 0.70,
                "side": LookHotspot.TagSide.RIGHT,
                "z": 2.8,
                "swatches": [
                    {"name": "گچی", "code": "#e9e7e2"},
                ],
                "description": ("شلوار دمپاگشاد مینیمال با پیلی عمودی و کمرکش پنهان."),
                "composition": "ویسکوز-نایلون سبک با ریزش طبیعی",
                "fit_care": "قواره واید لگ. اتو با بخار ملایم.",
            },
            {
                "code": "LA 05",
                "title": "بوت ابری LA 05",
                "slug": "la-05-cloud-boot",
                "category_slug": "footwear",
                "price_toman": 4_200_000,
                "usd_price": 420,
                "x": 0.49,
                "y": 0.90,
                "side": LookHotspot.TagSide.LEFT,
                "z": 3.4,
                "swatches": [
                    {"name": "کرمی", "code": "#dfd9ce"},
                ],
                "description": ("بوت حجم‌دار مینیمال با زیره یک‌تکه نرم و وزن بسیار سبک."),
                "composition": "متریال وگان مات و زیره فوم سبک",
                "fit_care": "قواره استاندارد.",
            },
        ],
    },
    {
        "order": 5,
        "slug": "nord-hale-aw26",
        "collab_name": "نورد × هیل",
        "collab_en": "Nord × HALE",
        "collab_slug": "nord-hale",
        "season": "AW26",
        "image_url": (
            "https://images.higgs.ai/?default=1&output=webp&url=https%3A%2F%2Fd8j0ntlcm91z4.cloudfront.net"
            "%2Fuser_38xzZboKViGWJOttwIXH07lWA1P%2Fhf_20261115_045219_ae6b1137-5e4b-4005-9c88-c7b2f22908b6.png"
            "&w=1400&q=85"
        ),
        "box": (0.294, 0.181, 0.708, 0.871),
        "items": [
            {
                "code": "NH 09",
                "title": "شنل ضدباد کلاهدار NH 09",
                "slug": "nh-09-shell-cape",
                "category_slug": "outerwear",
                "price_toman": 13_400_000,
                "usd_price": 1340,
                "x": 0.46,
                "y": 0.36,
                "side": LookHotspot.TagSide.LEFT,
                "z": 2.5,
                "swatches": [
                    {"name": "سرمه‌ای عمیق", "code": "#1b2436"},
                    {"name": "مشکی", "code": "#141414"},
                ],
                "description": (
                    "شنل شِل ضدباران با کلاه نقاب‌دار، درزهای آب‌بندی‌شده و دسترسی سریع از بغل."
                ),
                "composition": "ممبران تنفس‌پذیر سه‌لایه ۱۰۰٪ ضدآب",
                "fit_care": "قواره ریلکس پنل‌دار.",
            },
            {
                "code": "NH 09",
                "title": "شلوار پیلی‌دار واید NH 09",
                "slug": "nh-09-pleat-trouser",
                "category_slug": "trousers",
                "price_toman": 4_600_000,
                "usd_price": 460,
                "x": 0.58,
                "y": 0.68,
                "side": LookHotspot.TagSide.RIGHT,
                "z": 2.8,
                "swatches": [
                    {"name": "مشکی", "code": "#141414"},
                ],
                "description": ("شلوار واید دوپیلی با پارچه تکنیکال ضدچروک و کمربند قفل‌مغناطیسی."),
                "composition": "پشم و پلی‌آمید فنی ضدچروک",
                "fit_care": "قواره گشاد، قد کامل.",
            },
        ],
    },
]

SIZES = ["S", "M", "L", "XL"]

SIZE_GUIDE_BY_CATEGORY = {
    "outerwear": (
        "S: عرض ۵۴ · قد ۶۸ / M: عرض ۵۷ · قد ۷۱ / L: عرض ۶۰ · قد ۷۴ / XL: عرض ۶۳ · قد ۷۷ سانتی‌متر"
    ),
    "trousers": (
        "S: کمر ۷۶ · قد ۱۰۲ / M: کمر ۸۰ · قد ۱۰۴ / L: کمر ۸۴ · قد ۱۰۶ / "
        "XL: کمر ۸۸ · قد ۱۰۸ سانتی‌متر"
    ),
    "footwear": "S: معادل ۳۹–۴۰ / M: معادل ۴۱–۴۲ / L: معادل ۴۳ / XL: معادل ۴۴–۴۵ (استاندارد EU)",
    "jumpsuits": (
        "S: قد کامل ۱۵۰ · سینه ۵۲ / M: قد ۱۵۴ · سینه ۵۵ / L: قد ۱۵۸ · سینه ۵۸ / "
        "XL: قد ۱۶۲ · سینه ۶۱ سانتی‌متر"
    ),
}


class Command(BaseCommand):
    help = "بارگذاری ۵ لوک و ۱۲ محصول اولیه OBVERSE Lookbook در دیتابیس"

    @transaction.atomic
    def handle(self, *args, **options):
        categories = {
            "outerwear": Category.objects.get_or_create(
                slug="outerwear",
                defaults={"name": "بیرون‌پوش و کاپشن", "display_order": 1},
            )[0],
            "trousers": Category.objects.get_or_create(
                slug="trousers",
                defaults={"name": "شلوار", "display_order": 2},
            )[0],
            "footwear": Category.objects.get_or_create(
                slug="footwear",
                defaults={"name": "کفش و بوت", "display_order": 3},
            )[0],
            "jumpsuits": Category.objects.get_or_create(
                slug="jumpsuits",
                defaults={"name": "سرهمی", "display_order": 4},
            )[0],
        }

        seasons = {
            "AW26": Season.objects.get_or_create(
                code="AW26",
                defaults={"name": "پاییز و زمستان ۲۶", "slug": "aw26", "display_order": 1},
            )[0],
            "SS27": Season.objects.get_or_create(
                code="SS27",
                defaults={"name": "بهار و تابستان ۲۷", "slug": "ss27", "display_order": 2},
            )[0],
        }

        looks_created = 0
        products_created = 0

        for look_data in LOOKS_DATA:
            collab, _ = BrandCollab.objects.update_or_create(
                slug=look_data["collab_slug"],
                defaults={
                    "name": look_data["collab_name"],
                    "name_en": look_data["collab_en"],
                    "wordmark": look_data["collab_en"].upper(),
                    "display_order": look_data["order"],
                    "is_active": True,
                },
            )
            season = seasons[look_data["season"]]
            x0, y0, x1, y1 = look_data["box"]

            look, created_look = Look.objects.update_or_create(
                slug=look_data["slug"],
                defaults={
                    "collab": collab,
                    "season": season,
                    "title": look_data["collab_en"],
                    "image_url": look_data["image_url"],
                    "box_x0": x0,
                    "box_y0": y0,
                    "box_x1": x1,
                    "box_y1": y1,
                    "display_order": look_data["order"],
                    "is_active": True,
                },
            )
            if created_look:
                looks_created += 1

            for idx, item in enumerate(look_data["items"], start=1):
                product, created_prod = Product.objects.update_or_create(
                    slug=item["slug"],
                    defaults={
                        "category": categories[item["category_slug"]],
                        "brand_collab": collab,
                        "season": season,
                        "code": item["code"],
                        "title": item["title"],
                        "base_retail_price": item["price_toman"],
                        "description": item["description"],
                        "composition": item["composition"],
                        "fit_care": item["fit_care"],
                        "size_guide": item.get(
                            "size_guide",
                            SIZE_GUIDE_BY_CATEGORY.get(
                                item["category_slug"],
                                "S: عرض ۵۴ / M: عرض ۵۷ / L: عرض ۶۰ / XL: عرض ۶۳ سانتی‌متر",
                            ),
                        ),
                        "specs": {
                            "swatches": item["swatches"],
                            "usd_reference": item["usd_price"],
                        },
                        "is_active": True,
                        "is_published": True,
                    },
                )
                if created_prod:
                    products_created += 1

                # Create Color × Size variants for all swatches
                for sw_idx, sw in enumerate(item["swatches"]):
                    for sz in SIZES:
                        sku = f"{item['slug'].upper()}-{sw_idx + 1}-{sz}"
                        is_default = sw_idx == 0 and sz == "M"
                        ProductVariant.objects.update_or_create(
                            sku=sku,
                            defaults={
                                "product": product,
                                "color_name": sw["name"],
                                "color_code": sw["code"],
                                "size": sz,
                                "name": f"{sw['name']} — {sz}",
                                "stock": 12,
                                "is_default": is_default,
                                "is_active": True,
                            },
                        )

                # Remove any dummy placeholder variant if present
                ProductVariant.objects.filter(
                    product=product,
                    sku=f"P{product.pk}-DEFAULT",
                    stock=0,
                ).delete()

                LookHotspot.objects.update_or_create(
                    look=look,
                    product=product,
                    defaults={
                        "x": item["x"],
                        "y": item["y"],
                        "preferred_side": item["side"],
                        "crop_zoom": item["z"],
                        "display_order": idx,
                    },
                )

        self.stdout.write(
            self.style.SUCCESS(
                f"OBVERSE seed کامل شد — {looks_created} لوک جدید "
                f"و {products_created} محصول جدید ثبت شد."
            )
        )
