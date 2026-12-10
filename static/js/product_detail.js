/**
 * Product Detail interactive controller for Alpine.js (CSP-compliant).
 * Supports two-step Color × Size clothing selection as well as flat variant selection.
 */
function initProductDetail() {
    Alpine.data('productDetail', () => ({
        selectedVariantId: '',
        selectedColor: '',
        selectedSize: '',
        selectedSku: '',
        selectedPrice: 0,
        selectedRetail: 0,
        selectedStock: 0,
        quantity: 1,
        activeImage: '',
        variants: [],

        init() {
            this.$el.dataset.alpineBound = '1';
            this.selectedVariantId = String(this.$el.dataset.initialVariantId || '');
            this.selectedColor = String(this.$el.dataset.initialColor || '');
            this.selectedSize = String(this.$el.dataset.initialSize || '');
            this.selectedSku = String(this.$el.dataset.initialSku || '');
            this.selectedPrice = Number(this.$el.dataset.initialPrice) || 0;
            this.selectedRetail = Number(this.$el.dataset.initialRetail) || 0;
            this.selectedStock = Number(this.$el.dataset.initialStock) || 0;
            this.quantity = 1;
            this.activeImage = String(this.$el.dataset.initialImage || '');

            var payloadEl = document.getElementById('product-variants-data');
            if (payloadEl) {
                try {
                    this.variants = JSON.parse(payloadEl.textContent || '[]');
                } catch (e) {
                    this.variants = [];
                }
            }
        },

        onSelectColor() {
            this.selectColor(this.$el.dataset.color || '');
        },

        selectColor(colorName) {
            this.selectedColor = String(colorName).trim();
            var matching = this.variants.filter((v) => String(v.color_name || '').trim() === this.selectedColor);
            if (!matching.length) return;
            var preferred =
                matching.find((v) => String(v.size || '').trim() === this.selectedSize && v.stock > 0) ||
                matching.find((v) => v.stock > 0) ||
                matching[0];
            this.applyVariant(preferred);
        },

        onSelectSize() {
            this.selectSize(this.$el.dataset.size || '');
        },

        selectSize(sizeLabel) {
            var cleanSize = String(sizeLabel).trim();
            var target =
                this.variants.find(
                    (v) =>
                        String(v.color_name || '').trim() === this.selectedColor &&
                        String(v.size || '').trim() === cleanSize
                ) || this.variants.find((v) => String(v.size || '').trim() === cleanSize);
            if (target) {
                this.applyVariant(target);
            }
        },

        applyVariant(v) {
            if (!v) return;
            this.selectedVariantId = String(v.id);
            this.selectedColor = String(v.color_name || '');
            this.selectedSize = String(v.size || '');
            this.selectedSku = String(v.sku || '');
            this.selectedPrice = Number(v.price) || 0;
            this.selectedRetail = Number(v.retail) || 0;
            this.selectedStock = Number(v.stock) || 0;
            if (v.image_url) {
                this.activeImage = String(v.image_url);
            }
            if (this.quantity > this.selectedStock) {
                this.quantity = Math.max(1, this.selectedStock);
            }
        },

        onSelectVariant() {
            this.selectVariant(
                this.$el.dataset.variantId || '',
                this.$el.dataset.price || 0,
                this.$el.dataset.retail || 0,
                this.$el.dataset.stock || 0
            );
        },

        selectVariant(id, price, retail, stock) {
            var found = this.variants.find((v) => String(v.id) === String(id));
            if (found) {
                this.applyVariant(found);
                return;
            }
            this.selectedVariantId = String(id);
            this.selectedPrice = Number(price) || 0;
            this.selectedRetail = Number(retail) || 0;
            this.selectedStock = Number(stock) || 0;
            if (this.quantity > this.selectedStock) {
                this.quantity = Math.max(1, this.selectedStock);
            }
        },

        isColorSelected(colorName) {
            return this.selectedColor === String(colorName);
        },

        colorButtonClass(colorName) {
            return this.isColorSelected(colorName)
                ? 'border-[#0d0d0d] bg-[#0d0d0d] text-white'
                : 'border-black/15 bg-white text-[#0d0d0d] hover:border-black/40';
        },

        swatchClass(colorName) {
            return this.isColorSelected(colorName)
                ? 'border-white ring-2 ring-white/85'
                : 'border-black/25';
        },

        isSizeSelected(sizeLabel) {
            return this.selectedSize === String(sizeLabel);
        },

        isSizeAvailable(sizeLabel) {
            var v = this.variants.find(
                (item) => item.color_name === this.selectedColor && item.size === sizeLabel
            );
            return v ? v.stock > 0 : false;
        },

        sizeButtonClass(sizeLabel) {
            if (!this.isSizeAvailable(sizeLabel)) {
                return 'border-black/10 bg-[#ececec] text-[#8b8b8b] line-through opacity-60 cursor-not-allowed';
            }
            return this.isSizeSelected(sizeLabel)
                ? 'border-[#0d0d0d] bg-[#0d0d0d] text-white'
                : 'border-black/15 bg-white text-[#0d0d0d] hover:border-[#0d0d0d]';
        },

        normalizeDigits(str) {
            return String(str || '').replace(/[۰-۹]/g, (d) =>
                String('۰۱۲۳۴۵۶۷۸۹'.indexOf(d))
            );
        },

        increaseQuantity() {
            var max = Math.max(1, Number(this.selectedStock) || 0);
            if (this.quantity < max) {
                this.quantity++;
            }
        },

        decreaseQuantity() {
            if (this.quantity > 1) {
                this.quantity--;
            }
        },

        onQuantityInput() {
            var el = this.$el;
            var raw = this.normalizeDigits(el.value);
            var val = parseInt(raw, 10);
            if (!isNaN(val)) {
                if (this.selectedStock > 0 && val > this.selectedStock) val = this.selectedStock;
                if (val < 1) val = 1;
                this.quantity = val;
            }
        },

        onQuantityChange() {
            var el = this.$el;
            var raw = this.normalizeDigits(el.value);
            var val = parseInt(raw, 10);
            if (isNaN(val) || val < 1) {
                this.quantity = 1;
            } else if (this.selectedStock > 0 && val > this.selectedStock) {
                this.quantity = this.selectedStock;
            } else {
                this.quantity = val;
            }
            el.value = this.quantity;
        },

        isVariantSelected(id) {
            return this.selectedVariantId === String(id);
        },

        variantButtonClass(id) {
            return this.isVariantSelected(id)
                ? 'border-[#0d0d0d] bg-white ring-1 ring-[#0d0d0d]'
                : 'border-black/15 bg-white/70 hover:border-black/40';
        },

        onSelectImage() {
            this.selectImage(this.$el.dataset.image || '');
        },

        selectImage(url) {
            this.activeImage = String(url);
        },

        isImageActive(url) {
            return this.activeImage === String(url);
        },

        imageThumbnailClass(url) {
            return this.isImageActive(url)
                ? 'border-[#0d0d0d]'
                : 'border-black/15';
        },

        get hasDiscount() {
            return this.selectedPrice < this.selectedRetail;
        },

        get userPriceText() {
            return this.formatPrice(this.selectedPrice);
        },

        get retailPriceText() {
            return this.formatPrice(this.selectedRetail);
        },

        get selectedStockText() {
            return this.toPersianDigits(this.selectedStock);
        },

        get isAvailable() {
            return this.selectedStock > 0;
        },

        get stockBadgeClass() {
            return this.isAvailable ? 'bg-emerald-600' : 'bg-red-600';
        },

        toPersianDigits(val) {
            return String(val ?? '').replace(/\d/g, (d) => '۰۱۲۳۴۵۶۷۸۹'[Number(d)]);
        },

        formatPrice(amount) {
            var normalized = this.normalizeDigits(amount);
            var n = Math.round(Number(normalized) || 0);
            var grouped = n.toString().replace(/\B(?=(\d{3})+(?!\d))/g, ',');
            return this.toPersianDigits(grouped) + ' تومان';
        }
    }));
}

if (window.Alpine) {
    initProductDetail();
} else {
    document.addEventListener('alpine:init', initProductDetail);
}

// Progressive fallback for quantity +/- when Alpine CSP did not bind
document.addEventListener('DOMContentLoaded', function () {
    var root = document.querySelector('[x-data="productDetail"]');
    var container = document.querySelector('[data-quantity-controller]');
    if (!container) return;
    var plusBtn = container.querySelector('[data-action="increase"]');
    var minusBtn = container.querySelector('[data-action="decrease"]');
    var input = container.querySelector('input[name="quantity"]');
    if (!input) return;

    function isAlpineActive() {
        return Boolean(root && root.dataset.alpineBound === '1');
    }

    if (plusBtn) {
        plusBtn.addEventListener('click', function () {
            if (isAlpineActive()) return;
            var max = parseInt(input.getAttribute('max'), 10) || 999;
            var current = parseInt(input.value, 10) || 1;
            if (current < max) {
                input.value = current + 1;
                input.dispatchEvent(new Event('change', { bubbles: true }));
            }
        });
    }

    if (minusBtn) {
        minusBtn.addEventListener('click', function () {
            if (isAlpineActive()) return;
            var current = parseInt(input.value, 10) || 1;
            if (current > 1) {
                input.value = current - 1;
                input.dispatchEvent(new Event('change', { bubbles: true }));
            }
        });
    }
});
