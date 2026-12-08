# طراحی جامع پایگاه داده موجانبی (DATABASE_DESIGN.md)

نسخه: ۱.۲ (به‌روزرسانی با جزئیات تنوع کالا، اسنپ‌شات‌ها و ماتریس جامع کلیدهای خارجی)  
تاریخ: ۱۴۰۵/۰۸/۱۶  
موتور دیتابیس: PostgreSQL 18+ (Encoding: UTF-8, Collation: en_US.utf8)

---

## ۱. نمای کلی و اصول معماری داده

1. **واحد پول یکپارچه:** تومان (عدد صحیح `BigIntegerField` یا `PositiveIntegerField`) در تمام مدل‌ها. تبدیل به ریال فقط در لحظه تماس با Gateway زرین‌پال.
2. **جامعیت ارجاعی (Referential Integrity):**
   - هیچ سابقه مالی (سفارش، تراکنش پرداخت، خط سفارش، حرکت انبار) نباید با حذف فیزیکی کاربر، محصول یا روش ارسال از بین برود (`on_delete=models.PROTECT`).
   - ساختار وابستگی‌های درختی یا فرزندان صرف (مانند تصاویر محصول یا اقلام سبد خرید باز) با والد خود حذف می‌شوند (`on_delete=models.CASCADE`).
3. **ثبت وضعیت قطعی (Snapshotting):**
   - سطر سفارش (`OrderLine`) در لحظه ثبت سفارش، عنوان محصول والد، نام تنوع (رنگ/نوع)، کد SKU و قیمت واحد را به صورت کامل Snapshot می‌کند تا تغییرات بعدی کاتالوگ هیچ اثری روی سوابق تاریخی نگذارد.
4. **تضمین همزمانی و انبارداری بدون خطای مضاعف (Idempotency):**
   - حرکت انبار (`StockMovement`) دارای قید یکتایی سخت‌گیرانه `UniqueConstraint(fields=['order', 'variant', 'reason'])` است تا در صورت اجرای چندباره انقضا یا تلاش مجدد، موجودی تنوع کالا هرگز بیش از یک بار کسر یا بازگردانده نشود.
   - موجودی انبار با `F()` expressions و قفل ردیف `select_for_update()` مدیریت می‌شود.
5. **معماری تنوع کالا (ProductVariant):**
   - تمام فرآیندهای خرید، قیمت‌گذاری و انبارداری منحصراً روی سطح تنوع (`ProductVariant`) تعریف می‌شوند:
     - سطوح قیمت‌گذاری (`GroupPrice`, `CustomerPrice`, `SalePrice`) روی `ProductVariant` قرار دارند.
     - اقلام سبد خرید (`CartItem`) و سطرهای سفارش (`OrderLine`) روی `ProductVariant` قرار دارند.
     - ثبت موجودی و گردش انبار (`StockMovement`) روی `ProductVariant` است.
   - **محصولات ساده و بدون تنوع:** برای هر محصولی که تنوع رنگ یا مدل ندارد، دقیقاً یک سطر `ProductVariant` پیش‌فرض با `is_default=True` به صورت خودکار توسط سیستم ایجاد می‌شود تا معماری سیستم کاملاً یکدست و بدون انشعاب منطقی باشد.
6. **تنظیمات پویای سطح مشتریان (D9):**
   - مدل `CustomerGroupConfig` برای تنظیم حداقل مبلغ سفارش هر گروه (پیش‌فرض ۰ یعنی بدون محدودیت) توسط مدیر ایجاد شده و در تسویه‌حساب اعمال می‌شود.

---

## ۲. دیاگرام روابط موجودیت‌ها (ERD)

```mermaid
erDiagram
    User ||--o{ Address : "has"
    User ||--o{ WholesaleApplication : "submits"
    User ||--o{ Order : "places"
    User ||--o{ CustomerPrice : "assigned"
    User ||--o{ Cart : "owns"

    CustomerGroupConfig {
        string group PK
        bigint min_order_amount
    }

    Province ||--o{ City : "contains"
    Province ||--o{ Address : "references"
    City ||--o{ Address : "references"

    PhoneBrand ||--o{ PhoneModel : "produces"
    Category ||--o{ Category : "parent/child"

    Product ||--o{ ProductVariant : "has_variants"
    Product ||--o{ ProductImage : "has_images"
    Product ||--o{ ProductCompatibility : "compatible_with"
    PhoneModel ||--o{ ProductCompatibility : "fits"
    Category ||--o{ Product : "classifies"

    ProductVariant ||--o{ GroupPrice : "priced_for_group"
    ProductVariant ||--o{ CustomerPrice : "priced_for_user"
    ProductVariant ||--o{ SalePrice : "discounted"

    Cart ||--o{ CartItem : "contains"
    ProductVariant ||--o{ CartItem : "selected_variant"

    ShippingMethod ||--o{ Order : "ships_via"
    Order ||--o{ OrderLine : "contains"
    ProductVariant ||--o{ OrderLine : "ordered_variant"
    Order ||--o{ StockMovement : "causes"
    ProductVariant ||--o{ StockMovement : "tracks_stock"
    Order ||--o{ Payment : "funded_by"
```

---

## ۳. تفکیک مدل‌ها بر اساس نرم‌افزارها (Apps)

### ۳-۱. هسته (`apps.core`)

#### مدل انتزاعی `TimeStampedModel`
- `created_at`: `DateTimeField(auto_now_add=True, db_index=True)`
- `updated_at`: `DateTimeField(auto_now=True)`

---

### ۳-۲. کاربران و دسترسی‌ها (`apps.accounts`)

#### ۱. مدل `User`
- `phone_number`: `CharField(max_length=11, unique=True)` — موبایل ایران با اعتبارسنجی `^09\d{9}$`.
- `first_name`: `CharField(max_length=150)`
- `last_name`: `CharField(max_length=150)`
- `email`: `EmailField(blank=True, default="")`
- `customer_group`: `CharField(max_length=20, choices=CustomerGroup.choices, default='retail')`
- `is_active`, `is_staff`, `is_superuser`, `date_joined`, `last_login`
- **قیود DB:**
  - `CheckConstraint(condition=Q(phone_number__regex=r'^09\d{9}$'), name='accounts_user_valid_phone')`
- **مجوزهای خاص:**
  - `change_customer_group` ("تغییر گروه مشتری")

#### ۲. مدل `CustomerGroupConfig` (تنظیمات گروه‌های مشتریان - D9)
| فیلد | نوع | اختیاری | توضیحات |
|---|---|---|---|
| `group` | `CharField(max_length=20, unique=True, choices=CustomerGroup.choices)` | خیر | گروه مشتری (`retail`, `wholesale_1`, `wholesale_2`, `vip`) |
| `min_order_amount` | `PositiveBigIntegerField(default=0)` | خیر | حداقل مبلغ خرید سبد به تومان (پیش‌فرض ۰ = بدون محدودیت) |
| `description` | `CharField(max_length=255, blank=True)` | بله | یادداشت مدیر |

#### ۳. مدل `Address` (آدرس‌های کاربر)
| فیلد | نوع | اختیاری | توضیحات و قیود |
|---|---|---|---|
| `user` | `ForeignKey(User, on_delete=CASCADE, related_name='addresses')` | خیر | با حذف کاربر آدرس‌های دفترچه پاک می‌شوند (سفارشات snapshot دارند) |
| `recipient_name` | `CharField(max_length=150)` | خیر | نام و نام خانوادگی تحویل‌گیرنده |
| `recipient_phone` | `CharField(max_length=11)` | خیر | اعتبارسنجی با `validate_iran_phone_number` |
| `province` | `ForeignKey('shipping.Province', on_delete=PROTECT)` | خیر | استان تحویل |
| `city` | `ForeignKey('shipping.City', on_delete=PROTECT)` | خیر | شهر تحویل |
| `postal_code` | `CharField(max_length=10)` | خیر | اعتبارسنجی با `validate_iran_postal_code` |
| `address_line` | `TextField()` | خیر | نشانی پستی دقیق (خیابان، پلاک، واحد) |
| `is_default` | `BooleanField(default=False)` | خیر | آدرس پیش‌فرض تحویل |
- **قیود DB:**
  - `CheckConstraint(condition=Q(recipient_phone__regex=r'^09\d{9}$'), name='address_valid_phone')`
  - `CheckConstraint(condition=Q(postal_code__regex=r'^\d{10}$'), name='address_valid_postal_code')`
- **ایندکس‌ها:** `['user', 'is_default']`

#### ۴. مدل `WholesaleApplication` (درخواست همکاری عمده)
| فیلد | نوع | اختیاری | توضیحات |
|---|---|---|---|
| `user` | `ForeignKey(User, on_delete=CASCADE, related_name='wholesale_applications')` | خیر | کاربر متقاضی |
| `company_name` | `CharField(max_length=200)` | خیر | نام فروشگاه یا شرکت |
| `registration_number` | `CharField(max_length=50)` | خیر | شماره ثبت / شماره پروانه کسب (فقط ارقام) |
| `economic_code` | `CharField(max_length=50)` | خیر | شناسه ملی / کد اقتصادی (حداقل ۱۰ رقم) |
| `phone` | `CharField(max_length=20)` | خیر | تلفن ثابت فروشگاه |
| `email` | `EmailField()` | بله | ایمیل سازمانی/کاری |
| `address` | `TextField()` | خیر | نشانی فروشگاه یا انبار |
| `document` | `FileField(upload_to=wholesale_doc_upload_path)` | خیر | نام فایل با UUID4، سقف ۵MB، بررسی Magic Bytes و Pillow (PDF, JPG, PNG) خارج از MEDIA عمومی |
| `status` | `CharField(max_length=20, choices=['pending', 'approved', 'rejected'], default='pending')` | خیر | وضعیت بررسی |
| `target_group` | `CharField(max_length=20, choices=['wholesale_1', 'wholesale_2', 'vip'], blank=True)` | بله | گروه تخصیص‌یافته توسط مدیر در زمان تأیید (D8) |
| `reviewed_by` | `ForeignKey(User, on_delete=SET_NULL, null=True, blank=True)` | بله | مدیری که فرم را بررسی کرده |
| `reviewed_at` | `DateTimeField(null=True, blank=True)` | بله | زمان بررسی |
| `rejection_reason` | `TextField(blank=True)` | بله | دلیل رد درخواست |
- **قیود DB:**
  - `UniqueConstraint(fields=['user'], condition=Q(status='pending'), name='unique_pending_wholesale_app')` (در هر زمان فقط ۱ درخواست معلق مجاز است)
- **ایندکس‌ها:** `['status', 'created_at']`

---

### ۳-۳. کاتالوگ محصولات و سازگاری (`apps.products`)

#### ۱. مدل `Category` (دسته‌بندی درختی)
| فیلد | نوع | توضیحات |
|---|---|---|
| `name` | `CharField(max_length=100)` | عنوان دسته |
| `slug` | `SlugField(max_length=120, unique=True, allow_unicode=True)` | اسلاگ یکتا |
| `parent` | `ForeignKey('self', on_delete=CASCADE, null=True, blank=True, related_name='children')` | دسته والد |
| `is_active` | `BooleanField(default=True)` | نمایش در سایت |
| `display_order` | `PositiveIntegerField(default=0)` | ترتیب نمایش |

#### ۲. مدل `PhoneBrand` (برند گوشی)
| فیلد | نوع | توضیحات |
|---|---|---|
| `name` | `CharField(max_length=100)` | نام فارسی (سامسونگ، اپل، شیائومی) |
| `name_en` | `CharField(max_length=100)` | نام انگلیسی |
| `slug` | `SlugField(max_length=120, unique=True, allow_unicode=True)` | اسلاگ |
| `is_active` | `BooleanField(default=True)` | وضعیت فعال |
| `display_order` | `PositiveIntegerField(default=0)` | اولویت نمایش |

#### ۳. مدل `PhoneModel` (مدل گوشی)
| فیلد | نوع | توضیحات |
|---|---|---|
| `brand` | `ForeignKey(PhoneBrand, on_delete=PROTECT, related_name='models')` | برند سازنده |
| `name` | `CharField(max_length=150)` | نام فارسی مدل |
| `name_en` | `CharField(max_length=150)` | نام انگلیسی |
| `slug` | `SlugField(max_length=170, unique=True, allow_unicode=True)` | اسلاگ |
| `is_active` | `BooleanField(default=True)` | وضعیت فعال |
- **قیود DB:** `UniqueConstraint(fields=['brand', 'name_en'], name='unique_brand_phone_model')`

#### ۴. مدل `Product` (کالای پایه / کاتالوگ)
| فیلد | نوع | توضیحات و قیود |
|---|---|---|
| `category` | `ForeignKey(Category, on_delete=PROTECT, related_name='products')` | دسته‌بندی اصلی |
| `title` | `CharField(max_length=255)` | عنوان کالا (مثلاً: قاب سیلیکونی محافظ لنزدار) |
| `slug` | `SlugField(max_length=280, unique=True, allow_unicode=True)` | اسلاگ یکتا |
| `base_retail_price` | `PositiveBigIntegerField()` | قیمت پایه خرده‌فروشی (تومان) |
| `description` | `TextField(blank=True)` | معرفی و نقد و بررسی محصول |
| `specs` | `JSONField(default=dict, blank=True)` | مشخصات فنی عمومی |
| `is_active` | `BooleanField(default=True)` | فعال بودن در کاتالوگ |
| `is_published` | `BooleanField(default=True)` | نمایش عمومی در فروشگاه |
| `search_text` | `TextField(blank=True, default='')` | متن نرمال‌شده جستجوی فارسی (عنوان + برندها + مدل‌ها + کدهای SKU) |
- **قیود DB:**
  - `CheckConstraint(condition=Q(base_retail_price__gte=0), name='product_positive_base_price')`
- **ایندکس‌ها:**
  - `GinIndex(fields=['search_text'], opclasses=['gin_trgm_ops'], name='product_search_trgm_idx')`
  - `['category', 'is_active', 'is_published']`

#### ۵. مدل `ProductVariant` (تنوع کالا - رنگ/نوع - D10)
> **نکته محوری:** برای محصولات بدون تنوع، دقیقاً یک تنوع با `is_default=True` و `name='پیش‌فرض'` ساخته می‌شود.
| فیلد | نوع | توضیحات و قیود |
|---|---|---|
| `product` | `ForeignKey(Product, on_delete=CASCADE, related_name='variants')` | محصول والد |
| `name` | `CharField(max_length=100)` | عنوان تنوع (مثلاً: مشکی، بنفش، شفاف، پیش‌فرض) |
| `sku` | `CharField(max_length=64, unique=True, db_index=True)` | شناسه انبارداری یکتا (SKU) |
| `price_override` | `PositiveBigIntegerField(null=True, blank=True)` | قیمت ویژه این تنوع (اگر خالی باشد از `base_retail_price` استفاده می‌شود) |
| `stock` | `PositiveIntegerField(default=0)` | موجودی انبار مستقل این تنوع |
| `color_code` | `CharField(max_length=20, blank=True)` | کد هگز رنگ یا نام رنگ |
| `is_default` | `BooleanField(default=False)` | تنوع پیش‌فرض برای نمایش اولیه |
| `is_active` | `BooleanField(default=True)` | فعال بودن تنوع |
- **قیود DB:**
  - `CheckConstraint(condition=Q(stock__gte=0), name='variant_non_negative_stock')`
  - `CheckConstraint(condition=Q(price_override__isnull=True) | Q(price_override__gte=0), name='variant_positive_override_price')`
- **ایندکس‌ها:** `['product', 'is_active', 'is_default']`

#### ۶. مدل `ProductImage` (تصاویر کالا)
| فیلد | نوع | توضیحات |
|---|---|---|
| `product` | `ForeignKey(Product, on_delete=CASCADE, related_name='images')` | کالای مربوطه |
| `variant` | `ForeignKey(ProductVariant, on_delete=SET_NULL, null=True, blank=True, related_name='images')` | اتصال اختیاری تصویر به رنگ/تنوع خاص |
| `image` | `ImageField(upload_to='products/%Y/%m/')` | تصویر (بررسی نوع با Pillow) |
| `alt_text` | `CharField(max_length=200, blank=True)` | متن جایگزین تصویر |
| `is_main` | `BooleanField(default=False)` | تصویر اصلی |
| `display_order` | `PositiveIntegerField(default=0)` | ترتیب چینش |

#### ۷. مدل `ProductCompatibility` (سازگاری با مدل‌های گوشی)
| فیلد | نوع | توضیحات |
|---|---|---|
| `product` | `ForeignKey(Product, on_delete=CASCADE, related_name='compatibilities')` | محصول |
| `phone_model` | `ForeignKey(PhoneModel, on_delete=PROTECT, related_name='compatible_products')` | مدل گوشی سازگار |
| `notes` | `CharField(max_length=200, blank=True)` | توضیحات سازگاری |
- **قیود DB:**
  - `UniqueConstraint(fields=['product', 'phone_model'], name='unique_product_phone_compatibility')`

---

### ۳-۴. موتور قیمت‌گذاری (`apps.pricing`)

> **قاعده بنیادین D3:** تمام قیمت‌ها مستقیماً روی `ProductVariant` تعریف می‌شوند و هیچ قیمتی تحت هیچ شرایطی نباید بیشتر از قیمت Retail تنوع باشد.

#### ۱. مدل `GroupPrice` (قیمت سطحی گروه مشتری)
| فیلد | نوع | توضیحات |
|---|---|---|
| `variant` | `ForeignKey('products.ProductVariant', on_delete=CASCADE, related_name='group_prices')` | تنوع کالا |
| `group` | `CharField(max_length=20, choices=CustomerGroup.choices)` | گروه مشتری (`wholesale_1`, `wholesale_2`, `vip`) |
| `min_quantity` | `PositiveIntegerField(default=1)` | حداقل تعداد خرید برای فعال شدن قیمت پله |
| `price` | `PositiveBigIntegerField()` | قیمت هر واحد به تومان |
- **قیود DB:**
  - `UniqueConstraint(fields=['variant', 'group', 'min_quantity'], name='unique_variant_group_min_qty_price')`
  - `CheckConstraint(condition=Q(min_quantity__gte=1), name='groupprice_min_qty_gte_1')`
  - `CheckConstraint(condition=Q(price__gte=0), name='groupprice_positive_price')`

#### ۲. مدل `CustomerPrice` (قیمت اختصاصی یک مشتری خاص)
| فیلد | نوع | توضیحات |
|---|---|---|
| `variant` | `ForeignKey('products.ProductVariant', on_delete=CASCADE, related_name='customer_prices')` | تنوع کالا |
| `user` | `ForeignKey('accounts.User', on_delete=CASCADE, related_name='custom_prices')` | مشتری مشخص |
| `price` | `PositiveBigIntegerField()` | قیمت هر واحد به تومان |
| `starts_at` | `DateTimeField(null=True, blank=True)` | آغاز اعتبار |
| `ends_at` | `DateTimeField(null=True, blank=True)` | پایان اعتبار |
| `is_active` | `BooleanField(default=True)` | سوییچ دستی |
- **قیود DB:**
  - `CheckConstraint(condition=Q(price__gte=0), name='customerprice_positive_price')`
- **ایندکس‌ها:** `['user', 'variant', 'is_active']`

#### ۳. مدل `SalePrice` (فروش شگفت‌انگیز عمومی)
| فیلد | نوع | توضیحات |
|---|---|---|
| `variant` | `ForeignKey('products.ProductVariant', on_delete=CASCADE, related_name='sale_prices')` | تنوع کالا |
| `price` | `PositiveBigIntegerField()` | قیمت حراجی به تومان |
| `starts_at` | `DateTimeField()` | تاریخ و زمان شروع |
| `ends_at` | `DateTimeField()` | تاریخ و زمان پایان |
| `is_active` | `BooleanField(default=True)` | سوییچ فعال/غیرفعال |
- **قیود DB:**
  - `CheckConstraint(condition=Q(price__gte=0), name='saleprice_positive_price')`
  - `CheckConstraint(condition=Q(ends_at__gt=models.F('starts_at')), name='saleprice_valid_range')`
- **ایندکس‌ها:** `['variant', 'is_active', 'starts_at', 'ends_at']`

---

### ۳-۵. سبد خرید (`apps.cart`)

#### ۱. مدل `Cart`
| فیلد | نوع | توضیحات |
|---|---|---|
| `user` | `ForeignKey('accounts.User', on_delete=CASCADE, null=True, blank=True, related_name='carts')` | کاربر وارد شده |
| `session_key` | `CharField(max_length=40, null=True, blank=True, db_index=True)` | شناسه session برای سبد مهمان |
| `status` | `CharField(max_length=20, choices=['open', 'ordered', 'abandoned'], default='open')` | وضعیت چرخه سبد |
- **قیود DB:**
  - `CheckConstraint(condition=Q(user__isnull=False) | Q(session_key__isnull=False), name='cart_owner_present')`

#### ۲. مدل `CartItem` (سطرهای سبد)
> **نکته محوری:** اتصال مستقیم به `ProductVariant`؛ قیمت در سبد ذخیره نمی‌شود و داینامیک محاسبه می‌گردد.
| فیلد | نوع | توضیحات |
|---|---|---|
| `cart` | `ForeignKey(Cart, on_delete=CASCADE, related_name='items')` | سبد خرید |
| `variant` | `ForeignKey('products.ProductVariant', on_delete=PROTECT, related_name='cart_items')` | تنوع کالای انتخابی |
| `quantity` | `PositiveIntegerField(default=1)` | تعداد انتخابی خریدار |
- **قیود DB:**
  - `UniqueConstraint(fields=['cart', 'variant'], name='unique_cart_variant')`
  - `CheckConstraint(condition=Q(quantity__gte=1), name='cart_item_qty_gte_1')`

---

### ۳-۶. روش‌ها و مناطق ارسال (`apps.shipping`)

#### ۱. مدل `Province` (استان‌های کشور — ۳۱ استان استاندارد)
| فیلد | نوع | توضیحات |
|---|---|---|
| `name` | `CharField(max_length=100, unique=True)` | نام رسمی استان |
| `code` | `CharField(max_length=10, unique=True)` | کد استاندارد استان |
| `is_active` | `BooleanField(default=True)` | فعال بودن |

#### ۲. مدل `City` (شهرهای کشور)
| فیلد | نوع | توضیحات |
|---|---|---|
| `province` | `ForeignKey(Province, on_delete=PROTECT, related_name='cities')` | استان والد |
| `name` | `CharField(max_length=100)` | نام شهر |
| `is_active` | `BooleanField(default=True)` | امکان ارسال |
- **قیود DB:** `UniqueConstraint(fields=['province', 'name'], name='unique_province_city')`

#### ۳. مدل `ShippingMethod` (روش ارسال)
| فیلد | نوع | توضیحات |
|---|---|---|
| `code` | `CharField(max_length=50, unique=True)` | شناسه فنی (`post_pishtaz`, `tipax`, `courier`) |
| `name` | `CharField(max_length=100)` | عنوان نمایشی |
| `cost` | `PositiveBigIntegerField(default=0)` | هزینه ارسال به تومان |
| `delivery_min_days` | `PositiveSmallIntegerField(default=1)` | حداقل روز تحویل |
| `delivery_max_days` | `PositiveSmallIntegerField(default=3)` | حداکثر روز تحویل |
| `free_over_amount` | `PositiveBigIntegerField(null=True, blank=True)` | حداقل مبلغ خرید سبد برای ارسال رایگان (D7) |
| `is_active` | `BooleanField(default=True)` | فعال بودن |
| `display_order` | `PositiveIntegerField(default=0)` | ترتیب نمایش |

---

### ۳-۷. سفارشات و انبارداری (`apps.orders`)

#### ۱. مدل `Order` (سفارش قطعی)
| فیلد | نوع | توضیحات و منطق |
|---|---|---|
| `order_number` | `CharField(max_length=32, unique=True, editable=False)` | شماره یکتا، رندوم و غیرقابل حدس (مانند: `MOJ-8A4F92C1`) |
| `checkout_token` | `CharField(max_length=64, unique=True)` | توکن یکبارمصرف تسویه (Idempotency) |
| `user` | `ForeignKey('accounts.User', on_delete=PROTECT, related_name='orders')` | خریدار |
| `status` | `CharField(max_length=30, choices=OrderStatus.choices, default='pending_payment')` | وضعیت چرخه سفارش (State Machine) |
| `recipient_name` | `CharField(max_length=150)` | اسنپ‌شات نام تحویل‌گیرنده |
| `recipient_phone` | `CharField(max_length=11)` | اسنپ‌شات تلفن تحویل‌گیرنده |
| `province_name` | `CharField(max_length=100)` | اسنپ‌شات استان |
| `city_name` | `CharField(max_length=100)` | اسنپ‌شات شهر |
| `address_line` | `TextField()` | اسنپ‌شات نشانی پستی |
| `postal_code` | `CharField(max_length=10)` | اسنپ‌شات کد پستی |
| `shipping_method` | `ForeignKey('shipping.ShippingMethod', on_delete=PROTECT)` | روش ارسال |
| `shipping_method_name` | `CharField(max_length=100)` | اسنپ‌شات روش ارسال |
| `shipping_cost` | `PositiveBigIntegerField(default=0)` | هزینه ارسال ثبت‌شده به تومان |
| `subtotal` | `PositiveBigIntegerField()` | جمع کل مبالغ اقلام (تومان) |
| `total` | `PositiveBigIntegerField()` | مبلغ نهایی پرداختی (`subtotal + shipping_cost`) |
| `reserved_until` | `DateTimeField()` | مهلت ۳۰ دقیقه‌ای رزرو موجودی |
| `customer_note` | `TextField(blank=True)` | یادداشت کاربر |
| `admin_note` | `TextField(blank=True)` | یادداشت ادمین |
- **وضعیت‌های مجاز (`OrderStatus`):**
  - `pending_payment`, `paid`, `processing`, `shipped`, `delivered`, `cancelled`, `expired`, `payment_review_required`
- **قیود DB:**
  - `CheckConstraint(condition=Q(total__gte=0), name='order_positive_total')`
- **ایندکس‌ها:**
  - `['user', 'status']`
  - `['status', 'reserved_until']`

#### ۲. مدل `OrderLine` (اقلام قطعی سفارش)
> **نکته محوری:** اتصال به `ProductVariant` به همراه Snapshot کامل از عنوان محصول والد، نام تنوع (رنگ/نوع)، و SKU.
| فیلد | نوع | توضیحات |
|---|---|---|
| `order` | `ForeignKey(Order, on_delete=CASCADE, related_name='lines')` | سفارش والد |
| `variant` | `ForeignKey('products.ProductVariant', on_delete=PROTECT, related_name='order_lines')` | تنوع کالای خریداری‌شده |
| `product_title_snapshot` | `CharField(max_length=255)` | **اسنپ‌شات عنوان محصول والد** در لحظه خرید |
| `variant_name_snapshot` | `CharField(max_length=100)` | **اسنپ‌شات نام تنوع (رنگ/نوع)** در لحظه خرید |
| `sku_snapshot` | `CharField(max_length=64)` | **اسنپ‌شات کد SKU** در لحظه خرید |
| `unit_price` | `PositiveBigIntegerField()` | قیمت واحد قطعی در لحظه ثبت سفارش |
| `price_source` | `CharField(max_length=20, choices=['retail', 'group_tier', 'sale', 'customer'])` | منبع قیمت‌گذاری تعیین‌شده |
| `quantity` | `PositiveIntegerField()` | تعداد |
| `line_total` | `PositiveBigIntegerField()` | مبلغ کل سطر (`unit_price * quantity`) |
- **قیود DB:**
  - `CheckConstraint(condition=Q(quantity__gte=1), name='orderline_qty_gte_1')`

#### ۳. مدل `StockMovement` (تاریخچه گردش انبار / Idempotent Stock Ledger)
> **نکته محوری:** اتصال به `ProductVariant` و قید یکتایی سخت روی `(order, variant, reason)` جهت تضمین کامل Idempotency.
| فیلد | نوع | توضیحات |
|---|---|---|
| `variant` | `ForeignKey('products.ProductVariant', on_delete=PROTECT, related_name='stock_movements')` | تنوع کالای مربوطه |
| `order` | `ForeignKey(Order, on_delete=PROTECT, null=True, blank=True, related_name='stock_movements')` | سفارش مربوطه |
| `delta` | `IntegerField()` | تغییر موجودی (منفی = رزرو، مثبت = آزادسازی/برگشت) |
| `reason` | `CharField(max_length=40, choices=StockReason.choices)` | دلیل حرکت (`order_reserved`, `order_cancelled`, `order_expired`, `manual_adjustment`) |
| `note` | `CharField(max_length=255, blank=True)` | یادداشت دستی انبارگردانی |
- **قید حیاتی DB جهت تضمین Idempotency:**
  - `UniqueConstraint(fields=['order', 'variant', 'reason'], name='unique_stock_movement_per_order_variant_reason')`

---

### ۳-۸. درگاه‌های مالی و تراکنش‌ها (`apps.payments`)

#### ۱. مدل `Payment` (تراکنش پرداخت)
| فیلد | نوع | توضیحات و قیود |
|---|---|---|
| `order` | `ForeignKey('orders.Order', on_delete=PROTECT, related_name='payments')` | ارتباط ForeignKey (نه OneToOne) برای پشتیبانی از Retry پرداخت |
| `authority` | `CharField(max_length=64, unique=True, null=True, blank=True, db_index=True)` | شناسه پیگیری یکتای درگاه |
| `ref_id` | `CharField(max_length=64, blank=True, default='')` | شماره مرجع بانکی موفق |
| `amount_toman` | `PositiveBigIntegerField()` | مبلغ تراکنش به تومان |
| `status` | `CharField(max_length=20, choices=PaymentStatus.choices, default='initiated')` | وضعیت تراکنش (`initiated`, `redirected`, `verifying`, `verified`, `failed`, `cancelled`, `unknown`) |
| `verify_started_at` | `DateTimeField(null=True, blank=True)` | زمان آغاز استعلام تایید |
| `card_pan` | `CharField(max_length=30, blank=True, default='')` | شماره کارت ماسک‌شده ارسالی شاپرک |
| `error_code` | `CharField(max_length=20, blank=True, default='')` | کد خطای درگاه |
| `error_message` | `TextField(blank=True, default='')` | پیام خطای درگاه |
| `verified_at` | `DateTimeField(null=True, blank=True)` | زمان تایید موفق |
| `raw_request` | `JSONField(default=dict, blank=True)` | لاگ درخواست بدون مقادیر محرمانه |
| `raw_response` | `JSONField(default=dict, blank=True)` | لاگ پاسخ درگاه |
- **قید تک‌پرداخت فعال در هر لحظه:**
  - `UniqueConstraint(fields=['order'], condition=Q(status__in=['initiated', 'redirected', 'verifying', 'unknown']), name='unique_active_payment_per_order')`

---

## ۴. ماتریس جامع کلیدهای خارجی (Foreign Keys)، رفتار `on_delete` و ایندکس‌ها

این جدول تمامی کلیدهای خارجی کل سیستم را فهرست و دلیل انتخاب `on_delete` و وضعیت ایندکس هر یک را به صراحت مشخص می‌کند:

| مدل مبدأ | فیلد کلید خارجی | مدل مقصد | رفتار `on_delete` | دلیل انتخاب معماری | ایندکس و وضعیت جستجو |
|---|---|---|---|---|---|
| `accounts.Address` | `user` | `accounts.User` | `CASCADE` | آدرس‌های دفترچه با حذف کاربر پاک می‌شوند (سفارشات snapshot مستقل دارند) | بله (`db_index=True` خودکار جنگو + ایندکس ترکیبی با `is_default`) |
| `accounts.Address` | `province` | `shipping.Province` | `PROTECT` | حذف فیزیکی استانی که آدرس به آن متصل است نباید ممکن باشد | بله (`db_index=True` خودکار) |
| `accounts.Address` | `city` | `shipping.City` | `PROTECT` | حذف فیزیکی شهری که آدرس به آن متصل است نباید ممکن باشد | بله (`db_index=True` خودکار) |
| `accounts.WholesaleApplication` | `user` | `accounts.User` | `CASCADE` | درخواست همکاری متعلق به کاربر است و با حذف او حذف می‌شود | بله (`db_index=True` خودکار + قید یکتایی شرطی) |
| `accounts.WholesaleApplication` | `reviewed_by` | `accounts.User` | `SET_NULL` | با حذف ادمین بررسی‌کننده، سوابق تأیید درخواست دست‌نخورده می‌ماند | بله (`db_index=True` خودکار) |
| `products.Category` | `parent` | `products.Category` | `CASCADE` | دسته‌های فرعی با حذف دسته والد حذف می‌شوند | بله (`db_index=True` خودکار) |
| `products.PhoneModel` | `brand` | `products.PhoneBrand` | `PROTECT` | برندی که مدل فعال دارد نباید حذف فیزیکی شود | بله (`db_index=True` خودکار + ایندکس ترکیبی با `name_en`) |
| `products.Product` | `category` | `products.Category` | `PROTECT` | دسته‌ای که محصول به آن متصل است نباید تصادفاً حذف شود | بله (`db_index=True` خودکار + ایندکس ترکیبی با `is_active`) |
| `products.ProductVariant` | `product` | `products.Product` | `CASCADE` | تنوع‌ها اجزای ذاتی محصول والدند و با حذف محصول حذف می‌شوند | بله (`db_index=True` خودکار + ایندکس ترکیبی با `is_default`) |
| `products.ProductImage` | `product` | `products.Product` | `CASCADE` | تصاویر متعلق به محصولند و با حذف محصول پاک می‌شوند | بله (`db_index=True` خودکار) |
| `products.ProductImage` | `variant` | `products.ProductVariant` | `SET_NULL` | با حذف یک تنوع، تصویر مربوطه به عنوان تصویر عمومی محصول باقی می‌ماند | بله (`db_index=True` خودکار) |
| `products.ProductCompatibility` | `product` | `products.Product` | `CASCADE` | رکوردهای سازگاری متعلق به محصولند و با حذف آن پاک می‌شوند | بله (`db_index=True` خودکار + قید یکتایی ترکیبی) |
| `products.ProductCompatibility` | `phone_model` | `products.PhoneModel` | `PROTECT` | مدلی که محصول به آن متصل است نباید بدون ابطال سازگاری حذف شود | بله (`db_index=True` خودکار) |
| `pricing.GroupPrice` | `variant` | `products.ProductVariant` | `CASCADE` | قیمت‌های پلکانی متعلق به تنوع کالا هستند و با حذف آن حذف می‌شوند | بله (`db_index=True` خودکار + قید یکتایی ترکیبی) |
| `pricing.CustomerPrice` | `variant` | `products.ProductVariant` | `CASCADE` | قیمت اختصاصی متعلق به تنوع است | بله (`db_index=True` خودکار + ایندکس ترکیبی با `user`) |
| `pricing.CustomerPrice` | `user` | `accounts.User` | `CASCADE` | قیمت اختصاصی با حذف کاربر متناظر پاک می‌شود | بله (`db_index=True` خودکار) |
| `pricing.SalePrice` | `variant` | `products.ProductVariant` | `CASCADE` | حراج متعلق به تنوع است و با حذف آن پاک می‌شود | بله (`db_index=True` خودکار + ایندکس ترکیبی تاریخ‌ها) |
| `cart.Cart` | `user` | `accounts.User` | `CASCADE` | سبد باز کاربر با حذف کاربر پاک می‌شود | بله (`db_index=True` خودکار) |
| `cart.CartItem` | `cart` | `cart.Cart` | `CASCADE` | اقلام سبد با حذف سبد پاک می‌شوند | بله (`db_index=True` خودکار + قید یکتایی ترکیبی) |
| `cart.CartItem` | `variant` | `products.ProductVariant` | `PROTECT` | تنوعی که در سبد خرید فعالی قرار دارد نباید بدون خالی شدن سبد حذف شود | بله (`db_index=True` خودکار) |
| `shipping.City` | `province` | `shipping.Province` | `PROTECT` | استان دارای شهر نباید حذف شود | بله (`db_index=True` خودکار + قید یکتایی ترکیبی) |
| `orders.Order` | `user` | `accounts.User` | `PROTECT` | **حفظ سوابق مالی و مالیاتی:** کاربری که سفارش دارد هرگز حذف فیزیکی نمی‌شود | بله (`db_index=True` خودکار + ایندکس ترکیبی با `status`) |
| `orders.Order` | `shipping_method` | `shipping.ShippingMethod` | `PROTECT` | روش ارسالی که سفارش با آن ثبت شده نباید حذف فیزیکی شود | بله (`db_index=True` خودکار) |
| `orders.OrderLine` | `order` | `orders.Order` | `CASCADE` | اقلام سفارش بخشی از والدند و حذف مدیریت‌شده سفارش کل سطرها را پاک می‌کند | بله (`db_index=True` خودکار) |
| `orders.OrderLine` | `variant` | `products.ProductVariant` | `PROTECT` | تنوعی که سفارش روی آن ثبت شده به عنوان مدرک انبارداری و فروش قفل می‌شود | بله (`db_index=True` خودکار) |
| `orders.StockMovement` | `variant` | `products.ProductVariant` | `PROTECT` | سوابق ردگیری انبار هرگز نباید با حذف کالا از بین بروند | بله (`db_index=True` خودکار + قید یکتایی ترکیبی) |
| `orders.StockMovement` | `order` | `orders.Order` | `PROTECT` | ردیف سند انبار سفارش نباید حذف شود | بله (`db_index=True` خودکار + قید یکتایی با `variant` و `reason`) |
| `payments.Payment` | `order` | `orders.Order` | `PROTECT` | سابقه تراکنش بانکی هرگز با حذف اتفاقی سفارش نباید از بین برود | بله (`db_index=True` خودکار + قید شرطی تراکنش فعال) |
