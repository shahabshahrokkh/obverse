# طراحی جامع پایگاه داده SHABSHAH / OBVERSE (DATABASE_DESIGN.md)

نسخه: ۲.۰ (به‌روزرسانی برای دامنه پوشاک، Lookbook و تغییرات استقرار `71d8341`)  
تاریخ: ۱۴۰۵/۰۹/۲۰  
موتور دیتابیس: PostgreSQL 15–18 (Encoding: UTF-8, Collation: en_US.utf8)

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

    BrandCollab ||--o{ Product : "collaborates"
    Season ||--o{ Product : "collections"
    BrandCollab ||--o{ Look : "features"
    Season ||--o{ Look : "tags"
    Look ||--o{ LookHotspot : "has_hotspots"
    Product ||--o{ LookHotspot : "tagged_in"
    Category ||--o{ Category : "parent/child"

    Product ||--o{ ProductVariant : "has_variants"
    Product ||--o{ ProductImage : "has_images"
    ProductVariant ||--o{ ProductImage : "variant_images"
    Category ||--o{ Product : "classifies"

    ProductVariant ||--o{ GroupPrice : "priced_for_group"
    ProductVariant ||--o{ CustomerPrice : "priced_for_user"
    ProductVariant ||--o{ SalePrice : "discounted"

    Cart ||--o{ CartItem : "contains"
    ProductVariant ||--o{ CartItem : "selected_variant"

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

### ۳-۳. کاتالوگ پوشاک و Lookbook (`apps.products`)

#### ۱. مدل `Category` (دسته‌بندی درختی)
| فیلد | نوع | توضیحات |
|---|---|---|
| `name` | `CharField(max_length=100)` | عنوان دسته |
| `slug` | `SlugField(max_length=120, unique=True, allow_unicode=True)` | اسلاگ یکتا |
| `parent` | `ForeignKey('self', on_delete=CASCADE, null=True, blank=True, related_name='children')` | دسته والد |
| `is_active` | `BooleanField(default=True)` | نمایش در سایت |
| `display_order` | `PositiveIntegerField(default=0)` | ترتیب نمایش |

#### ۲. مدل `BrandCollab` (برند / همکاری طراحی)
| فیلد | نوع | توضیحات |
|---|---|---|
| `name` | `CharField(max_length=120)` | نام فارسی همکاری / برند |
| `name_en` | `CharField(max_length=120)` | نام انگلیسی (مثل `Asker × KODA`) |
| `wordmark` | `CharField(max_length=150, blank=True, default='')` | متن پس‌زمینه Lookbook (در صورت خالی بودن `name_en.upper()`) |
| `slug` | `SlugField(max_length=140, unique=True, allow_unicode=True)` | اسلاگ |
| `is_active` | `BooleanField(default=True)` | وضعیت فعال |
| `display_order` | `PositiveIntegerField(default=0)` | اولویت نمایش |

#### ۳. مدل `Season` (فصل / کالکشن)
| فیلد | نوع | توضیحات |
|---|---|---|
| `name` | `CharField(max_length=100)` | نام فصل / کالکشن |
| `code` | `CharField(max_length=30, unique=True)` | کد فصل (`AW26`, `SS27`) |
| `slug` | `SlugField(max_length=120, unique=True, allow_unicode=True)` | اسلاگ |
| `is_active` | `BooleanField(default=True)` | وضعیت فعال |
| `display_order` | `PositiveIntegerField(default=0)` | اولویت نمایش |

#### ۴. مدل `Product` (کالای پایه پوشاک / کاتالوگ)
| فیلد | نوع | توضیحات و قیود |
|---|---|---|
| `category` | `ForeignKey(Category, on_delete=PROTECT, related_name='products')` | دسته‌بندی اصلی |
| `brand_collab` | `ForeignKey(BrandCollab, on_delete=PROTECT, null=True, blank=True, related_name='products')` | برند یا همکاری مرتبط |
| `season` | `ForeignKey(Season, on_delete=PROTECT, null=True, blank=True, related_name='products')` | فصل / کالکشن |
| `code` | `CharField(max_length=40, blank=True, default='', db_index=True)` | کد مدل (مثلاً `AK 07`) |
| `title` | `CharField(max_length=255)` | عنوان کالا |
| `slug` | `SlugField(max_length=280, unique=True, allow_unicode=True)` | اسلاگ یکتا (با پشتیبانی مسیر یونیکد فارسی در URL) |
| `base_retail_price` | `PositiveBigIntegerField()` | قیمت پایه خرده‌فروشی (تومان) |
| `description` | `TextField(blank=True)` | توضیحات محصول |
| `composition` | `TextField(blank=True, default='')` | جنس و ترکیب پارچه |
| `fit_care` | `TextField(blank=True, default='')` | قواره و راهنمای شست‌وشو |
| `size_guide` | `TextField(blank=True, default='')` | راهنمای سایز |
| `specs` | `JSONField(default=dict, blank=True)` | مشخصات تکمیلی |
| `is_active` | `BooleanField(default=True)` | فعال بودن در کاتالوگ |
| `is_published` | `BooleanField(default=True)` | انتشار عمومی در فروشگاه و سبد خرید |
| `search_text` | `TextField(blank=True, default='', editable=False)` | متن نرمال‌شده جستجوی فارسی (`Product.build_search_text`) |
- **قیود DB:**
  - `CheckConstraint(condition=Q(base_retail_price__gte=0), name='product_positive_base_price')`
- **ایندکس‌ها:**
  - `GinIndex(fields=['search_text'], opclasses=['gin_trgm_ops'], name='product_search_trgm_idx')`
  - `['category', 'is_active', 'is_published']`، `['brand_collab', 'season', 'is_active']`

#### ۵. مدل `ProductVariant` (ماتریس رنگ × سایز - D10)
> **نکته محوری:** برای محصولات بدون تنوع، دقیقاً یک تنوع با `is_default=True` و `name='پیش‌فرض'` ساخته می‌شود.
| فیلد | نوع | توضیحات و قیود |
|---|---|---|
| `product` | `ForeignKey(Product, on_delete=CASCADE, related_name='variants')` | محصول والد |
| `name` | `CharField(max_length=100, blank=True)` | نام ترکیبی تنوع (`رنگ / سایز` یا پیش‌فرض) |
| `color_name` | `CharField(max_length=60, blank=True, default='', db_index=True)` | نام رنگ (مثلاً: مشکی، ذغالی، استخوانی) |
| `color_code` | `CharField(max_length=20, blank=True, default='')` | کد هگز رنگ (`#1d1d1d`) |
| `size` | `CharField(max_length=20, blank=True, default='', db_index=True)` | سایز (`S`, `M`, `L`, `XL`, `۴۲`, ...) |
| `sku` | `CharField(max_length=64, unique=True, db_index=True)` | شناسه انبارداری یکتا (SKU) |
| `price_override` | `PositiveBigIntegerField(null=True, blank=True)` | قیمت ویژه این تنوع (در صورت خالی بودن از `base_retail_price` استفاده می‌شود) |
| `stock` | `PositiveIntegerField(default=0)` | موجودی انبار مستقل این ترکیب رنگ و سایز |
| `is_default` | `BooleanField(default=False)` | تنوع پیش‌فرض برای نمایش اولیه |
| `is_active` | `BooleanField(default=True)` | فعال بودن تنوع |
- **قیود DB:**
  - `CheckConstraint(condition=Q(stock__gte=0), name='variant_non_negative_stock')`
  - `CheckConstraint(condition=Q(price_override__isnull=True) | Q(price_override__gte=0), name='variant_positive_override_price')`
  - `UniqueConstraint(fields=['product', 'color_name', 'size'], condition=~Q(color_name='', size=''), name='unique_product_color_size')`
- **ایندکس‌ها:** `['product', 'is_active', 'is_default']`، `['product', 'color_name', 'size']`

#### ۶. مدل `ProductImage` (تصاویر کالا و گالری رنگ)
| فیلد | نوع | توضیحات |
|---|---|---|
| `product` | `ForeignKey(Product, on_delete=CASCADE, related_name='images')` | کالای مربوطه |
| `variant` | `ForeignKey(ProductVariant, on_delete=SET_NULL, null=True, blank=True, related_name='images')` | اتصال اختیاری تصویر به تنوع خاص |
| `color_name` | `CharField(max_length=60, blank=True, default='')` | نام رنگ مرتبط برای تغییر تصویر هنگام انتخاب رنگ |
| `image` | `ImageField(upload_to='products/%Y/%m/')` | تصویر |
| `alt_text` | `CharField(max_length=200, blank=True)` | متن جایگزین تصویر |
| `is_main` | `BooleanField(default=False)` | تصویر اصلی |
| `display_order` | `PositiveIntegerField(default=0)` | ترتیب چینش |

#### ۷. مدل `Look` (اسلاید تمام‌صفحه Lookbook)
| فیلد | نوع | توضیحات و قیود |
|---|---|---|
| `collab` | `ForeignKey(BrandCollab, on_delete=PROTECT, related_name='looks')` | همکاری / برند لوک |
| `season` | `ForeignKey(Season, on_delete=PROTECT, null=True, blank=True, related_name='looks')` | فصل / کالکشن |
| `title` | `CharField(max_length=150)` | عنوان اسلاید لوک |
| `slug` | `SlugField(max_length=160, unique=True, allow_unicode=True)` | اسلاگ یکتا |
| `image` | `ImageField(upload_to='looks/%Y/%m/', blank=True, null=True)` | تصویر شفاف آپلودی |
| `image_url` | `URLField(max_length=600, blank=True, default='')` | لینک تصویر شفاف خارجی |
| `box_x0`, `box_y0`, `box_x1`, `box_y1` | `FloatField()` | مختصات نرمال‌شده کادر سوژه (`0..1`) با قیود `look_valid_box_x` و `look_valid_box_y` |
| `display_order` | `PositiveIntegerField(default=1, db_index=True)` | ترتیب نمایش در اسلایدر |
| `is_active` | `BooleanField(default=True)` | فعال بودن اسلاید |

#### ۸. مدل `LookHotspot` (نقاط خریدنی روی تصویر Lookbook)
| فیلد | نوع | توضیحات و قیود |
|---|---|---|
| `look` | `ForeignKey(Look, on_delete=CASCADE, related_name='hotspots')` | لوک والد |
| `product` | `ForeignKey(Product, on_delete=PROTECT, related_name='look_hotspots')` | محصول متصل به هات‌اسپات |
| `x`, `y` | `FloatField()` | مختصات نسبی روی تصویر (`0..1`) با قید `hotspot_valid_coordinates` |
| `preferred_side` | `CharField(max_length=10, choices=['left', 'right'], default='left')` | جهت پیش‌فرض باز شدن تگ |
| `crop_zoom` | `FloatField(default=2.6)` | ضریب زوم کراپ در Quick-View و سبد خرید (`crop_zoom >= 1.0`) |
| `display_order` | `PositiveIntegerField(default=0)` | ترتیب نمایش |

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
  - `UniqueConstraint(fields=['user'], condition=Q(status='open'), name='unique_open_cart_per_user')`
  - `UniqueConstraint(fields=['session_key'], condition=Q(status='open'), name='unique_open_cart_per_session')`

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
| `delivery_max_days` | `PositiveSmallIntegerField(default=5)` | حداکثر روز تحویل |
| `free_over_amount` | `PositiveBigIntegerField(null=True, blank=True)` | حداقل مبلغ خرید سبد برای ارسال رایگان (D7) |
| `is_active` | `BooleanField(default=True)` | فعال بودن |
| `display_order` | `PositiveIntegerField(default=0)` | ترتیب نمایش |

---

### ۳-۷. سفارشات و انبارداری (`apps.orders`)

#### ۱. مدل `Order` (سفارش قطعی)
| فیلد | نوع | توضیحات و منطق |
|---|---|---|
| `order_number` | `CharField(max_length=25, unique=True, editable=False)` | شماره یکتا، رندوم و غیرقابل حدس (الگوی جدید: `SH-YYMMDD-XXXXXX`؛ سفارش‌های قبلی `MJ-` معتبر باقی می‌مانند) |
| `checkout_token` | `CharField(max_length=64, unique=True, editable=False)` | توکن یکبارمصرف تسویه (Idempotency پیش از بررسی وضعیت سبد) |
| `user` | `ForeignKey('accounts.User', on_delete=PROTECT, related_name='orders')` | خریدار |
| `status` | `CharField(max_length=30, choices=OrderStatus.choices, default='pending_payment')` | وضعیت چرخه سفارش (State Machine) |
| `recipient_name` | `CharField(max_length=150)` | اسنپ‌شات نام تحویل‌گیرنده |
| `recipient_phone` | `CharField(max_length=11)` | اسنپ‌شات تلفن تحویل‌گیرنده |
| `province_name` | `CharField(max_length=100)` | اسنپ‌شات استان |
| `city_name` | `CharField(max_length=100)` | اسنپ‌شات شهر |
| `address_line` | `TextField()` | اسنپ‌شات نشانی پستی |
| `postal_code` | `CharField(max_length=10)` | اسنپ‌شات کد پستی |
| `shipping_method_code` | `CharField(max_length=50, blank=True)` | اسنپ‌شات کد روش ارسال |
| `shipping_method_name` | `CharField(max_length=150, blank=True)` | اسنپ‌شات نام روش ارسال |
| `shipping_cost` | `PositiveBigIntegerField(default=0)` | هزینه ارسال ثبت‌شده به تومان |
| `subtotal` | `PositiveBigIntegerField()` | جمع کل مبالغ اقلام (تومان) |
| `total` | `PositiveBigIntegerField()` | مبلغ نهایی پرداختی (`subtotal + shipping_cost`) |
| `reserved_until` | `DateTimeField(null=True, blank=True)` | مهلت ۳۰ دقیقه‌ای رزرو موجودی |
| `admin_notes` | `TextField(blank=True)` | یادداشت مدیریت |
- **وضعیت‌های مجاز (`OrderStatus`):**
  - `pending_payment`, `paid`, `processing`, `shipped`, `delivered`, `cancelled`, `expired`, `payment_review_required`
- **ایندکس‌ها:**
  - `['user', 'status']`
  - `['status', 'reserved_until']` (`order_status_reserved_idx`)

#### ۲. مدل `OrderLine` (اقلام قطعی سفارش)
> **نکته محوری:** اتصال به `ProductVariant` به همراه Snapshot کامل از عنوان محصول والد، نام تنوع، رنگ، سایز و SKU.
| فیلد | نوع | توضیحات |
|---|---|---|
| `order` | `ForeignKey(Order, on_delete=CASCADE, related_name='lines')` | سفارش والد |
| `variant` | `ForeignKey('products.ProductVariant', on_delete=PROTECT, related_name='order_lines')` | تنوع کالای خریداری‌شده |
| `product_title_snapshot` | `CharField(max_length=255)` | **اسنپ‌شات عنوان محصول والد** در لحظه خرید |
| `variant_name_snapshot` | `CharField(max_length=100)` | **اسنپ‌شات نام تنوع** در لحظه خرید |
| `sku_snapshot` | `CharField(max_length=64)` | **اسنپ‌شات کد SKU** در لحظه خرید |
| `color_snapshot` | `CharField(max_length=20, blank=True)` | اسنپ‌شات کد رنگ |
| `color_name_snapshot` | `CharField(max_length=60, blank=True, default='')` | اسنپ‌شات نام رنگ |
| `size_snapshot` | `CharField(max_length=20, blank=True, default='')` | اسنپ‌شات سایز |
| `unit_price` | `PositiveBigIntegerField()` | قیمت واحد قطعی در لحظه ثبت سفارش |
| `price_source` | `CharField(max_length=20, choices=['retail', 'group_tier', 'sale', 'customer'])` | منبع قیمت‌گذاری تعیین‌شده |
| `quantity` | `PositiveIntegerField()` | تعداد |
| `line_total` | `PositiveBigIntegerField()` | مبلغ کل سطر (`unit_price * quantity`) |
- **قیود DB:**
  - `CheckConstraint(condition=Q(quantity__gte=1), name='orderline_qty_gte_1')`
  - `CheckConstraint(condition=Q(unit_price__gte=0), name='orderline_price_non_negative')`

#### ۳. مدل `StockMovement` (تاریخچه گردش انبار / Idempotent Stock Ledger)
> **نکته محوری:** اتصال به `ProductVariant` و قید یکتایی سخت روی `(order, variant, reason)` جهت تضمین کامل Idempotency.
| فیلد | نوع | توضیحات |
|---|---|---|
| `variant` | `ForeignKey('products.ProductVariant', on_delete=PROTECT, related_name='stock_movements')` | تنوع کالای مربوطه |
| `order` | `ForeignKey(Order, on_delete=SET_NULL, null=True, blank=True, related_name='stock_movements')` | سفارش مرتبط |
| `delta` | `IntegerField()` | تغییر موجودی (منفی = رزرو، مثبت = آزادسازی/برگشت) |
| `reason` | `CharField(max_length=30, choices=StockMovementReason.choices)` | دلیل حرکت (`reserve`, `release`, `admin_adjust`) |
| `note` | `CharField(max_length=255, blank=True)` | یادداشت دستی انبارگردانی |
- **قید حیاتی DB جهت تضمین Idempotency:**
  - `UniqueConstraint(fields=['order', 'variant', 'reason'], name='unique_stock_movement_per_order_variant_reason')`

---

### ۳-۸. درگاه‌های مالی و تراکنش‌ها (`apps.payments`)

#### ۱. مدل `Payment` (تراکنش پرداخت)
| فیلد | نوع | توضیحات و قیود |
|---|---|---|
| `order` | `ForeignKey('orders.Order', on_delete=PROTECT, related_name='payments')` | ارتباط ForeignKey (نه OneToOne) برای پشتیبانی از Retry پرداخت |
| `authority` | `CharField(max_length=100, unique=True, null=True, blank=True, db_index=True)` | شناسه پیگیری یکتای درگاه |
| `ref_id` | `CharField(max_length=100, blank=True, db_index=True)` | شماره مرجع بانکی موفق |
| `amount_toman` | `PositiveBigIntegerField()` | مبلغ تراکنش به تومان |
| `status` | `CharField(max_length=20, choices=PaymentStatus.choices, default='initiated')` | وضعیت تراکنش (`initiated`, `redirected`, `verifying`, `verified`, `failed`, `cancelled`, `unknown`) |
| `verify_started_at` | `DateTimeField(null=True, blank=True)` | زمان آغاز استعلام تایید |
| `card_pan` | `CharField(max_length=25, blank=True)` | شماره کارت ماسک‌شده ارسالی شاپرک |
| `card_hash` | `CharField(max_length=100, blank=True)` | هش کارت بانکی |
| `error_code` | `IntegerField(null=True, blank=True)` | کد خطای درگاه |
| `error_message` | `TextField(blank=True)` | پیام خطای درگاه |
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
| `products.Product` | `category` | `products.Category` | `PROTECT` | دسته‌ای که محصول به آن متصل است نباید تصادفاً حذف شود | بله (`db_index=True` خودکار + ایندکس ترکیبی با `is_active`) |
| `products.Product` | `brand_collab` | `products.BrandCollab` | `PROTECT` | برند/همکاری دارای محصول نباید تصادفاً حذف شود | بله (`db_index=True` خودکار + ایندکس با `season`) |
| `products.Product` | `season` | `products.Season` | `PROTECT` | فصل/کالکشن دارای محصول نباید حذف شود | بله (`db_index=True` خودکار) |
| `products.ProductVariant` | `product` | `products.Product` | `CASCADE` | تنوع‌ها اجزای ذاتی محصول والدند و با حذف محصول حذف می‌شوند | بله (`db_index=True` خودکار + ایندکس ترکیبی با `color_name`, `size`) |
| `products.ProductImage` | `product` | `products.Product` | `CASCADE` | تصاویر متعلق به محصولند و با حذف محصول پاک می‌شوند | بله (`db_index=True` خودکار) |
| `products.ProductImage` | `variant` | `products.ProductVariant` | `SET_NULL` | با حذف یک تنوع، تصویر مربوطه به عنوان تصویر عمومی محصول باقی می‌ماند | بله (`db_index=True` خودکار) |
| `products.Look` | `collab` | `products.BrandCollab` | `PROTECT` | همکاری متصل به اسلاید لوک‌بوک نباید تصادفاً حذف شود | بله (`db_index=True` خودکار) |
| `products.Look` | `season` | `products.Season` | `PROTECT` | فصل متصل به لوک نباید حذف شود | بله (`db_index=True` خودکار) |
| `products.LookHotspot` | `look` | `products.Look` | `CASCADE` | نقاط خرید متعلق به اسلاید لوک‌اند و با حذف لوک پاک می‌شوند | بله (`db_index=True` خودکار) |
| `products.LookHotspot` | `product` | `products.Product` | `PROTECT` | محصول متصل به هات‌اسپات تا زمان حذف هات‌اسپات محافظت می‌شود | بله (`db_index=True` خودکار) |
| `pricing.GroupPrice` | `variant` | `products.ProductVariant` | `CASCADE` | قیمت‌های پلکانی متعلق به تنوع کالا هستند و با حذف آن حذف می‌شوند | بله (`db_index=True` خودکار + قید یکتایی ترکیبی) |
| `pricing.CustomerPrice` | `variant` | `products.ProductVariant` | `CASCADE` | قیمت اختصاصی متعلق به تنوع است | بله (`db_index=True` خودکار + ایندکس ترکیبی با `user`) |
| `pricing.CustomerPrice` | `user` | `accounts.User` | `CASCADE` | قیمت اختصاصی با حذف کاربر متناظر پاک می‌شود | بله (`db_index=True` خودکار) |
| `pricing.SalePrice` | `variant` | `products.ProductVariant` | `CASCADE` | حراج متعلق به تنوع است و با حذف آن پاک می‌شود | بله (`db_index=True` خودکار + ایندکس ترکیبی تاریخ‌ها) |
| `cart.Cart` | `user` | `accounts.User` | `CASCADE` | سبد باز کاربر با حذف کاربر پاک می‌شود | بله (`db_index=True` خودکار) |
| `cart.CartItem` | `cart` | `cart.Cart` | `CASCADE` | اقلام سبد با حذف سبد پاک می‌شوند | بله (`db_index=True` خودکار + قید یکتایی ترکیبی) |
| `cart.CartItem` | `variant` | `products.ProductVariant` | `PROTECT` | تنوعی که در سبد خرید فعالی قرار دارد نباید بدون خالی شدن سبد حذف شود | بله (`db_index=True` خودکار) |
| `shipping.City` | `province` | `shipping.Province` | `PROTECT` | استان دارای شهر نباید حذف شود | بله (`db_index=True` خودکار + قید یکتایی ترکیبی) |
| `orders.Order` | `user` | `accounts.User` | `PROTECT` | **حفظ سوابق مالی و مالیاتی:** کاربری که سفارش دارد هرگز حذف فیزیکی نمی‌شود | بله (`db_index=True` خودکار + ایندکس ترکیبی با `status`) |
| `orders.OrderLine` | `order` | `orders.Order` | `CASCADE` | اقلام سفارش بخشی از والدند و حذف مدیریت‌شده سفارش کل سطرها را پاک می‌کند | بله (`db_index=True` خودکار) |
| `orders.OrderLine` | `variant` | `products.ProductVariant` | `PROTECT` | تنوعی که سفارش روی آن ثبت شده به عنوان مدرک انبارداری و فروش قفل می‌شود | بله (`db_index=True` خودکار) |
| `orders.StockMovement` | `variant` | `products.ProductVariant` | `PROTECT` | سوابق ردگیری انبار هرگز نباید با حذف کالا از بین بروند | بله (`db_index=True` خودکار + ایندکس با `reason`) |
| `orders.StockMovement` | `order` | `orders.Order` | `SET_NULL` | با حفظ ردیف گردش انبار، ارجاع به سفارش نگه‌داری می‌شود | بله (`db_index=True` خودکار + قید یکتایی با `variant` و `reason`) |
| `payments.Payment` | `order` | `orders.Order` | `PROTECT` | سابقه تراکنش بانکی هرگز با حذف اتفاقی سفارش نباید از بین برود | بله (`db_index=True` خودکار + قید شرطی تراکنش فعال) |
