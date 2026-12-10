# OBVERSE — پلتفرم فروشگاه پوشاک با Lookbook تعاملی

پروژه **OBVERSE** یک فروشگاه اینترنتی مدرن پوشاک است که بر پایه معماری امن **Modular Monolith** (Django 5.2 + PostgreSQL + Redis + ZarinPal) ساخته شده و در صفحه اصلی از رابط کاربری تمام‌صفحه و تعاملی **Lookbook Slider** با تگ‌های خریدنی (Shoppable Hotspots) بهره می‌برد.

---

## ویژگی‌های کلیدی

- **ویترین تعاملی تمام‌صفحه (`/`):** اسلایدر بدون اسکرول (`overflow: hidden`) با گذار `clip-path` wipe، تایپوگرافی دوزبانه (`Vazirmatn` + `Inter Tight`)، لنز ذره‌بین `2.4×`، کشوی Quick-View، سبد خرید کشویی متصل به سرور، جست‌وجوی زنده و پنل Index پنج‌ستونه.
- **کاتالوگ پوشاک هم‌خانواده (`/products/`):** فیلتر بر اساس سایز، رنگ، دسته‌بندی، کالکشن/برند، موجودی و مرتب‌سازی قیمت با طراحی مینیمال استودیویی هماهنگ با Obverse.
- **مدل تنوع رنگ × سایز:** مدیریت مستقل موجودی برای هر ترکیب رنگ و سایز، راهنمای سایز و تصاویر اختصاصی هر رنگ.
- **واحد پول اصلی تومان + درگاه زرین‌پال:** تسویه‌حساب کامل فارسی با آدرس‌های ایران، روش‌های ارسال و تایید سه‌مرحله‌ای زرین‌پال، همراه با سوییچر ارز در UI (پیش‌فرض تومان، قابل توسعه برای ارزهای دیگر).
- **معماری امن و آماده پروداکشن:** رزرو اتمیک ۳۰ دقیقه‌ای موجودی، ماشین وضعیت سفارش، `django-csp` سخت‌گیرانه، محدودیت نرخ درخواست با Redis.

---

## راه‌اندازی محیط توسعه

```bash
cd obverse_shop
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
npm install
npm run build:css
cp .env.example .env
python manage.py migrate
python manage.py bootstrap_store
python manage.py runserver
```

> برای مقداردهی خودکار ۵ لوک اولیه در اولین اجرا می‌توانید پیش از `bootstrap_store` مقدار `AUTO_SEED_LOOKBOOK=True` را تنظیم کنید (یا `python manage.py seed_obverse_looks` را بزنید).

### چک‌لیست تست و کیفیت

```bash
ruff check .
ruff format --check .
python manage.py check
python manage.py makemigrations --check --dry-run
npm run build:css
pytest
```

برای مشاهده نقشه راه کامل توسعه، فایل [PLAN.md](./PLAN.md) و برای راهنمای دیپلوی رایگان فایل [docs/DEPLOY_FREE.md](./docs/DEPLOY_FREE.md) را ببینید.

---

## ذخیره‌سازی فایل‌ها (Object Storage / S3)

به‌صورت پیش‌فرض و در توسعه محلی بدون تنظیم متغیرهای S3، فایل‌های عمومی در `media/` و مدارک همکاری عمده در `media_private/` روی فایل‌سیستم ذخیره می‌شوند. در محیط پروداکشن (مانند Render Free که فایل‌سیستم موقت دارد)، متغیرهای `AWS_STORAGE_BUCKET_NAME`، `AWS_ACCESS_KEY_ID`، `AWS_SECRET_ACCESS_KEY` (و در صورت استفاده از سرویس‌هایی مثل ArvanCloud یا R2 مقدار `AWS_S3_ENDPOINT_URL` و `AWS_S3_REGION_NAME`) را تنظیم کنید. مدارک خصوصی (`media_private`) همیشه با لینک امضاشده موقت (`Presigned URL`) ارائه می‌شوند.

---

## زمان‌بندی نگهداری (Cron)

برای آزادسازی سفارش‌های منقضی‌شده و بازبینی پرداخت‌های نامشخص بدون نیاز به Worker جداگانه، یک سرویس Cron خارجی (مانند `cron-job.org` یا GitHub Actions) را هر ۵ تا ۱۰ دقیقه روی آدرس زیر تنظیم کنید:

```bash
curl -fsS -X POST "https://YOUR_DOMAIN/internal/cron/maintenance/" \
  -H "X-Cron-Secret: $CRON_SECRET"
```

---

## نکته Docker Compose

در صورت داشتن volume قدیمی Postgres از نسخه‌های قبلی (`mojanebi_db` / `mojanebi_user`)، قبل از اجرای مجدد لازم است volume قدیمی را حذف و دیتابیس را دوباره مقداردهی کنید:

```bash
docker compose down -v
docker compose up -d
```
