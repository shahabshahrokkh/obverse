/**
 * Product Detail interactive controller for Alpine.js (CSP-compliant).
 * Encapsulates all variant selection, image gallery, dynamic pricing preview,
 * and quantity controls into methods and getters to comply with strict CSP
 * (no inline expressions, eval, or multiline statements in HTML).
 */
function initProductDetail() {
    Alpine.data('productDetail', () => ({
        selectedVariantId: '',
        selectedPrice: 0,
        selectedRetail: 0,
        selectedStock: 0,
        quantity: 1,
        activeImage: '',

        init() {
            this.selectedVariantId = String(this.$el.dataset.initialVariantId || '');
            this.selectedPrice = Number(this.$el.dataset.initialPrice) || 0;
            this.selectedRetail = Number(this.$el.dataset.initialRetail) || 0;
            this.selectedStock = Number(this.$el.dataset.initialStock) || 0;
            this.quantity = 1;
            this.activeImage = String(this.$el.dataset.initialImage || '');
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

        selectVariant(id, price, retail, stock) {
            this.selectedVariantId = String(id);
            this.selectedPrice = Number(price) || 0;
            this.selectedRetail = Number(retail) || 0;
            this.selectedStock = Number(stock) || 0;
            if (this.quantity > this.selectedStock) {
                this.quantity = Math.max(1, this.selectedStock);
            }
        },

        isVariantSelected(id) {
            return this.selectedVariantId === String(id);
        },

        variantButtonClass(id) {
            return this.isVariantSelected(id)
                ? 'border-blue-600 bg-blue-50/40 ring-2 ring-blue-100'
                : 'border-gray-200 hover:border-gray-300';
        },

        selectImage(url) {
            this.activeImage = String(url);
        },

        isImageActive(url) {
            return this.activeImage === String(url);
        },

        imageThumbnailClass(url) {
            return this.isImageActive(url)
                ? 'border-blue-600 ring-2 ring-blue-100'
                : 'border-gray-200';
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
            return this.isAvailable ? 'bg-green-500' : 'bg-red-500';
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
