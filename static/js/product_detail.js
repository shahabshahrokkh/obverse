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

        selectColor(colorName) {
            this.selectedColor = String(colorName);
            var matching = this.variants.filter((v) => v.color_name === this.selectedColor);
            if (!matching.length) return;
            var preferred =
                matching.find((v) => v.size === this.selectedSize && v.stock > 0) ||
                matching.find((v) => v.stock > 0) ||
                matching[0];
            this.applyVariant(preferred);
        },

        selectSize(sizeLabel) {
            var target =
                this.variants.find(
                    (v) => v.color_name === this.selectedColor && v.size === sizeLabel
                ) || this.variants.find((v) => v.size === sizeLabel);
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
            if (this.quantity > this.selectedStock) {
                this.quantity = Math.max(1, this.selectedStock);
            }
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

        increaseQuantity() {
            if (this.quantity < this.selectedStock) {
                this.quantity++;
            }
        },

        decreaseQuantity() {
            if (this.quantity > 1) {
                this.quantity--;
            }
        },

        onQuantityInput(event) {
            var val = parseInt(event.target.value, 10);
            if (!isNaN(val)) {
                if (val > this.selectedStock) val = this.selectedStock;
                if (val < 1) val = 1;
                this.quantity = val;
            }
        },

        onQuantityChange(event) {
            var val = parseInt(event.target.value, 10);
            if (isNaN(val) || val < 1) {
                this.quantity = 1;
            } else if (val > this.selectedStock) {
                this.quantity = Math.max(1, this.selectedStock);
            } else {
                this.quantity = val;
            }
            event.target.value = this.quantity;
        },

        isVariantSelected(id) {
            return this.selectedVariantId === String(id);
        },

        variantButtonClass(id) {
            return this.isVariantSelected(id)
                ? 'border-[#0d0d0d] bg-white ring-1 ring-[#0d0d0d]'
                : 'border-black/15 bg-white/70 hover:border-black/40';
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

        get isAvailable() {
            return this.selectedStock > 0;
        },

        get stockBadgeClass() {
            return this.isAvailable ? 'bg-emerald-600' : 'bg-red-600';
        },

        formatPrice(amount) {
            var n = Math.round(Number(amount) || 0);
            return n.toString().replace(/\B(?=(\d{3})+(?!\d))/g, ',') + ' تومان';
        }
    }));
}

if (window.Alpine) {
    initProductDetail();
} else {
    document.addEventListener('alpine:init', initProductDetail);
}

// Progressive fallback for quantity +/- when Alpine is not yet booted
document.addEventListener('DOMContentLoaded', function () {
    var container = document.querySelector('[data-quantity-controller]');
    if (!container) return;
    var plusBtn = container.querySelector('[data-action="increase"]');
    var minusBtn = container.querySelector('[data-action="decrease"]');
    var input = container.querySelector('input[name="quantity"]');
    if (!input) return;

    if (plusBtn) {
        plusBtn.addEventListener('click', function () {
            if (window.Alpine) return;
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
            if (window.Alpine) return;
            var current = parseInt(input.value, 10) || 1;
            if (current > 1) {
                input.value = current - 1;
                input.dispatchEvent(new Event('change', { bubbles: true }));
            }
        });
    }
});
