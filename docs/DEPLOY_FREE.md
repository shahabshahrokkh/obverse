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

## یادآوری مهم درباره تصاویر

در پلن رایگان Render دیسک محلی دائمی نیست؛ بنابراین برای محصولات جدید داخل پنل ادمین، از فیلد **`لینک تصویر خارجی` (`image_url`)** روی `Look` استفاده کنید (یا بعداً Object Storage مثل Cloudflare R2 / S3 / Arvan اضافه کنید).
