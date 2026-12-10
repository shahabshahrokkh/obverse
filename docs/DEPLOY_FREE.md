# راهنمای دیپلوی رایگان و بدون خواب SHABSHAH (Render + Neon + Upstash + UptimeRobot)

این روش مخصوص **تست، دمو و استفاده بدون هزینه** طراحی شده تا:
1. دیتابیس مثل پلن رایگان Render بعد از ۳۰ روز پاک نشود (**Neon** دائمی).
2. سرویس Render هرگز نخوابد (**UptimeRobot** روی `/healthz/` بدون ساخت سبد خرید اضافی).
3. بدون نیاز به Shell پولی در Render، جداول دیتابیس، شهرها، ۵ لوک اولیه و سوپریوزر خودکار ساخته شوند (`bootstrap_store`).

---

## گام ۱: ساخت دیتابیس دائمی رایگان در Neon (PostgreSQL)

1. در [neon.tech](https://neon.tech) ثبت‌نام کنید و یک پروژه جدید بسازید (مثلاً با نام `shabshah` در ریجن **Europe / Frankfurt** نزدیک به سرور Render).
2. در داشبورد Neon بخش **SQL Editor** را باز کنید و این دستور را اجرا کنید (اکستنشن جست‌وجوی فارسی `pg_trgm` را فعال می‌کند):
   ```sql
   CREATE EXTENSION IF NOT EXISTS pg_trgm;
   ```
3. از بخش **Connection Details** رشته اتصال `Connection string` (فرمت `postgresql://...`) را کپی کنید (اطمینان حاصل کنید انتهایش `?sslmode=require` دارد).

---

## گام ۲: ساخت Redis رایگان در Upstash

1. در [upstash.com](https://upstash.com) ثبت‌نام کنید و یک دیتابیس Redis رایگان بسازید (ترجیحاً در ریجن **EU-Central / Frankfurt**).
2. لینک `Redis URL` (که معمولاً با `rediss://default:...` شروع می‌شود) را کپی کنید.

---

## گام ۳: ادغام شاخه کاری در `main` و دیپلوی روی Render

1. مطمئن شوید شاخه `feature/clothing-domain` در `main` ادغام و به گیت‌هاب پوش شده باشد.
2. در داشبورد [render.com](https://render.com) گزینه **New + ← Blueprint** را بزنید و مخزن `shahabshahrokkh/obverse` را انتخاب کنید.
3. هنگام ساخت Blueprint، مقادیر زیر را در بخش Environment Variables وارد کنید:
   - `DATABASE_URL`: رشته اتصال کپی‌شده از **Neon**
   - `REDIS_URL`: رشته اتصال کپی‌شده از **Upstash** (`rediss://...`)
   - `ZARINPAL_MERCHANT_ID`: یک کد تست (مثلاً `00000000-0000-0000-0000-000000000000` در حالت `ZARINPAL_SANDBOX=True`)
   - `ZARINPAL_CALLBACK_BASE_URL`: آدرس نهایی وب‌سرویس در Render (مثلاً `https://shabshah-web.onrender.com`)
   - `ADMIN_URL`: مسیر مخفی پنل ادمین (مثلاً `shabshah-panel-94/`)
   - `DJANGO_SUPERUSER_PHONE`: شماره موبایل مدیر (مثلاً `09120000001`)
   - `DJANGO_SUPERUSER_PASSWORD`: رمز عبور قوی برای ورود به ادمین
4. صبر کنید تا بیلد Docker و استارت کانتینر تمام شود؛ فایل `scripts/entrypoint.sh` به‌صورت خودکار `migrate`، بارگذاری ۳۱ استان و ۱۴۸ شهر، ساخت روش ارسال، ۵ لوک اولیه و سوپریوزر را اجرا می‌کند.

> پس از اولین دیپلوی موفق، می‌توانید `DJANGO_SUPERUSER_PASSWORD` و در صورت تمایل `AUTO_SEED_LOOKBOOK` را از محیط Render بردارید (دیتای دیتابیس دست‌نخورده باقی می‌ماند).

---

## گام ۴: جلوگیری از خوابیدن هاست با UptimeRobot

1. در [uptimerobot.com](https://uptimerobot.com) ثبت‌نام رایگان کنید و **Add New Monitor** را بزنید.
2. **Monitor Type:** `HTTP(s)`
3. **URL:** `https://<your-render-subdomain>.onrender.com/healthz/`
4. **Monitoring Interval:** هر **۱۰ دقیقه** (کمتر از مهلت ۱۵ دقیقه‌ای خواب Render).

مسیر `/healthz/` کاملاً سبک است، به دیتابیس و Session دست نمی‌زند و جلوی ایجاد سبدهای خرید مهمان اضافی در Neon و Upstash را می‌گیرد.

---

## گام ۵: زمان‌بندی نگهداری خودکار (Cron رایگان)

برای اجرای خودکار `expire_unpaid_orders` (آزادسازی رزرو سفارش‌های منقضی) و `reverify_unknown_payments` بدون نیاز به پلن پولی Render Cron:

1. مقدار `CRON_SECRET` در `render.yaml` به‌صورت خودکار ساخته می‌شود (`generateValue: true`) یا می‌توانید در بخش Environment Variables سرویس Render مقدار دلخواه تنظیم کنید.
2. در **cron-job.org** (یا GitHub Actions) یک job هر **۵ تا ۱۰ دقیقه** تنظیم کنید:
   ```bash
   curl -fsS -X POST "https://<your-render-subdomain>.onrender.com/internal/cron/maintenance/" \
     -H "X-Cron-Secret: $CRON_SECRET"
   ```
   *(این endpoint فقط `POST` می‌پذیرد، مقدار secret را با `hmac.compare_digest` مقایسه می‌کند و هرگز secret را لاگ نمی‌کند. فراخوانی آن هم‌زمان به بیدار نگه داشتن سرویس Render هم کمک می‌کند.)*

---

## یادآوری مهم درباره تصاویر و فایل‌های آپلودی

- در نبود تنظیمات S3، فایل‌های آپلودی روی دیسک محلی کانتینر (`media/` و `media_private/`) ذخیره می‌شوند که در پلن رایگان Render پس از دیپلوی یا ری‌استارت جدید پاک می‌شوند.
- بنابراین یا از فیلد **`لینک تصویر خارجی` (`image_url`)** روی `Look` استفاده کنید، **یا** یک Object Storage سازگار با S3 (مثل **Cloudflare R2** یا **ArvanCloud S3**) را با تنظیم `AWS_STORAGE_BUCKET_NAME`، `AWS_ACCESS_KEY_ID`، `AWS_SECRET_ACCESS_KEY` (و `AWS_S3_ENDPOINT_URL` / `AWS_S3_REGION_NAME` / `AWS_S3_CUSTOM_DOMAIN`) فعال کنید. مدارک همکاری عمده (`media_private`) در حالت S3 همیشه به‌صورت خصوصی ذخیره و فقط با لینک موقت امضاشده (`Presigned URL`) ارائه می‌شوند.

---

## نکته دیپلوی دستی از طریق Render CLI

اگر پس از پوش روی `main` دیپلوی خودکار با webhook شروع نشد، می‌توانید مستقیماً با Render CLI دیپلوی را استارت بزنید:

```bash
render deploys create <SERVICE_ID> --commit <COMMIT_SHA> --wait --confirm
```
