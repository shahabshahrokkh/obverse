# Mojanebi Storefront UI/UX Comprehensive Audit & Review

> [!NOTE]
> **آرشیو تاریخی (پیش از بازطراحی OBVERSE):** این گزارش مربوط به ممیزی رابط کاربری نسخه قبلی فروشگاه (`Mojanebi` — لوازم جانبی موبایل) است. در نسخه فعلی (`SHABSHAH / OBVERSE`) صفحه اصلی و زیرصفحه‌ها مطابق [`PLAN.md`](../PLAN.md) کاملاً به رابط کاربری Lookbook تمام‌صفحه و طراحی مینیمال استودیویی بازطراحی شده‌اند.

**Audit Date:** November 2026  
**Platform:** Mojanebi (موجانبی) — B2B & B2C Mobile Accessories E-Commerce  
**Tech Stack:** Django 5.x, PostgreSQL, Tailwind CSS, Alpine.js (CSP Build), Self-hosted Vazirmatn Font  
**Target Viewports:** Mobile (360px–414px), Tablet (768px–1024px), Desktop (1280px–1920px)  
**Direction:** RTL (`dir="rtl"`, Persian / فارسی)

---

## ⚠️ Mandatory AI Development & Review Rule (قانون توسعه و ریویو برای هوش مصنوعی)

> [!IMPORTANT]
> **Production Branch Protection & Zero Direct Pushes to `main`:**
> 1. شاخه `main` مستقیماً به هاست پروداکشن/پیش‌نمایش لایو (Render) متصل است و هر Push بلافاصله سایت واقعی را آپدیت می‌کند.
> 2. هوش مصنوعی به هیچ عنوان نباید هیچ تغییر کد، ریفکتور یا توسعه فازی را مستقیماً روی شاخه `main` کامیت یا پوش (Push) کند.
> 3. تمام تغییرات باید در یک شاخه ایزوله (مانند `feature/ui-phase-1` یا `dev`) پیاده‌سازی شوند.
> 4. پس از اتمام کار، اجرای تمامی تست‌های پروژه (`pytest`) و اعتبارسنجی `ruff` اجباری است.
> 5. فقط و فقط پس از تایید صریح کاربر (User Explicit Approval)، تغییرات به `main` مرج و پوش می‌شوند.
> 6. در صورت بروز هرگونه خطا یا ناهماهنگی، امکان بازگشت فوری از طریق `Rollback` در داشبورد Render یا `git revert` بدون ریسک اختلال در نسخه پایدار فراهم است.

---

## Executive Summary

Mojanebi is built on a clean SSR Django architecture with a solid foundational Tailwind CSS implementation and an intentional dual-audience model (retail consumers + B2B wholesale shopkeepers). The database and pricing engine (multi-tier wholesale, promotional sales, and customer prices) are robust and high-performing.

However, the user experience currently faces several critical UI/UX bottlenecks:
1. **The Home Page lacks emotional and visual resonance:** There is no product imagery or lifestyle visual in the Hero banner, categories share an identical generic smartphone icon, and brand listings are plain text with monospace English labels rather than recognized visual brand marks.
2. **Audience-Aware Personalization is Incomplete:** Logged-in wholesale partners still see prominent promotional banners asking them to "apply for wholesale" on the home page.
3. **Mobile Catalog Filtering Friction:** On mobile screens, the filter sidebar in the product listing renders directly above the product grid, forcing users to scroll past dozens of filter items before seeing a single product.
4. **Checkout and Post-Payment Disconnects:** In the checkout flow, selecting a shipping method does not dynamically recalculate the order summary, and failed payment callbacks lack a direct "Retry Payment" action.
5. **Typography Inconsistency:** The `@font-face` declaration loads only weights 400 and 700, yet templates frequently use `font-medium` (500) and `font-semibold` (600), triggering artificial browser font synthesis and uneven font rendering.

---

# PART 1: Home Page Deep-Dive Analysis

### Section-by-Section Breakdown

```
+-----------------------------------------------------------------------------------+
| Top Announcement Bar: Wholesale CTA / Logged-in Partner status                    |
+-----------------------------------------------------------------------------------+
| Main Navigation Header: Brand Logo | Nav Links | Search Bar | Cart Badge | Auth   |
+-----------------------------------------------------------------------------------+
| Hero Banner: Headline, Tagline, Dual CTA ("Store" vs "Wholesale") [NO VISUAL]     |
+-----------------------------------------------------------------------------------+
| Trust Features Grid: 4 Cards (Guaranteed Original, Direct Price, Express, Support)|
+-----------------------------------------------------------------------------------+
| Categories Grid: 4 Cards (Identical generic phone icon on every category)         |
+-----------------------------------------------------------------------------------+
| Compatible Brands Grid: 6 Cards (Plain text + monospace English)                  |
+-----------------------------------------------------------------------------------+
| Latest Products Grid: 4-Column Product Cards (Eye icon CTA, no discount %)        |
+-----------------------------------------------------------------------------------+
| Wholesale Callout Banner: Wholesale promo (Shown unconditionally to all users)    |
+-----------------------------------------------------------------------------------+
| Footer: Store description, phone, quick links, customer care, copyright           |
+-----------------------------------------------------------------------------------+
```

### Deep-Dive Evaluation Criteria

- **5-Second Value Proposition:** Moderate. The badge *"مرکز پخش تخصصی لوازم جانبی موبایل"* and headline *"کیفیت بی‌نظیر، قیمت واقعی بنکداری"* clearly state what the store does. However, the lack of visual products makes it feel like an unfinished portal rather than an active, trustworthy electronics store.
- **Visual Hierarchy & Spacing:** Spacing (`space-y-12`) is consistent, but the Hero banner is visually flat due to the absence of hero product graphics or a high-converting dual-column layout.
- **Primary CTA:** Competing CTAs (*"مشاهده فروشگاه و محصولات"* vs *"درخواست خرید عمده و همکار"*) have similar visual weight, creating decision paralysis.
- **Conversion Path:** Landing $\to$ Product List $\to$ Product Detail $\to$ Cart $\to$ Checkout $\to$ Payment. Minimum 5 steps. No quick-buy or mini-cart drawer.
- **Responsive Behavior:** Header search bar duplicates on mobile, creating unnecessary vertical height before the hero. Hamburger menu expands inline without an overlay backdrop.
- **Loading & Performance:** Fonts are self-hosted woff2 with `font-display: swap` (excellent). However, product images lack `loading="lazy"` and explicit `width`/`height` attributes, causing Cumulative Layout Shift (CLS).
- **Accessibility & Contrast:** Several badges and secondary texts (`text-gray-400`, `text-[11px]`) fall below WCAG AA 4.5:1 contrast against light gray backgrounds. Focus rings are missing on interactive cards.

---

## 1. Home Page Findings (Ordered by Priority: High Impact + Low Effort First)

### Finding H-01: Wholesale Banner Shown to Existing Wholesale Partners
- **File:** [templates/home.html](file:///c:/Users/shaha/OneDrive/Desktop/acc_shop/templates/home.html#L159-L172)
- **Issue:** The large bottom callout banner *"صاحب فروشگاه یا تکنسین موبایل هستید؟ ثبت اطلاعات و دریافت حساب عمده"* is displayed to all visitors, including authenticated users whose customer group is already `wholesale` or `tier2`.
- **Why It Matters:** Erodes trust and polish. An approved wholesale buyer should never be prompted to apply for what they already have.
- **Concrete Fix:** Wrap the section in `{% if not user.is_authenticated or user.customer_group == 'retail' %}`. For wholesale partners, optionally replace it with a partner perk banner (e.g. *"همکار گرامی، سبد خرید عمده شما آماده است — ارسال با باربری و فاکتور رسمی"*).
- **Effort:** **Low** (5 mins)

---

### Finding H-02: Identical Generic Icon Used for All Categories
- **File:** [templates/home.html](file:///c:/Users/shaha/OneDrive/Desktop/acc_shop/templates/home.html#L98-L102)
- **Issue:** In the Categories grid, every single category uses the exact same hardcoded mobile phone SVG icon (`M12 18h.01M8 21h8a2 2 0 002-2V5a2 2 0 00-2-2H8a2 2 0 00-2 2v14a2 2 0 002 2z`).
- **Why It Matters:** Category cards become visual clones. Users scanning for *"شارژر و کابل"* (Chargers & Cables), *"پاوربانک"* (Powerbanks), or *"گلس و محافظ"* (Screen Protectors) cannot distinguish categories at a glance.
- **Concrete Fix:** Map category slugs to distinct inline SVG icons or custom icon classes in `product_card` / `home.html` using a template tag or conditional check (e.g., `slug == 'charger' ? bolt_icon : (slug == 'powerbank' ? battery_icon : phone_icon)`).
- **Effort:** **Low** (20 mins)

---

### Finding H-03: Product Card Eye Icon Replaced with Clear Actionable CTA
- **File:** [templates/components/product_card.html](file:///c:/Users/shaha/OneDrive/Desktop/acc_shop/templates/components/product_card.html#L68-L73)
- **Issue:** The action button in the product card is a tiny 32x32px eye icon (`M15 12a3 3 0...`).
- **Why It Matters:** On mobile, a 32x32px icon violates the 44x44px minimum touch target size. Furthermore, an "eye" signifies "quick view / preview", but clicking it performs a full page navigation to the product detail page. Users expect a clear, tap-friendly button.
- **Concrete Fix:** Increase touch target to `h-9 px-3` or `w-9 h-9`, add an intuitive shopping bag / arrow icon with tooltip/aria-label *"مشاهده و خرید"*, and ensure full card accessibility where clicking the title or image navigates naturally.
- **Effort:** **Low** (15 mins)

---

### Finding H-04: Discount Badge Lacks Percentage Discount
- **File:** [templates/components/product_card.html](file:///c:/Users/shaha/OneDrive/Desktop/acc_shop/templates/components/product_card.html#L19-L23)
- **Issue:** Discounted products show a generic badge stating only *"تخفیف ویژه"*.
- **Why It Matters:** E-commerce behavioral research demonstrates that specific percentage discounts (e.g. `۱۵٪ تخفیف` or `۲۵٪ سود خرید`) generate up to 28% higher click-through rates than generic tags.
- **Concrete Fix:** Calculate percentage discount in `PricingService` or via a custom template filter `{{ p.discount_percent|persian_numbers }}٪ تخفیف` and display it in the red badge.
- **Effort:** **Low** (20 mins)

---

### Finding H-05: Missing Visual Product Showcase in Hero Section
- **File:** [templates/home.html](file:///c:/Users/shaha/OneDrive/Desktop/acc_shop/templates/home.html#L10-L36)
- **Issue:** The Hero banner consists solely of text on a dark gradient background with a blurred circular glow. There are no images of phone cases, fast chargers, powerbanks, or smart accessories.
- **Why It Matters:** Users judge an e-commerce site within 3 to 5 seconds. Without tangible visual product presentation, the page feels abstract and cold, depressing initial engagement and conversion.
- **Concrete Fix:** Restructure the Hero into a two-column responsive grid (`grid-cols-1 lg:grid-cols-12`):
  - Left column (lg:col-span-7): Heading, value props, search/chips, dual CTA.
  - Right column (lg:col-span-5): Floating product collage / showcase with high-res PNG/WebP images of flagship accessories with subtle floating badge cards (e.g., *"پاوربانک ۲۰۰۰۰ میلی‌آمپر"*, *"سوپر فست شارژ"*).
- **Effort:** **Medium** (1-2 hours)

---

### Finding H-06: Brand Cards Lack Brand Logos and Visual Polish
- **File:** [templates/home.html](file:///c:/Users/shaha/OneDrive/Desktop/acc_shop/templates/home.html#L122-L130)
- **Issue:** Brands are presented as plain text boxes with Persian names and monospace English slugs (`font-mono text-gray-400`).
- **Why It Matters:** Phone brands (Apple, Samsung, Xiaomi, Anker) are universally recognized by their logos. Plain text cards look like database debug lists rather than a premium retail catalog.
- **Concrete Fix:** Include monochrome or clean SVG/PNG brand logos inside each card, with subtle grayscale-to-color transition on hover.
- **Effort:** **Medium** (45 mins)

---

### Finding H-07: Trust Badges Aesthetic Clutter ("Fruit Salad" Colors)
- **File:** [templates/home.html](file:///c:/Users/shaha/OneDrive/Desktop/acc_shop/templates/home.html#L38-L79)
- **Issue:** The 4 trust feature cards utilize 4 unrelated accent colors: blue, emerald, amber, and purple.
- **Why It Matters:** Creates visual noise and dilutes brand identity.
- **Concrete Fix:** Unify the icon containers using a single cohesive brand palette (e.g. `bg-blue-50 text-blue-600 border border-blue-100` or neutral slate with blue hover), maintaining visual harmony.
- **Effort:** **Low** (15 mins)

---

### Finding H-08: Mobile Search Bar Causes Layout Shift and Header Crowding
- **File:** [templates/base.html](file:///c:/Users/shaha/OneDrive/Desktop/acc_shop/templates/base.html#L191-L203)
- **Issue:** On mobile screens, the search bar is rendered directly below the main navigation bar in the DOM, forcing the entire Hero banner down by 60px on mobile screens.
- **Why It Matters:** Pushes primary conversion elements below the fold on mobile devices.
- **Concrete Fix:** Integrate search smoothly or keep it compact with an expandable search trigger or clean inset search field with proper padding.
- **Effort:** **Medium** (30 mins)

---

### Finding H-09: Mobile Navigation Drawer Lacks Category Tree & Backdrop Overlay
- **File:** [templates/base.html](file:///c:/Users/shaha/OneDrive/Desktop/acc_shop/templates/base.html#L206-L220)
- **Issue:** The mobile drawer expands directly under the header without a dark backdrop overlay to dim the page, and only contains 3 basic links (Home, Products, Wholesale). None of the product categories are accessible from the mobile drawer.
- **Why It Matters:** Mobile visitors who open the hamburger menu cannot browse directly to specific categories (e.g. Powerbanks or Screen Protectors), adding 2+ unnecessary clicks to their shopping journey.
- **Concrete Fix:** Use an off-canvas drawer with an Alpine.js overlay (`@click="mobileMenuOpen = false"`), listing top categories with clean accordion submenus.
- **Effort:** **Medium** (1 hour)

---

### Finding H-10: Product Images Lack Explicit Dimensions & Lazy Loading
- **File:** [templates/components/product_card.html](file:///c:/Users/shaha/OneDrive/Desktop/acc_shop/templates/components/product_card.html#L8)
- **Issue:** Images are rendered as `<img src="{{ main_img.image.url }}" ...>` without `loading="lazy"` or explicit `width` and `height` attributes.
- **Why It Matters:** Causes Cumulative Layout Shift (CLS) as images load, degrading Google Core Web Vitals score.
- **Concrete Fix:** Add `loading="lazy"` and `decoding="async"` to all product card images, and enforce container aspect ratio `aspect-square`.
- **Effort:** **Low** (10 mins)

---

# PART 2: Findings for the Rest of the Project (Ordered by Priority)

### Finding R-01: Mobile Catalog Filter Sidebar Pushes Products Below Fold
- **File:** [templates/products/product_list.html](file:///c:/Users/shaha/OneDrive/Desktop/acc_shop/templates/products/product_list.html#L107-L204)
- **Issue:** On viewports under `1024px` (`lg`), the `<aside>` filter container renders above the product grid in a single column layout. A mobile user must scroll past categories, brand lists, and in-stock toggles (over 400px of vertical space) before reaching the first product.
- **Why It Matters:** Massive friction for mobile shoppers; significantly increases bounce rate on product catalog pages.
- **Concrete Fix:** On `< lg`, hide the sidebar by default and display a sticky/floating "فیلتر و مرتب‌سازی" (Filters & Sorting) button with active filter counter. Tapping it opens a slide-over bottom sheet or drawer using Alpine.js.
- **Effort:** **Medium** (1.5 hours)

---

### Finding R-02: Checkout Shipping Method Does Not Dynamically Update Order Total
- **File:** [templates/orders/checkout.html](file:///c:/Users/shaha/OneDrive/Desktop/acc_shop/templates/orders/checkout.html#L80-L158)
- **Issue:** Selecting different shipping options (e.g. Express Post vs Tipax vs Free courier) changes radio state, but the order summary sidebar still displays `+ هزینه ارسال` statically without adding the selected cost to the total payable amount.
- **Why It Matters:** Causes uncertainty and hesitation at the critical moment of purchase commitment.
- **Concrete Fix:** Add lightweight Alpine.js reactivity to the checkout form:
  ```html
  <div x-data="{ shippingCost: {{ methods_with_cost.0.cost|default:0 }}, baseSubtotal: {{ summary.subtotal }} }">
  ```
  Update `shippingCost` on radio change and compute `baseSubtotal + shippingCost` dynamically in Persian numbers.
- **Effort:** **Low** (25 mins)

---

### Finding R-03: Failed Payment Callback Lacks Direct "Retry Payment" Action
- **File:** [templates/payments/callback.html](file:///c:/Users/shaha/OneDrive/Desktop/acc_shop/templates/payments/callback.html#L33-L53)
- **Issue:** When a payment fails (gateway timeout, card limit, user cancellation), the callback screen only offers a single button: *"بازگشت به فروشگاه"* (Back to Store).
- **Why It Matters:** The user's order is still in `pending_payment` status with items reserved for 30 minutes! Forcing the user back to the home page leaves their order in limbo and results in lost sales.
- **Concrete Fix:** Provide a prominent primary button:
  ```html
  <a href="{% url 'orders:detail' order.order_number %}" class="btn-primary">
      تلاش مجدد برای پرداخت سفارش
  </a>
  ```
  Keep *"بازگشت به صفحه اصلی"* as a secondary ghost button.
- **Effort:** **Low** (15 mins)

---

### Finding R-04: Callback Page Styling Inconsistency & Unformatted Price
- **File:** [templates/payments/callback.html](file:///c:/Users/shaha/OneDrive/Desktop/acc_shop/templates/payments/callback.html#L6-L53)
- **Issue:** The callback template uses old utility styles: `rounded-lg`, `rounded-md`, and displays `{{ payment.amount_toman }} تومان` directly in English numbers without using the project's standard `format_price` filter.
- **Why It Matters:** Visual disconnect from the rest of the SaaS-style UI and raw unlocalized currency display.
- **Concrete Fix:** Update container to `rounded-2xl shadow-xs`, replace raw amount with `{{ payment.amount_toman|format_price }}`, and use unified `.btn-primary` class.
- **Effort:** **Low** (15 mins)

---

### Finding R-05: Cart Quantity Modification Requires Full Page Reloads
- **File:** [templates/cart/cart_detail.html](file:///c:/Users/shaha/OneDrive/Desktop/acc_shop/templates/cart/cart_detail.html#L98-L117)
- **Issue:** Clicking `+` or `-` in the cart submits an individual HTML form via standard POST, reloading the whole page every time quantity is modified.
- **Why It Matters:** Clunky and slow user experience, especially on slower mobile connections.
- **Concrete Fix:** Enhance cart updates with lightweight fetch/AJAX via Alpine.js or HTMX-style partial DOM updates, maintaining server-side form submission as graceful fallback.
- **Effort:** **Medium** (1-2 hours)

---

### Finding R-06: Profile Page Address Card Discrepancy
- **File:** [templates/accounts/profile.html](file:///c:/Users/shaha/OneDrive/Desktop/acc_shop/templates/accounts/profile.html#L47-L72)
- **Issue:** The address summary card in user profile uses older card styles (`rounded-lg`, `border-gray-100`, `text-sm`) while Orders and Wholesale cards use `rounded-xl`, `shadow-sm`, and modern border styling.
- **Why It Matters:** Visual inconsistency within the same 3-column dashboard grid.
- **Concrete Fix:** Standardize the address card container and item rows to match the unified `rounded-xl border border-gray-200` design token.
- **Effort:** **Low** (15 mins)

---

### Finding R-07: Lack of Password Visibility Toggle on Authentication Forms
- **File:** [templates/accounts/login.html](file:///c:/Users/shaha/OneDrive/Desktop/acc_shop/templates/accounts/login.html#L40-L49), [register.html](file:///c:/Users/shaha/OneDrive/Desktop/acc_shop/templates/accounts/register.html)
- **Issue:** Password fields do not offer a show/hide password toggle (eye icon).
- **Why It Matters:** On mobile devices, typing complex passwords in Persian/English input modes without verification leads to frequent login failures.
- **Concrete Fix:** Wrap the password input in an Alpine.js component `x-data="{ show: false }"` with an eye icon button toggling `:type="show ? 'text' : 'password'"`.
- **Effort:** **Low** (20 mins)

---

### Finding R-08: Missing Empty State for Search and Filter Combination
- **File:** [templates/products/product_list.html](file:///c:/Users/shaha/OneDrive/Desktop/acc_shop/templates/products/product_list.html#L217-L233)
- **Issue:** When no products match a filter, the empty state displays *"هیچ کالایی با مشخصات انتخابی یافت نشد"* with a single link to reset all filters.
- **Why It Matters:** Dead ends harm user retention.
- **Concrete Fix:** Provide suggested search tags (e.g. "پاوربانک", "کابل لایتنینگ", "شارژر سامسونگ") and display popular bestselling items below the empty state message.
- **Effort:** **Low** (30 mins)

---

# PART 3: Suggested Design Tokens

Based on the existing codebase (`static/css/input.css`, `tailwind.config.js`, and storefront templates), here is the consolidated design token system:

### 1. Color Palette

| Token Role | Tailwind Class | Hex / RGBA Value | Usage Context |
| :--- | :--- | :--- | :--- |
| **Primary Brand** | `blue-600` | `#2563eb` | Primary buttons, active tabs, main badges, brand logo |
| **Primary Hover** | `blue-700` | `#1d4ed8` | Button hover states, interactive link focus |
| **Primary Light / Tint** | `blue-50` | `#eff6ff` | Icon container backgrounds, active filter pills, notification tint |
| **Primary Border** | `blue-200` | `#bfdbfe` | Focused element borders, light card borders |
| **Dark Background (Hero/Footer)**| `slate-900` | `#0f172a` | Top bar, footer, hero gradient base |
| **Dark Gradient Mid** | `blue-950` | `#0b132b` | Hero banner gradient center |
| **Surface (Card / Page)** | `white` / `gray-50` | `#ffffff` / `#f8fafc` | Card backgrounds, page canvas |
| **Border Subtle** | `gray-200` / `slate-200`| `#e2e8f0` | Standard card borders, form input borders |
| **Border Light** | `gray-100` / `slate-100`| `#f1f5f9` | Inner dividers, table row borders |
| **Text Primary** | `gray-900` / `slate-900`| `#0f172a` | Main headings, product titles, bold prices |
| **Text Secondary** | `gray-600` / `slate-600`| `#475569` | Body paragraphs, meta descriptions, secondary labels |
| **Text Muted** | `gray-400` / `slate-400`| `#94a3b8` | Placeholders, SKUs, strikethrough original prices |
| **Success / B2B Partner** | `emerald-600` / `emerald-50` | `#059669` / `#ecfdf5` | Wholesale approved badges, in-stock indicators |
| **Warning / Reservation** | `amber-600` / `amber-50` | `#d97706` / `#fffbeb` | Order reservation countdown, pending review |
| **Danger / Out of Stock** | `red-600` / `red-50` | `#dc2626` / `#fef2f2` | Discount tags, out-of-stock badges, error alerts |

### 2. Spacing & Elevation

| Element Type | Border Radius Token | Shadow Token | Padding Token |
| :--- | :--- | :--- | :--- |
| **Form Inputs & Selects** | `rounded-[11px]` (11px) | `shadow-none` $\to$ `focus:ring-4 focus:ring-blue-500/10` | `py-2.5 px-3.5` (`0.65rem 0.95rem`) |
| **Primary Buttons** | `rounded-xl` (12px) | `shadow-md shadow-blue-500/20` | `py-3 px-5` or `py-2.5 px-4` |
| **Standard Cards** | `rounded-2xl` (16px) | `shadow-xs border border-gray-200` | `p-5 sm:p-6` |
| **Hero & Callout Banners** | `rounded-2xl` (16px) | `shadow-xl` / `shadow-lg` | `p-8 sm:p-12` |
| **Badges & Micro Chips** | `rounded-md` / `rounded-full`| `none` | `px-2 py-0.5` (`text-xs` / `text-[11px]`) |

### 3. Typography Hierarchy

| Style Role | Font Weight | Size Token | Line Height | Usage |
| :--- | :--- | :--- | :--- | :--- |
| **Hero Display** | Extrabold (800) | `text-3xl sm:text-5xl` | `leading-tight` | Main hero value statement |
| **Page H1** | Bold (700) | `text-2xl` | `leading-snug` | Page titles (Store, Checkout, Cart, Profile) |
| **Section H2** | Bold (700) | `text-xl` | `leading-snug` | Home sections ("دسته‌بندی‌های کالا", "جدیدترین‌ها") |
| **Card H3** | Semibold (600) | `text-sm sm:text-base` | `leading-normal` | Product title in card, form group header |
| **Body Standard** | Regular (400) | `text-sm` (14px) | `leading-relaxed` | Descriptions, specifications, instructions |
| **Microcopy / Meta** | Medium (500) | `text-xs` (12px) | `leading-normal` | Stock count, category links, breadcrumbs |
| **Sub-micro / Tech** | Regular (400) | `text-[11px]` | `leading-none` | SKU codes, copyright notices, secondary dates |

> [!NOTE]
> **Vazirmatn Weight Fix:** Currently, `templates/base.html` only loads `Vazirmatn-Regular.woff2` (400) and `Vazirmatn-Bold.woff2` (700). Adding `Vazirmatn-Medium.woff2` (500) and `Vazirmatn-SemiBold.woff2` (600) to the `@font-face` definitions will eliminate artificial browser font stretching and significantly improve text crispness.

---

# PART 4: 4-Phase Implementation Roadmap

Each phase is independent, scoped, and can be requested and implemented individually without breaking the application or existing unit tests.

```mermaid
flowchart TD
    Phase1["Phase 1: Home Page Conversion & Visual Elevation (Top Priority)"] --> Phase2["Phase 2: Catalog & Filter Experience Optimization"]
    Phase2 --> Phase3["Phase 3: Product Detail & Cart Friction Elimination"]
    Phase3 --> Phase4["Phase 4: Checkout, Post-Payment & System Design Polish"]
```

---

## Phase 1: Home Page Conversion & Visual Elevation (Top Priority)
**Goal:** Transform the home page into a high-converting, visually rich, audience-aware landing experience.

- [ ] **1.1. Audience-Conditioned Banners:** Wrap bottom wholesale callout in `templates/home.html` to display partner-specific benefits for wholesale users instead of registration prompts.
- [ ] **1.2. Category Visual Identification:** Assign distinct SVG icons for all primary accessory categories (Cases, Screen Protectors, Chargers & Cables, Powerbanks, Car Mounts, Audio).
- [ ] **1.3. Hero Section Visual Redesign:** Implement responsive two-column Hero layout featuring hero product renders, floating quick-perk cards, and balanced dual CTAs.
- [ ] **1.4. Brand Showcase Elevation:** Replace plain text brand pills with recognizable brand logos and clean hover interactions.
- [ ] **1.5. Product Card CTAs & Percentage Badges:** Update `templates/components/product_card.html` with calculated percentage discount badges and accessible action buttons.
- [ ] **1.6. Trust Features Palette Unification:** Harmonize the 4 trust cards to use clean, consistent brand styling without clashing multi-color accents.

---

## Phase 2: Catalog & Filter Experience Optimization
**Goal:** Deliver a frictionless product discovery experience across mobile and desktop viewports.

- [ ] **2.1. Mobile Off-Canvas Filter Drawer:** Move sidebar filters on `< lg` screens into an Alpine.js slide-out bottom sheet or drawer with active filter badge counter.
- [ ] **2.2. Enhanced Mobile Navigation Menu:** Add category quick-links and account status inside the mobile drawer.
- [ ] **2.3. Active Filter Enhancements & Reset Actions:** Add quick-clear tags and zero-result recovery with suggested categories and bestselling fallbacks.
- [ ] **2.4. Image CLS & Performance Optimization:** Add `loading="lazy"`, `decoding="async"`, and fixed container aspect ratios to all product grids.

---

## Phase 3: Product Detail & Cart Friction Elimination
**Goal:** Streamline product evaluation, variant selection, and cart management.

- [ ] **3.1. Mobile-Friendly Product Gallery:** Add swipe gesture support or bullet indicators for product image gallery on mobile devices.
- [ ] **3.2. Wholesale Quantity Stepper:** Add quick bulk quantity buttons (`+10`, `+50`, `+100`) for authenticated wholesale users on product detail.
- [ ] **3.3. Smooth Cart Line Updates:** Implement lightweight fetch/AJAX quantity update handling in `templates/cart/cart_detail.html` with instant subtotal calculation.
- [ ] **3.4. Compatible Models Filter Search:** Add an inline quick-search input above the compatible phone models list on product detail pages.

---

## Phase 4: Checkout, Post-Payment & System Design Polish
**Goal:** Eliminate checkout drop-offs, fix post-payment recovery, and finalize design system tokens.

- [ ] **4.1. Dynamic Checkout Shipping Cost Calculation:** Connect shipping radio buttons with real-time Alpine.js total updates in the checkout summary sidebar.
- [ ] **4.2. Payment Callback Page Modernization & Retry Action:** Unify callback screen styling with SaaS tokens, format prices via `format_price`, and provide prominent "Retry Payment" button for failed transactions.
- [ ] **4.3. Form UX Polish:** Add password show/hide toggles to login and registration forms.
- [ ] **4.4. Typography Token Completion:** Add Vazirmatn Medium (500) and SemiBold (600) font files to `@font-face` to ensure flawless Persian typographic rendering.
- [ ] **4.5. Full WCAG AA Contrast Audit:** Verify all muted text and badge combinations meet the 4.5:1 contrast requirement across both light and dark backgrounds.

---

*Report prepared and validated against the Mojanebi repository source files.*
