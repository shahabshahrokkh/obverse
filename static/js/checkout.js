/**
 * Checkout interactive pricing preview for Alpine.js (CSP-compliant).
 * Encapsulates all presentation logic into getters and methods to avoid
 * inline expressions, ternaries, and comparisons in HTML.
 */
function initCheckout() {
    Alpine.data('checkout', () => ({
        selectedMethodId: '',
        shippingCost: 0,
        subtotal: 0,

        init() {
            this.subtotal = Number(this.$el.dataset.subtotal) || 0;
            this.shippingCost = Number(this.$el.dataset.shippingCost) || 0;
            this.selectedMethodId = String(this.$el.dataset.methodId || '');
        },

        selectMethod(id, cost) {
            this.selectedMethodId = String(id);
            this.shippingCost = Number(cost) || 0;
        },

        onSelectMethod() {
            this.selectMethod(
                this.$el.dataset.methodId || '',
                this.$el.dataset.cost || 0
            );
        },

        isSelected(id) {
            return this.selectedMethodId === String(id);
        },

        shippingCardClass(id) {
            return this.isSelected(id) ? 'border-[#0d0d0d] bg-white' : 'border-black/15 bg-white/70';
        },

        get isFree() {
            return this.shippingCost === 0;
        },

        get shippingText() {
            return this.isFree ? 'رایگان' : this.formatPrice(this.shippingCost);
        },

        get shippingCostClass() {
            return this.isFree ? 'text-emerald-600' : 'text-gray-900';
        },

        get totalText() {
            return this.formatPrice(this.subtotal + this.shippingCost);
        },

        toLatinDigits(str) {
            return String(str ?? '').replace(/[۰-۹]/g, (d) =>
                String('۰۱۲۳۴۵۶۷۸۹'.indexOf(d))
            );
        },

        toPersianDigits(str) {
            return String(str ?? '').replace(/\d/g, (d) => '۰۱۲۳۴۵۶۷۸۹'[Number(d)]);
        },

        formatPrice(amount) {
            var normalized = this.toLatinDigits(amount).replace(/,/g, '');
            var n = Math.round(Number(normalized) || 0);
            var grouped = n.toString().replace(/\B(?=(\d{3})+(?!\d))/g, ',');
            return this.toPersianDigits(grouped) + ' تومان';
        }
    }));
}

if (window.Alpine) {
    initCheckout();
} else {
    document.addEventListener('alpine:init', initCheckout);
}
