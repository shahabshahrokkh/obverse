# AI Agent Guidelines & Workflow Rules — OBVERSE Project

## 1. Branching & Quality Gate

1. **Feature Branch Workflow:**
   - Work in feature branches (`feature/<task-name>` or `dev`) once `main` is deployed to production.
   - Never commit `.env`, secrets, or compiled CSS/media build artifacts that are gitignored.
2. **Quality Gate Validation:**
   - Before finalizing any phase or merging into `main`, verify:
     - `pytest` (all tests pass)
     - `ruff check .` (zero lint errors)
     - `ruff format --check .` (formatting verified)
     - `python manage.py check`
     - `python manage.py makemigrations --check --dry-run`
     - `npm run build:css` (Tailwind output compiled)

---

## 2. Architecture & Tech Stack Quick Reference

- **Backend:** Django 5.2, Python 3.12 (Modular Monolith: `core`, `accounts`, `products`, `pricing`, `cart`, `orders`, `shipping`, `payments`).
- **Database:** PostgreSQL 15+ (with `psycopg3` and `pg_trgm`).
- **Cache / Sessions / Rate Limiting:** Redis (LocMemCache in tests).
- **Frontend:**
  - **Homepage (`/`):** Full-viewport, zero-scroll (`overflow: hidden`) **OBVERSE Lookbook Slider** with shoppable hotspots, quick-view drawer, unified bag drawer, search & index overlays, magnifier lens, fullscreen mode, and custom cursor.
  - **Catalog, Product Detail, Account & Checkout (`/products/`, `/accounts/`, `/orders/`):** Minimalist Swiss-grid / studio aesthetic matching OBVERSE (`#e4e4e4` / `#f2f2f2`, `#0d0d0d`, `#1747e6`, `1px` hairlines), built with Django templates + Tailwind CSS v3 + Alpine.js CSP + vanilla JS modules.
- **Typography:** Bilingual — `Vazirmatn` for Persian UI text and `Inter Tight` for English brand marks, model codes, and tabular numbers.
- **Primary Currency:** Iranian Toman (`تومان`, integer-based) with ZarinPal checkout; Lookbook UI keeps a live currency switcher (`TMN` default + `USD`/`EUR`/`GBP`/`JPY` preview rates, extensible later).
- **Reference Blueprint:** `PLAN.md` — Phased roadmap for clothing domain adaptation and OBVERSE frontend integration.
