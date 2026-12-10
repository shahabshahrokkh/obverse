# قوانین قیمت‌گذاری SHABSHAH / OBVERSE (Pricing Rules)

**نسخه:** ۱.۱  
**تاریخ به‌روزرسانی:** ۱۴۰۵/۰۹/۲۰  
**مرجع معماری:** [`DATABASE_DESIGN.md`](../DATABASE_DESIGN.md) و [`PLAN.md`](../PLAN.md)

---

## ۱. قاعده بنیادین (D3)

> **هیچ قیمتی تحت هیچ شرایطی نباید بیشتر از قیمت Retail تنوع کالا باشد.**

- اعتبارسنجی `clean()` روی هر سه مدل `GroupPrice`، `CustomerPrice` و `SalePrice`.
- اگر داده نامعتبر در دیتابیس یافت شد (دور زدن validation): سرویس به قیمت Retail برمی‌گردد و `ERROR` لاگ می‌کند. بی‌صدا clamp نمی‌کند.

---

## ۲. نقطه واحد محاسبه قیمت

```python
PricingService.get_unit_price(variant, user, quantity) → PriceResult(unit_price, source)
```

- `source` یکی از: `'customer'`, `'group_tier'`, `'sale'`, `'retail'`
- قیمت از مرورگر **هرگز** پذیرفته نمی‌شود.
- قیمت خط سبد **هنگام نمایش/تسویه محاسبه** می‌شود و در `CartItem` ذخیره نمی‌شود.
- فقط در `OrderLine` به صورت snapshot ذخیره می‌شود (با `price_source`).

---

## ۳. الگوریتم تقدم قیمت‌ها

### مرحله ۱: قیمت اختصاصی مشتری (CustomerPrice)
- اگر برای ترکیب `(user, variant)` یک `CustomerPrice` **فعال** و **در بازه زمانی معتبر** وجود داشته باشد → **همان قیمت استفاده می‌شود** (source = `customer`).
- `CustomerPrice` **صراحتاً** همه چیز را override می‌کند.

### مرحله ۲: انتخاب کمینه از کاندیداها
اگر `CustomerPrice` فعال وجود نداشت، کاندیداها جمع‌آوری می‌شوند:

| کاندیدا | شرط فعال بودن | توضیح |
|---|---|---|
| **Retail** | همیشه | قیمت `variant.effective_price` (price_override یا base_retail_price) |
| **SalePrice** | `is_active=True` و `starts_at ≤ now ≤ ends_at` | کمترین قیمت حراجی فعال |
| **GroupPrice** | گروه مشتری = `user.customer_group` و `min_quantity ≤ quantity` | بالاترین `min_quantity` قابل اعمال (تخصصی‌ترین پله) |

→ **کمینه** قیمت از بین کاندیداها انتخاب می‌شود.

### مرحله ۳: حفاظت نهایی
- اگر قیمت انتخابی > Retail → **خطا لاگ می‌شود** و Retail برگردانده می‌شود.

---

## ۴. مثال عددی

فرض: محصول «تی‌شرت کتان سنگین» با تنوع «مشکی / M»، قیمت Retail = **۲۵۰,۰۰۰ تومان**

### قیمت‌های تعریف‌شده:

| مدل | گروه/کاربر | min_quantity | قیمت |
|---|---|---|---|
| GroupPrice | wholesale_1 | ≥1 | ۲۲۰,۰۰۰ |
| GroupPrice | wholesale_1 | ≥10 | ۲۰۰,۰۰۰ |
| GroupPrice | wholesale_2 | ≥1 | ۲۱۰,۰۰۰ |
| GroupPrice | vip | ≥1 | ۱۹۰,۰۰۰ |
| SalePrice | (عمومی) | — | ۲۱۵,۰۰۰ (فعال) |
| CustomerPrice | کاربر #42 | — | ۱۸۰,۰۰۰ (فعال) |

### نتایج محاسبه:

| کاربر | گروه | تعداد | نتیجه | source | توضیح |
|---|---|---|---|---|---|
| مهمان | — | 1 | **۲۱۵,۰۰۰** | `sale` | فقط Retail و Sale؛ کمینه = Sale |
| مهمان | — | 1 | **۲۵۰,۰۰۰** | `retail` | (اگر sale غیرفعال باشد) |
| کاربر عادی | retail | 1 | **۲۱۵,۰۰۰** | `sale` | GroupPrice retail ندارد؛ Sale فعال |
| کاربر عمده‌۱ | wholesale_1 | 5 | **۲۱۵,۰۰۰** | `sale` | min(220K, 215K_sale, 250K_retail) |
| کاربر عمده‌۱ | wholesale_1 | 15 | **۲۰۰,۰۰۰** | `group_tier` | min(200K_tier2, 215K_sale) |
| کاربر عمده‌۲ | wholesale_2 | 1 | **۲۱۰,۰۰۰** | `group_tier` | min(210K, 215K_sale) |
| کاربر VIP | vip | 1 | **۱۹۰,۰۰۰** | `group_tier` | min(190K, 215K_sale) |
| کاربر #42 | (هر گروهی) | (هر تعداد) | **۱۸۰,۰۰۰** | `customer` | CustomerPrice override |

---

## ۵. محدودیت‌ها و نکات

1. **قیمت وابسته به تعداد** است — تغییر تعداد در سبد ممکن است پله قیمتی را عوض کند.
2. قیمت اختصاصی مشتری (`CustomerPrice`) **حتی اگر از Sale بیشتر باشد** اعمال می‌شود (مادامی که ≤ Retail).
3. تغییر `base_retail_price` یا `price_override` تنوع باید بررسی شود که قیمت‌های وابسته (GroupPrice, CustomerPrice, SalePrice) را نقض نکند.
4. مهمان فقط Retail و SalePrice فعال را می‌بیند — نه GroupPrice.

