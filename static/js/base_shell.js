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
            return this.filtersOpen ? 'block' : 'hidden lg:block';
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
