"""
Product catalog models for Mojanebi.

Includes:
- Category (tree structure with parent)
- PhoneBrand (mobile phone manufacturers)
- PhoneModel (specific phone models per brand)
- Product (base catalog item)
- ProductVariant (color/type variations with independent stock — D10)
- ProductImage (product photos)
- ProductCompatibility (product ↔ phone model mapping)
"""

from django.contrib.postgres.indexes import GinIndex
from django.core.exceptions import ValidationError
from django.db import models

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


class PhoneBrand(TimeStampedModel):
    """Mobile phone manufacturer (Samsung, Apple, Xiaomi, etc.)."""

    name = models.CharField("نام فارسی", max_length=100)
    name_en = models.CharField("نام انگلیسی", max_length=100)
    slug = models.SlugField(
        "اسلاگ",
        max_length=120,
        unique=True,
        allow_unicode=True,
    )
    is_active = models.BooleanField("فعال", default=True)
    display_order = models.PositiveIntegerField("ترتیب نمایش", default=0)

    class Meta:
        verbose_name = "برند گوشی"
        verbose_name_plural = "برندهای گوشی"
        ordering = ["display_order", "name"]

    def __str__(self):
        return f"{self.name} ({self.name_en})"


class PhoneModel(TimeStampedModel):
    """Specific phone model under a brand (e.g. Galaxy S24 Ultra)."""

    brand = models.ForeignKey(
        PhoneBrand,
        on_delete=models.PROTECT,
        related_name="models",
        verbose_name="برند",
    )
    name = models.CharField("نام فارسی", max_length=150)
    name_en = models.CharField("نام انگلیسی", max_length=150)
    slug = models.SlugField(
        "اسلاگ",
        max_length=170,
        unique=True,
        allow_unicode=True,
    )
    is_active = models.BooleanField("فعال", default=True)

    class Meta:
        verbose_name = "مدل گوشی"
        verbose_name_plural = "مدل‌های گوشی"
        ordering = ["brand__name", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["brand", "name_en"],
                name="unique_brand_phone_model",
            ),
        ]

    def __str__(self):
        return f"{self.brand.name} {self.name}"


class Product(TimeStampedModel):
    """
    Base catalog item for mobile accessories.

    The ``search_text`` field is a denormalized, Persian-normalized text
    combining title, brand names, model names, and variant SKUs for trigram
    search with pg_trgm.
    """

    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="products",
        verbose_name="دسته‌بندی",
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
    specs = models.JSONField(
        "مشخصات فنی",
        default=dict,
        blank=True,
        help_text="مشخصات فنی به صورت JSON (کلید-مقدار)",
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
        ]

    def __str__(self):
        return self.title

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

        Combines: title, category name, compatible brand/model names,
        and variant SKUs.
        """
        parts = [self.title]

        # Category name
        if self.category_id:
            try:
                parts.append(self.category.name)
            except Category.DoesNotExist:
                pass

        # Compatible phone brands and models
        try:
            compatibilities = self.compatibilities.select_related(
                "phone_model__brand",
            ).all()
            for compat in compatibilities:
                pm = compat.phone_model
                parts.append(pm.name)
                parts.append(pm.name_en)
                parts.append(pm.brand.name)
                parts.append(pm.brand.name_en)
        except ValueError:
            # Product not yet saved (no pk)
            pass

        # Variant SKUs
        try:
            for variant in self.variants.all():
                parts.append(variant.sku)
                if variant.name and variant.name != "پیش‌فرض":
                    parts.append(variant.name)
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
    Product variation (color, type) with independent stock and optional price override.

    For products without variations, exactly one default variant with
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
        help_text="مثلاً: مشکی، بنفش، شفاف، پیش‌فرض",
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
    color_code = models.CharField(
        "کد رنگ",
        max_length=20,
        blank=True,
        help_text="کد هگز رنگ (#FF0000) یا نام رنگ",
    )
    is_default = models.BooleanField("تنوع پیش‌فرض", default=False)
    is_active = models.BooleanField("فعال", default=True)

    class Meta:
        verbose_name = "تنوع کالا"
        verbose_name_plural = "تنوع‌های کالا"
        ordering = ["-is_default", "name"]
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
        ]
        indexes = [
            models.Index(fields=["product", "is_active", "is_default"]),
        ]

    def __str__(self):
        return f"{self.product.title} — {self.name}"

    def clean(self):
        super().clean()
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
    """Product photo, optionally linked to a specific variant."""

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


class ProductCompatibility(TimeStampedModel):
    """Maps a product to compatible phone models."""

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="compatibilities",
        verbose_name="محصول",
    )
    phone_model = models.ForeignKey(
        PhoneModel,
        on_delete=models.PROTECT,
        related_name="compatible_products",
        verbose_name="مدل گوشی",
    )
    notes = models.CharField("توضیحات سازگاری", max_length=200, blank=True)

    class Meta:
        verbose_name = "سازگاری محصول"
        verbose_name_plural = "سازگاری‌های محصول"
        constraints = [
            models.UniqueConstraint(
                fields=["product", "phone_model"],
                name="unique_product_phone_compatibility",
            ),
        ]

    def __str__(self):
        return f"{self.product.title} ↔ {self.phone_model}"
