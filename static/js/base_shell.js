/**
 * CSP-compliant Alpine.js shell controller for base layout & responsive toggles.
 */
function initBaseShell() {
    Alpine.data('baseShell', () => ({
        mobileMenuOpen: false,
        userMenuOpen: false,
        filtersOpen: false,

        toggleMobileMenu() {
            this.mobileMenuOpen = !this.mobileMenuOpen;
        },

        closeMobileMenu() {
            this.mobileMenuOpen = false;
        },

        toggleUserMenu() {
            this.userMenuOpen = !this.userMenuOpen;
        },

        closeUserMenu() {
            this.userMenuOpen = false;
        },

        toggleFilters() {
            this.filtersOpen = !this.filtersOpen;
        },

        get filtersPanelClass() {
            return this.filtersOpen ? 'is-open' : '';
        },

        get filtersChevronClass() {
            return this.filtersOpen ? 'rotate-180' : '';
        },
    }));
}

if (window.Alpine) {
    initBaseShell();
} else {
    document.addEventListener('alpine:init', initBaseShell);
}

// Strict-CSP-safe delegated handlers (replaces inline onchange / onsubmit attributes)
document.addEventListener('change', function (e) {
    var target = e.target;
    if (target && target.matches('[data-auto-submit]') && target.form) {
        target.form.submit();
    }
});

document.addEventListener('submit', function (e) {
    var form = e.target;
    if (form && form.matches('form[data-confirm-message]')) {
        var msg = form.getAttribute('data-confirm-message') || '';
        if (msg && !window.confirm(msg)) {
            e.preventDefault();
        }
    }
});
