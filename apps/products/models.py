"""
Product catalog and Lookbook models for OBVERSE clothing store.

Includes:
- Category (tree structure with parent)
- BrandCollab (design collaborations / brands, e.g. Asker × KODA)
- Season (seasonal collections, e.g. AW26, SS27)
- Product (garment / footwear item with clothing metadata)
- ProductVariant (Color × Size matrix with independent stock and optional price override)
- ProductImage (product photos optionally linked to a color or specific variant)
- Look (editorial studio lookbook slide with transparent cut-out & subject box)
- LookHotspot (shoppable hotspot coordinates linking a Look to a Product)
"""

from django.contrib.postgres.indexes import GinIndex
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from apps.core.models import TimeStampedModel
from apps.core.text import normalize_persian


class Category(TimeStampedModel):
    """
    Product category with simple tree structure (parent/child).
    Deleting a parent cascades to its children.
    """

    name = models.CharField("نام دسته", max_length=100)
    slug = models.SlugField(
        "اسلاگ",
        max_length=120,
        unique=True,
        allow_unicode=True,
    )
    parent = models.ForeignKey(
        "self",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="children",
        verbose_name="دسته والد",
    )
    is_active = models.BooleanField("فعال", default=True)
    display_order = models.PositiveIntegerField("ترتیب نمایش", default=0)

    class Meta:
        verbose_name = "دسته‌بندی"
        verbose_name_plural = "دسته‌بندی‌ها"
        ordering = ["display_order", "name"]

    def __str__(self):
        return self.name


class BrandCollab(TimeStampedModel):
    """Fashion brand or designer collaboration (e.g. Asker × KODA)."""

    name = models.CharField("نام همکاری / برند", max_length=120)
    name_en = models.CharField("نام انگلیسی", max_length=120)
    wordmark = models.CharField(
        "متن پس‌زمینه (Wordmark)",
        max_length=150,
        blank=True,
        default="",
        help_text="در صورت خالی بودن از حروف بزرگ نام انگلیسی استفاده می‌شود",
    )
    slug = models.SlugField(
        "اسلاگ",
        max_length=140,
        unique=True,
        allow_unicode=True,
    )
    is_active = models.BooleanField("فعال", default=True)
    display_order = models.PositiveIntegerField("ترتیب نمایش", default=0)

    class Meta:
        verbose_name = "برند / همکاری"
        verbose_name_plural = "برندها و همکاری‌ها"
        ordering = ["display_order", "name"]

    def __str__(self):
        return f"{self.name} ({self.name_en})"

    @property
    def resolved_wordmark(self) -> str:
        """Return explicit wordmark or uppercase English name."""
        return (self.wordmark or self.name_en).upper()


class Season(TimeStampedModel):
    """Seasonal collection (e.g. AW26, SS27)."""

    name = models.CharField("نام فصل / کالکشن", max_length=100)
    code = models.CharField("کد فصل", max_length=30, unique=True)
    slug = models.SlugField(
        "اسلاگ",
        max_length=120,
        unique=True,
        allow_unicode=True,
    )
    is_active = models.BooleanField("فعال", default=True)
    display_order = models.PositiveIntegerField("ترتیب نمایش", default=0)

    class Meta:
        verbose_name = "فصل / کالکشن"
        verbose_name_plural = "فصل‌ها و کالکشن‌ها"
        ordering = ["display_order", "code"]

    def __str__(self):
        return f"{self.name} ({self.code})"


class Product(TimeStampedModel):
    """
    Base catalog item for garments and footwear.

    The ``search_text`` field is a denormalized, Persian-normalized text
    combining title, code, category, brand/collab, season, and variant
    SKUs/colors/sizes for trigram search with pg_trgm.
    """

    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="products",
        verbose_name="دسته‌بندی",
    )
    brand_collab = models.ForeignKey(
        BrandCollab,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="products",
        verbose_name="برند / همکاری",
    )
    season = models.ForeignKey(
        Season,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="products",
        verbose_name="فصل / کالکشن",
    )
    code = models.CharField(
        "کد مدل",
        max_length=40,
        blank=True,
        default="",
        db_index=True,
        help_text="کد طراحی قطعه (مثلاً AK 07)",
    )
    title = models.CharField("عنوان کالا", max_length=255)
    slug = models.SlugField(
        "اسلاگ",
        max_length=280,
        unique=True,
        allow_unicode=True,
    )
    base_retail_price = models.PositiveBigIntegerField("قیمت خرده‌فروشی پایه (تومان)")
    description = models.TextField("توضیحات محصول", blank=True)
    composition = models.TextField(
        "جنس و ترکیب پارچه",
        blank=True,
        default="",
    )
    fit_care = models.TextField(
        "قواره و راهنمای شست‌وشو",
        blank=True,
        default="",
    )
    size_guide = models.TextField(
        "راهنمای سایز",
        blank=True,
        default="",
    )
    specs = models.JSONField(
        "مشخصات تکمیلی",
        default=dict,
        blank=True,
        help_text="مشخصات به‌صورت JSON (کلید-مقدار)",
    )
    is_active = models.BooleanField("فعال", default=True)
    is_published = models.BooleanField("منتشر شده", default=True)
    search_text = models.TextField(
        "متن جستجو",
        blank=True,
        default="",
        editable=False,
        help_text="متن نرمال‌شده فارسی برای جستجوی سریع — به‌صورت خودکار بازسازی می‌شود",
    )

    class Meta:
        verbose_name = "محصول"
        verbose_name_plural = "محصولات"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(base_retail_price__gte=0),
                name="product_positive_base_price",
            ),
        ]
        indexes = [
            GinIndex(
                fields=["search_text"],
                opclasses=["gin_trgm_ops"],
                name="product_search_trgm_idx",
            ),
            models.Index(fields=["category", "is_active", "is_published"]),
            models.Index(fields=["brand_collab", "season", "is_active"]),
        ]

    def __str__(self):
        return f"{self.code} — {self.title}" if self.code else self.title

    def clean(self):
        super().clean()
        if self.pk and self.base_retail_price is not None:
            from apps.pricing.models import CustomerPrice, GroupPrice, SalePrice

            for variant in self.variants.filter(price_override__isnull=True):
                high_group = (
                    GroupPrice.objects.filter(variant=variant, price__gt=self.base_retail_price)
                    .order_by("-price")
                    .first()
                )
                if high_group:
                    raise ValidationError(
                        {
                            "base_retail_price": (
                                f"کاهش قیمت پایه به {self.base_retail_price:,} تومان، "
                                f"قیمت گروهی ثبت‌شده ({high_group.price:,} تومان) "
                                f"برای تنوع «{variant.name}» را نقض می‌کند."
                            )
                        },
                        code="base_price_below_group_price",
                    )
                high_cust = (
                    CustomerPrice.objects.filter(
                        variant=variant,
                        price__gt=self.base_retail_price,
                    )
                    .order_by("-price")
                    .first()
                )
                if high_cust:
                    raise ValidationError(
                        {
                            "base_retail_price": (
                                f"کاهش قیمت پایه به {self.base_retail_price:,} تومان، "
                                f"قیمت اختصاصی ثبت‌شده ({high_cust.price:,} تومان) "
                                f"برای تنوع «{variant.name}» را نقض می‌کند."
                            )
                        },
                        code="base_price_below_customer_price",
                    )
                high_sale = (
                    SalePrice.objects.filter(variant=variant, price__gt=self.base_retail_price)
                    .order_by("-price")
                    .first()
                )
                if high_sale:
                    raise ValidationError(
                        {
                            "base_retail_price": (
                                f"کاهش قیمت پایه به {self.base_retail_price:,} تومان، "
                                f"قیمت حراجی ثبت‌شده ({high_sale.price:,} تومان) "
                                f"برای تنوع «{variant.name}» را نقض می‌کند."
                            )
                        },
                        code="base_price_below_sale_price",
                    )

    def build_search_text(self) -> str:
        """
        Build the denormalized search text from related data.

        Combines: title, code, category name, brand/collab names,
        season name/code, and variant SKUs/colors/sizes.
        """
        parts = [self.title]
        if self.code:
            parts.append(self.code)

        if self.category_id:
            try:
                parts.append(self.category.name)
            except Category.DoesNotExist:
                pass

        if self.brand_collab_id:
            try:
                parts.append(self.brand_collab.name)
                parts.append(self.brand_collab.name_en)
            except BrandCollab.DoesNotExist:
                pass

        if self.season_id:
            try:
                parts.append(self.season.name)
                parts.append(self.season.code)
            except Season.DoesNotExist:
                pass

        try:
            for variant in self.variants.all():
                parts.append(variant.sku)
                if variant.name and variant.name != "پیش‌فرض":
                    parts.append(variant.name)
                if variant.color_name:
                    parts.append(variant.color_name)
                if variant.size:
                    parts.append(variant.size)
        except ValueError:
            pass

        return normalize_persian(" ".join(parts))

    def update_search_text(self):
        """Rebuild search_text and save (only updates the field)."""
        new_text = self.build_search_text()
        if new_text != self.search_text:
            self.search_text = new_text
            Product.objects.filter(pk=self.pk).update(search_text=new_text)


class ProductVariant(TimeStampedModel):
    """
    Clothing variation (Color × Size) with independent stock and optional price override.

    For products without explicit variations, a default variant with
    ``is_default=True`` and ``name='پیش‌فرض'`` is auto-created.
    """

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="variants",
        verbose_name="محصول",
    )
    name = models.CharField(
        "نام تنوع",
        max_length=100,
        blank=True,
        help_text="در صورت خالی بودن از ترکیب رنگ و سایز ساخته می‌شود",
    )
    color_name = models.CharField(
        "نام رنگ",
        max_length=60,
        blank=True,
        default="",
        db_index=True,
        help_text="مثلاً: مشکی، ذغالی، استخوانی",
    )
    color_code = models.CharField(
        "کد رنگ",
        max_length=20,
        blank=True,
        default="",
        help_text="کد هگز رنگ (#1d1d1d)",
    )
    size = models.CharField(
        "سایز",
        max_length=20,
        blank=True,
        default="",
        db_index=True,
        help_text="مثلاً: S، M، L، XL، ۴۲",
    )
    sku = models.CharField(
        "کد SKU",
        max_length=64,
        unique=True,
        db_index=True,
    )
    price_override = models.PositiveBigIntegerField(
        "قیمت ویژه تنوع (تومان)",
        null=True,
        blank=True,
        help_text="اگر خالی باشد از قیمت پایه محصول استفاده می‌شود",
    )
    stock = models.PositiveIntegerField("موجودی انبار", default=0)
    is_default = models.BooleanField("تنوع پیش‌فرض", default=False)
    is_active = models.BooleanField("فعال", default=True)

    class Meta:
        verbose_name = "تنوع کالا"
        verbose_name_plural = "تنوع‌های کالا"
        ordering = ["-is_default", "color_name", "size", "name"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(stock__gte=0),
                name="variant_non_negative_stock",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(price_override__isnull=True) | models.Q(price_override__gte=0)
                ),
                name="variant_positive_override_price",
            ),
            models.UniqueConstraint(
                fields=["product", "color_name", "size"],
                condition=~Q(color_name="", size=""),
                name="unique_product_color_size",
            ),
        ]
        indexes = [
            models.Index(fields=["product", "is_active", "is_default"]),
            models.Index(fields=["product", "color_name", "size"]),
        ]

    def __str__(self):
        label = self.display_label
        return f"{self.product.title} — {label}"

    @property
    def display_label(self) -> str:
        """Human-friendly label combining color and size or falling back to name."""
        parts = [p for p in (self.color_name, self.size) if p]
        if parts:
            return " / ".join(parts)
        return self.name or self.sku

    def _normalize_fields(self):
        """Normalize color_name/size spacing/casing and keep name synced."""
        self.color_name = " ".join((self.color_name or "").split())
        self.size = " ".join((self.size or "").split()).upper()
        if self.color_name or self.size:
            self.name = self.display_label

    def save(self, *args, **kwargs):
        self._normalize_fields()
        if not self.name:
            self.name = self.display_label
        super().save(*args, **kwargs)

    def clean(self):
        self._normalize_fields()
        super().clean()
        if not self.name and not self.color_name and not self.size:
            raise ValidationError(
                "نام تنوع یا حداقل یکی از فیلدهای رنگ و سایز باید مشخص شود.",
                code="empty_variant_label",
            )
        if self.pk and self.price_override is not None:
            from apps.pricing.models import CustomerPrice, GroupPrice, SalePrice

            high_group = (
                GroupPrice.objects.filter(variant=self, price__gt=self.price_override)
                .order_by("-price")
                .first()
            )
            if high_group:
                raise ValidationError(
                    {
                        "price_override": (
                            f"قیمت ویژه تنوع ({self.price_override:,} تومان) نمی‌تواند "
                            f"کمتر از قیمت گروهی ثبت‌شده ({high_group.price:,} تومان) باشد."
                        )
                    },
                    code="override_price_below_group_price",
                )
            high_cust = (
                CustomerPrice.objects.filter(variant=self, price__gt=self.price_override)
                .order_by("-price")
                .first()
            )
            if high_cust:
                raise ValidationError(
                    {
                        "price_override": (
                            f"قیمت ویژه تنوع ({self.price_override:,} تومان) نمی‌تواند "
                            f"کمتر از قیمت اختصاصی ثبت‌شده ({high_cust.price:,} تومان) باشد."
                        )
                    },
                    code="override_price_below_customer_price",
                )
            high_sale = (
                SalePrice.objects.filter(variant=self, price__gt=self.price_override)
                .order_by("-price")
                .first()
            )
            if high_sale:
                raise ValidationError(
                    {
                        "price_override": (
                            f"قیمت ویژه تنوع ({self.price_override:,} تومان) نمی‌تواند "
                            f"کمتر از قیمت حراجی ثبت‌شده ({high_sale.price:,} تومان) باشد."
                        )
                    },
                    code="override_price_below_sale_price",
                )

    @property
    def effective_price(self) -> int:
        """Return price_override if set, otherwise the product's base_retail_price."""
        if self.price_override is not None:
            return self.price_override
        return self.product.base_retail_price


class ProductImage(TimeStampedModel):
    """Product photo, optionally linked to a specific variant or color."""

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="images",
        verbose_name="محصول",
    )
    variant = models.ForeignKey(
        ProductVariant,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="images",
        verbose_name="تنوع",
    )
    color_name = models.CharField(
        "رنگ مرتبط",
        max_length=60,
        blank=True,
        default="",
    )
    image = models.ImageField(
        "تصویر",
        upload_to="products/%Y/%m/",
    )
    alt_text = models.CharField("متن جایگزین", max_length=200, blank=True)
    is_main = models.BooleanField("تصویر اصلی", default=False)
    display_order = models.PositiveIntegerField("ترتیب نمایش", default=0)

    class Meta:
        verbose_name = "تصویر محصول"
        verbose_name_plural = "تصاویر محصول"
        ordering = ["-is_main", "display_order"]

    def __str__(self):
        return f"تصویر {self.product.title} ({self.display_order})"


class Look(TimeStampedModel):
    """
    Editorial Lookbook slide for the OBVERSE full-viewport slider.

    Stores transparent studio cut-out asset (upload or URL), collab/season
    metadata, and normalized subject bounding box ``[x0, y0, x1, y1]``.
    """

    collab = models.ForeignKey(
        BrandCollab,
        on_delete=models.PROTECT,
        related_name="looks",
        verbose_name="همکاری / برند",
    )
    season = models.ForeignKey(
        Season,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="looks",
        verbose_name="فصل / کالکشن",
    )
    title = models.CharField("عنوان لوک", max_length=150)
    slug = models.SlugField(
        "اسلاگ",
        max_length=160,
        unique=True,
        allow_unicode=True,
    )
    image = models.ImageField(
        "تصویر شفاف (آپلود)",
        upload_to="looks/%Y/%m/",
        blank=True,
        null=True,
    )
    image_url = models.URLField(
        "لینک تصویر خارجی",
        max_length=600,
        blank=True,
        default="",
    )
    box_x0 = models.FloatField("کادر سوژه X0", default=0.30)
    box_y0 = models.FloatField("کادر سوژه Y0", default=0.15)
    box_x1 = models.FloatField("کادر سوژه X1", default=0.70)
    box_y1 = models.FloatField("کادر سوژه Y1", default=0.88)
    display_order = models.PositiveIntegerField("ترتیب نمایش", default=1, db_index=True)
    is_active = models.BooleanField("فعال", default=True)

    class Meta:
        verbose_name = "اسلاید لوک‌بوک"
        verbose_name_plural = "اسلایدهای لوک‌بوک"
        ordering = ["display_order", "id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(box_x0__gte=0.0, box_x0__lt=1.0, box_x1__gt=0.0, box_x1__lte=1.0),
                name="look_valid_box_x",
            ),
            models.CheckConstraint(
                condition=Q(box_y0__gte=0.0, box_y0__lt=1.0, box_y1__gt=0.0, box_y1__lte=1.0),
                name="look_valid_box_y",
            ),
        ]

    def __str__(self):
        season_code = self.season.code if self.season_id else ""
        return f"{self.display_order:02d} — {self.title} ({season_code})".strip()

    @property
    def resolved_image_url(self) -> str:
        """Return uploaded image URL or external image URL."""
        if self.image:
            return self.image.url
        return self.image_url

    def clean(self):
        super().clean()
        if not self.image and not self.image_url:
            raise ValidationError(
                "باید تصویر شفاف لوک را آپلود کنید یا لینک تصویر خارجی وارد نمایید.",
                code="look_image_required",
            )
        if not (0.0 <= self.box_x0 < self.box_x1 <= 1.0):
            raise ValidationError(
                "مقادیر افقی کادر سوژه باید بین ۰ تا ۱ و x0 < x1 باشد.",
                code="invalid_look_box_x",
            )
        if not (0.0 <= self.box_y0 < self.box_y1 <= 1.0):
            raise ValidationError(
                "مقادیر عمودی کادر سوژه باید بین ۰ تا ۱ و y0 < y1 باشد.",
                code="invalid_look_box_y",
            )


class LookHotspot(TimeStampedModel):
    """Shoppable garment hotspot positioned on a Look image."""

    class TagSide(models.TextChoices):
        LEFT = "left", "چپ"
        RIGHT = "right", "راست"

    look = models.ForeignKey(
        Look,
        on_delete=models.CASCADE,
        related_name="hotspots",
        verbose_name="لوک",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name="look_hotspots",
        verbose_name="محصول",
    )
    x = models.FloatField("موقعیت افقی (0 تا 1)")
    y = models.FloatField("موقعیت عمودی (0 تا 1)")
    preferred_side = models.CharField(
        "جهت پیش‌فرض تگ",
        max_length=10,
        choices=TagSide.choices,
        default=TagSide.LEFT,
    )
    crop_zoom = models.FloatField("ضریب زوم (Crop)", default=2.6)
    display_order = models.PositiveIntegerField("ترتیب نمایش", default=0)

    class Meta:
        verbose_name = "نقطه خرید (Hotspot)"
        verbose_name_plural = "نقاط خرید (Hotspots)"
        ordering = ["display_order", "id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(x__gte=0.0, x__lte=1.0, y__gte=0.0, y__lte=1.0),
                name="hotspot_valid_coordinates",
            ),
            models.CheckConstraint(
                condition=Q(crop_zoom__gte=1.0),
                name="hotspot_valid_crop_zoom",
            ),
        ]

    def __str__(self):
        return f"{self.look.title} ← {self.product.title} ({self.x:.2f}, {self.y:.2f})"
