"""
Management command to load 31 official Iranian provinces and their major cities.
Usage:
    python manage.py load_iran_cities
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.shipping.models import City, Province

# 31 Provinces of Iran with standard codes and key cities
IRAN_PROVINCES_DATA = [
    {
        "name": "تهران",
        "code": "021",
        "cities": ["تهران", "ری", "شمیرانات", "اسلامشهر", "ورامین", "شهریار", "قدس"],
    },
    {
        "name": "اصفهان",
        "code": "031",
        "cities": ["اصفهان", "کاشان", "نجف‌آباد", "شاهین‌شهر", "شهرضا", "خمینی‌شهر"],
    },
    {"name": "فارس", "code": "071", "cities": ["شیراز", "مرودشت", "کازرون", "جهرم", "فسا", "لار"]},
    {
        "name": "خراسان رضوی",
        "code": "051",
        "cities": ["مشهد", "نیشابور", "سبزوار", "تربت حیدریه", "قوچان"],
    },
    {
        "name": "آذربایجان شرقی",
        "code": "041",
        "cities": ["تبریز", "مراغه", "مرند", "میانه", "اهر"],
    },
    {
        "name": "مازندران",
        "code": "011",
        "cities": ["ساری", "بابل", "آمل", "قائم‌شهر", "بابلسر", "چالوس"],
    },
    {"name": "خوزستان", "code": "061", "cities": ["اهواز", "آبادان", "خرمشهر", "دزفول", "ماهشهر"]},
    {"name": "گیلان", "code": "013", "cities": ["رشت", "بندر انزلی", "لاهیجان", "لنگرود", "فومن"]},
    {
        "name": "آذربایجان غربی",
        "code": "044",
        "cities": ["ارومیه", "خوی", "بوکان", "مهاباد", "سلماس"],
    },
    {"name": "کرمان", "code": "034", "cities": ["کرمان", "سیرجان", "رفسنجان", "جیرفت", "بم"]},
    {"name": "البرز", "code": "026", "cities": ["کرج", "فردیس", "هشتگرد", "نظرآباد", "طالقان"]},
    {"name": "قم", "code": "025", "cities": ["قم", "جعفریه", "کهک"]},
    {"name": "یزد", "code": "035", "cities": ["یزد", "میبد", "اردکان", "بافق", "مهریز"]},
    {
        "name": "همدان",
        "code": "081",
        "cities": ["همدان", "ملایر", "نهاوند", "تویسرکان", "کبودرآهنگ"],
    },
    {
        "name": "کرمانشاه",
        "code": "083",
        "cities": ["کرمانشاه", "اسلام‌آباد غرب", "کنگاور", "جوانرود"],
    },
    {"name": "مرکزی", "code": "086", "cities": ["اراک", "ساوه", "خمین", "محلات", "دلیجان"]},
    {"name": "قزوین", "code": "028", "cities": ["قزوین", "الوند", "تاکستان", "بویین‌زهرا"]},
    {"name": "هرمزگان", "code": "076", "cities": ["بندرعباس", "قشم", "کیش", "میناب", "بندر لنگه"]},
    {
        "name": "سیستان و بلوچستان",
        "code": "054",
        "cities": ["زاهدان", "چابهار", "زابل", "ایرانشهر", "سراوان"],
    },
    {"name": "بوشهر", "code": "077", "cities": ["بوشهر", "برازجان", "گناوه", "کنگان", "عسلویه"]},
    {
        "name": "لرستان",
        "code": "066",
        "cities": ["خرم‌آباد", "بروجرد", "دورود", "الیگودرز", "کوهدشت"],
    },
    {"name": "کردستان", "code": "087", "cities": ["سنندج", "سقز", "مریوان", "بانه", "قروه"]},
    {
        "name": "گلستان",
        "code": "017",
        "cities": ["گرگان", "گنبد کاووس", "علی‌آباد کتول", "بندر ترکمن"],
    },
    {"name": "سمنان", "code": "023", "cities": ["سمنان", "شاهرود", "دامغان", "گرمسار", "مهدی‌شهر"]},
    {"name": "زنجان", "code": "024", "cities": ["زنجان", "ابهر", "خرمدره", "قیدار"]},
    {"name": "اردبیل", "code": "045", "cities": ["اردبیل", "پارس‌آباد", "مشگین‌شهر", "خلخال"]},
    {
        "name": "چهارمحال و بختیاری",
        "code": "038",
        "cities": ["شهرکرد", "بروجن", "لردگان", "فارسان"],
    },
    {"name": "کهگیلویه و بویراحمد", "code": "074", "cities": ["یاسوج", "دوگنبدان", "دهدشت"]},
    {"name": "خراسان جنوبی", "code": "056", "cities": ["بیرجند", "قائن", "فردوس", "طبس"]},
    {"name": "خراسان شمالی", "code": "058", "cities": ["بجنورد", "شیروان", "اسفراین", "آشخانه"]},
    {"name": "ایلام", "code": "084", "cities": ["ایلام", "دهلران", "ایوان", "آبدانان", "مهران"]},
]


class Command(BaseCommand):
    help = "Loads 31 official Iranian provinces and their major cities into the database"

    def handle(self, *args, **options):
        provinces_created = 0
        cities_created = 0

        with transaction.atomic():
            for prov_data in IRAN_PROVINCES_DATA:
                province, p_created = Province.objects.get_or_create(
                    name=prov_data["name"],
                    defaults={"code": prov_data["code"], "is_active": True},
                )
                if p_created:
                    provinces_created += 1

                for city_name in prov_data["cities"]:
                    _, c_created = City.objects.get_or_create(
                        province=province,
                        name=city_name,
                        defaults={"is_active": True},
                    )
                    if c_created:
                        cities_created += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"موفق: ۳۱ استان و شهرهای تابعه بارگذاری شدند. "
                f"({provinces_created} استان جدید، {cities_created} شهر جدید)"
            )
        )
