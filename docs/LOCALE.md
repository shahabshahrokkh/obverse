# گزارش لوکیل و انکودینگ دیتابیس (سوابق تست PG 18 و `pg_trgm`)

> [!NOTE]
> این گزارش مستندسازی تست عملی محیط لوکال روی دیتابیس اولیه پایه (`mojanebi_db`) است. در مخزن فعلی **SHABSHAH / OBVERSE** نام دیتابیس در `docker-compose.yml` به `shabshah_db` (کاربر `shabshah_user`) و در پروداکشن Neon به `neondb` به‌روزرسانی شده است؛ پیکربندی UTF-8 و عملکرد `pg_trgm` عیناً برقرار است.

تاریخ بررسی اولیه: ۱۴۰۵/۰۸/۱۶  
نسخه موتور: PostgreSQL 18.6 on x86_64-windows (msvc-19.44)

---

## ۱. خروجی دقیق دیتابیس `mojanebi_db`

```sql
SELECT datname, datcollate, datctype, pg_encoding_to_char(encoding) AS encoding 
FROM pg_database 
WHERE datname = 'mojanebi_db';
```

**خروجی واقعی:**
```
   datname   | datcollate |  datctype  | encoding 
-------------+------------+------------+----------
 mojanebi_db | en_US.utf8 | en_US.utf8 | UTF8
(1 row)
```

```sql
SHOW server_encoding;
SHOW client_encoding;
```

**خروجی واقعی:**
```
 server_encoding: UTF8
 client_encoding: UTF8
```

---

## ۲. خروجی تنظیمات منطقه‌ای کلاستر ویندوز (`pg_settings`)

```sql
SELECT name, setting FROM pg_settings WHERE name LIKE 'lc_%';
```

**خروجی واقعی:**
```
    name     |          setting           
-------------+----------------------------
 lc_messages | English_United States.1252
 lc_monetary | English_United States.1252
 lc_numeric  | English_United States.1252
 lc_time     | English_United States.1252
(4 rows)
```

> **نکته در PostgreSQL 18:**  
> دستور `SHOW lc_ctype;` یا `SHOW lc_collate;` در نسخه ۱۸ به صورت پارامتر GUC مجزا وجود ندارد (خروجی: `ERROR: unrecognized configuration parameter "lc_ctype"`). Collation و Ctype در سطح کاتالوگ دیتابیس (`pg_database.datcollate` و `pg_database.datctype`) نگهداری می‌شوند که هر دو مقدار `en_US.utf8` دارند.

---

## ۳. نتایج تست `pg_trgm` با متن فارسی (مرحله ۴.۲)

تاریخ تست: ۱۴۰۵/۰۸/۱۶

### ۳-۱. نتیجه تست: ✅ موفق — `pg_trgm` با فارسی به‌درستی کار می‌کند

```
English similarity('test hello', 'test hello world'):  0.647
Persian trigrams for 'قاب':                            4 trigrams ✅
Persian trigrams for 'قاب سیلیکونی':                   13 trigrams ✅
Persian similarity('قاب سیلیکونی', 'قاب سیلیکونی آیفون ۱۴'): 0.591 ✅
word_similarity('قاب', 'قاب سیلیکونی آیفون'):          1.0 ✅
LIKE '%قاب%' with GIN gin_trgm_ops:                    ✅ rows returned correctly
```

### ۳-۲. تست‌های اضافی

1. **ICU collation column** (`COLLATE "fa-IR-x-icu"`): همان نتایج مثبت (similarity = 0.591)
2. **ICU locale provider DB** (`LOCALE_PROVIDER icu ICU_LOCALE 'fa-IR'`): ایجاد موفق و نتایج تست یکسان
3. **نتیجه‌گیری:** PostgreSQL 18.6 روی ویندوز با `datlocprovider='c'` و `datctype='en_US.utf8'` تریگرام‌های فارسی/عربی را به‌درستی تولید می‌کند. نیازی به بازسازی دیتابیس با ICU نیست.

### ۳-۳. استراتژی جستجو در ۴.۲

- از `GinIndex` با `gin_trgm_ops` روی فیلد `search_text` استفاده می‌شود
- `similarity()` و `word_similarity()` هر دو با فارسی کار می‌کنند
- نرمال‌سازی فارسی (ی↔ي، ک↔ك، نیم‌فاصله) در سطح اپلیکیشن قبل از ذخیره در `search_text` اعمال می‌شود

