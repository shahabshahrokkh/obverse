# مستندات و ممیزی جامع امنیتی SHABSHAH / OBVERSE (SECURITY.md)

نسخه: ۲.۱  
تاریخ بازبینی و به‌روزرسانی: ۱۴۰۵/۰۹/۲۰  
وضعیت کلی سیستم: **PASS — کلیه موازین امنیتی بخش ۹ و موارد تکمیلی پروداکشن (`71d8341`) با موفقیت پیاده‌سازی و احراز گردید.**

---

## ۱. جدول ماتریس ممیزی امنیتی (Section 9 Compliance Matrix)

| ردیف | مؤلفه امنیتی | وضعیت | شواهد و فایل‌های مرجع در کد |
| :--- | :--- | :---: | :--- |
| **۱** | **حفاظت CSRF** | ✅ برقرار | فعال بودن `CsrfViewMiddleware` در `MIDDLEWARE`، وجود `{% csrf_token %}` در تمامی فرم‌های POST و توکن CSRF در فراخوانی‌های JSON سبد خرید، هدر `CSRF_COOKIE_SECURE=True` و `SESSION_COOKIE_SAMESITE="Lax"` |
| **۲** | **فرار خودکار تگ‌ها (Auto-Escaping)** | ✅ برقرار | عدم استفاده از فیلتر `\|safe` در تمامی تمپلیت‌های پروژه، رندر ایمن بدون تزریق XSS |
| **۳** | **ایمنی در برابر تزریق SQL (SQLi)** | ✅ برقرار | استفاده صددرصدی از Django ORM و QuerySet API، عدم استفاده از `raw()`، `extra()` یا اتصال خام در سراسر پروژه |
| **۴** | **جلوگیری از دسترسی غیرمجاز (IDOR)** | ✅ برقرار | فیلتر صریح کلیه کوئری‌های کاربر با `filter(user=request.user)` در آدرس‌ها، سبد خرید، سفارش‌ها، لغو سفارش و پرداخت‌ها |
| **۵** | **مدیریت امن نشست‌ها (Session Security)** | ✅ برقرار | نگهداری نشست‌ها در کش توزیع‌شده Redis (`cache.backends.redis.RedisCache`)، فلگ‌های `SESSION_COOKIE_HTTPONLY=True`، `SESSION_COOKIE_SECURE=True`، `SESSION_COOKIE_SAMESITE="Lax"` |
| **۶** | **محدودکننده نرخ (Rate Limiting صریح)** | ✅ برقرار | پیاده‌سازی اتمیک با Redis (`cache.add` با TTL و `cache.incr`) در [`apps/core/ratelimit.py`](../apps/core/ratelimit.py) همراه با نرمال‌سازی ارقام فارسی/عربی (`normalize_digits`) پیش از ساخت کلید موبایل؛ اعمال تفکیک‌شده روی موبایل و IP در لاگین، آی‌پی در ثبت‌نام و کاربر در پرداخت |
| **۷** | **امنیت استخراج IP و جلوگیری از جعل XFF** | ✅ برقرار | تابع `get_client_ip` در صورت عدم اتصال مستقیم از `TRUSTED_PROXY_IPS` هدر `X-Forwarded-For` را کاملاً نادیده می‌گیرد و زنجیره را از راست به چپ بررسی می‌کند |
| **۸** | **اعتبارسنجی سه‌لایه‌ای داده‌ها** | ✅ برقرار | اعتبارسنجی در هر ۳ لایه: ۱) Form، ۲) Model `clean()` و Validators، ۳) `CheckConstraint` و `UniqueConstraint` در سطح PostgreSQL |
| **۹** | **امنیت بارگذاری فایل‌ها و مدارک** | ✅ برقرار | بررسی بایت‌های جادویی (Magic Bytes)، سقف حجم ۵ مگابایت، محدودیت ابعاد تصویر `Image.MAX_IMAGE_PIXELS = 50_000_000` جهت جلوگیری از Decompression Bomb |
| **۱۰** | **جداسازی فایل‌های محرمانه (D11)** | ✅ برقرار | ذخیره مدارک همکاری عمده در مسیر خصوصی `media_private` (یا فایل‌سیستم خارج از `MEDIA_ROOT` یا پیشوند خصوصی S3 با `custom_domain=None` و `querystring_auth=True`)؛ دانلود صرفاً از طریق `PrivateDocumentDownloadView` (مالک یا دارای مجوز `accounts.view_wholesaleapplication`) با هدرهای `nosniff`، `attachment` و در حالت S3 ریدایرکت موقت امضاشده با `Cache-Control: no-store` |
| **۱۱** | **جلوگیری از Race Condition در موجودی (D4)** | ✅ برقرار | استفاده از `select_for_update()` در بلاک‌های `transaction.atomic()`، بررسی idempotency `checkout_token` پیش از بررسی وضعیت سبد، بررسی `is_published` کالا، قید `StockMovement` روی `(order, variant, reason)` و `variant_non_negative_stock` (`stock >= 0`) |
| **۱۲** | **کنترل دسترسی گرانولار ادمین (RBAC)** | ✅ برقرار | دسترسی تغییر گروه مشتری محدود به مجوز سفارشی `accounts.change_customer_group`، جدول سفارش‌ها و پرداخت‌ها فاقد افزودن/حذف دستی، آزادسازی موجودی در لغو فقط برای `PENDING_PAYMENT` (مشتری با POST و CSRF و `select_for_update` یا ادمین) و `PAID` ارسال‌نشده (فقط ادمین؛ برای `PROCESSING` خودکار آزاد نمی‌شود) |
| **۱۳** | **سیاست امنیت محتوا (CSP)** | ✅ برقرار | فعال‌سازی `django-csp`، سیاست سخت‌گیرانه `default-src 'self'`، بدون `unsafe-inline` اسکریپت‌ها، `alpine.csp.min.js`، فونت‌های محلی (`Vazirmatn` و `InterTight-Variable.woff2` در `static/fonts/`) بدون وابستگی به CDN فونت خارجی، و افزودن خودکار دامنه/endpoint S3 به `img-src` در صورت پیکربندی |
| **۱۴** | **پیکربندی Production و چک دپلویمنت** | ✅ برقرار | اجرای موفق `python manage.py check --deploy --settings=config.settings.prod` با ۰ هشدار، الزام `DEBUG=False` و Redis در پروداکشن، اجبار `SECRET_KEY` و `ALLOWED_HOSTS`، مسیر سفارشی ادمین (`ADMIN_URL`) |
| **۱۵** | **حفاظت Endpoint داخلی Cron** | ✅ برقرار | مسیر `POST /internal/cron/maintenance/` (`csrf_exempt`) فقط متد `POST` می‌پذیرد (`405` برای سایر متدها)، کلید `CRON_SECRET` را با `hmac.compare_digest` می‌سنجد (`403` در نبود یا نادرستی)، هرگز secret را لاگ نمی‌کند و پاسخ را با `Cache-Control: no-store` برمی‌گرداند |
| **۱۶** | **تغییر رمز و هدایت‌های امن (`?next=`)** | ✅ برقرار | تغییر رمز فقط برای کاربر واردشده (`PasswordChangeView` با نگهداری نشست) و اعتبارسنجی تمام پارامترهای `next=` در ورود و ساخت آدرس با `url_has_allowed_host_and_scheme` برای جلوگیری از Open Redirect |

---

## ۲. تحلیل ریسک و مکانیزم‌های دفاعی کلیدی

### ۲-۱. تحلیل ریسک قفل‌شدن حساب / محروم‌سازی شماره موبایل (Phone Lockout DoS Risk)
- **شرح تهدید:** مهاجم با دانستن شماره تلفن کاربر می‌تواند با ارسال درخواست‌های ناموفق مکرر موجب پر شدن شمارنده محدودیت نرخ شود.
- **راهکار پیاده‌شده:**
  1. **پنجره زمانی کوتاه (TTL=15m):** حساب برای همیشه مسدود نمی‌شود؛ صرفاً تأخیر موقت اعمال می‌گردد.
  2. **تفکیک کامل شمارنده‌های IP و شماره موبایل:** اگر مهاجمی از IP خود شماره فرد دیگری را هدف بگیرد، سقف آی‌پی مهاجم سریع‌تر پر می‌شود و کاربر واقعی با آی‌پی دیگر پس از سپری شدن TTL به راحتی لاگین می‌کند.
  3. **عدم بازنشانی شمارنده IP در ورود موفق:** مهاجم با اکانت‌های دیگر نمی‌تواند سقف آی‌پی خود را ریست کند.

### ۲-۲. سیاست استخراج IP واقعی پشت Reverse Proxy
- طبق بند ۹-۱، تابع `get_client_ip`:
  - تنها در صورتی به هدر `X-Forwarded-For` اعتماد می‌کند که درخواست مستقیم از جانب یک Reverse Proxy معتمد (مانند Nginx کانتینر لوکال) ارسال شده باشد (`REMOTE_ADDR in TRUSTED_PROXY_IPS`).
  - آدرس‌های موجود در زنجیره از راست به چپ ارزیابی شده و اولین آدرس نامعتمد به عنوان آی‌پی کلاینت تعیین می‌شود؛ هرگونه هدر ساختگی در سمت چپ خنثی خواهد بود.

### ۲-۳. امنیت بارگذاری اسناد و تصاویر
- **Magic Bytes Validation:** تطابق ساختار بایت‌های ابتدایی فایل با PDF (`%PDF-`) یا JPEG/PNG؛ جلوگیری از بارگذاری اسکریپت‌های اجرایی PHP/HTML با پسوند جعلی.
- **Decompression Bomb Protection:** تنظیم صریح `PIL.Image.MAX_IMAGE_PIXELS = 50_000_000` مانع باز شدن تصاویری می‌شود که در حالت فشرده حجم اندک اما در رم گیگابایت‌ها فضا اشغال می‌کنند (تا ۵۰ مگاپیکسل برای عکس‌های ۴۸MP موبایل).
- **Isolation:** دایرکتوری/پیشوند `media_private` هرگز به‌صورت استاتیک عمومی serve نمی‌شود؛ در حالت S3 نیز لینک با `custom_domain=None` و `querystring_auth=True` به‌طور موقت امضا می‌شود.

### ۲-۴. چرخه حیات سفارش و جلوگیری از تخریب موجودی (Concurrency & Overselling)
- موجودی هر ترکیب رنگ × سایز روی ستون `ProductVariant.stock` (`PositiveIntegerField`) نگهداری می‌شود.
- در زمان ثبت سفارش (`OrderService.create_from_cart`) ابتدا idempotency `checkout_token` بررسی می‌شود، سپس `ProductVariant`ها با `select_for_update()` قفل شده، انتشار (`is_published`) و فعال‌بودن کالا کنترل می‌شود و موجودی با `F("stock") - quantity` کسر و در `StockMovement` ثبت می‌گردد.
- لایه سوم دفاعی: `CheckConstraint` دیتابیس `variant_non_negative_stock` (`stock >= 0`) و `UniqueConstraint` روی `StockMovement(order, variant, reason)` که امکان بیش‌فروشی یا آزادسازی تکراری موجودی را مسدود می‌سازد.
- در لغو سفارش: مشتری فقط سفارش `PENDING_PAYMENT` خود را با `POST`، `CSRF` و قفل `select_for_update` می‌تواند لغو کند؛ در ادمین نیز فقط سفارش `PENDING_PAYMENT` و `PAID` ارسال‌نشده موجودی را آزاد می‌کنند.

---

## ۳. چک‌لیست استقرار امن در محیط Production

هنگام انتقال پروژه به سرور عملیاتی، موارد زیر باید محقق باشند:
1. متغیر `DJANGO_SETTINGS_MODULE=config.settings.prod` فعال باشد.
2. کلید `SECRET_KEY` یک رشته تصادفی و رمزنگاری‌شده حداقل ۵۰ کاراکتری باشد.
3. متغیر `ALLOWED_HOSTS` و `CSRF_TRUSTED_ORIGINS` دامنه‌های واقعی سرور (مثلاً `shabshah-web.onrender.com` یا `shabshah.ir`) را شامل شوند.
4. آدرس ادمین (`ADMIN_URL`) یک مسیر غیرقابل حدس (مثلاً `shabshah-admin/`) تنظیم شود.
5. ارتباط کلاینت با سرور تماماً از طریق گواهی SSL/TLS برقرار شده و `SECURE_SSL_REDIRECT=True` فعال باشد.
6. سرویس Redis فعال و دارای رمز عبور مستحکم (`rediss://...` یا شبکه داخلی امن) متصل باشد.
7. برای فایل‌های ماندگار در پروداکشن متغیرهای S3 (`AWS_STORAGE_BUCKET_NAME` و کلیدها) و برای نگهداری خودکار مقدار `CRON_SECRET` تنظیم شوند.
8. درگاه پرداخت زرین‌پال با مرچنت واقعی ۳۶ کاراکتری و `ZARINPAL_SANDBOX=False` روی دامنه اصلی فعال شود.
