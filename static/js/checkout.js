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
            return this.isSelected(id) ? 'border-blue-600 bg-blue-50/20' : 'border-gray-200';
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

        formatPrice(amount) {
            var n = Math.round(Number(amount) || 0);
            return n.toString().replace(/\B(?=(\d{3})+(?!\d))/g, ',') + ' تومان';
        }
    }));
}

if (window.Alpine) {
    initCheckout();
} else {
    document.addEventListener('alpine:init', initCheckout);
}
