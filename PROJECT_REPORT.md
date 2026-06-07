# ReFashionStore Technical Report

Comprehensive tour of the project so a new contributor can understand every moving part.

---

## 1. Solution Overview
- **Stack**: Django 5.0.4 running on Python 3.12, SQLite database, server-rendered HTML, vanilla JS for admin charts, and bespoke CSS.
- **Apps**: Single custom app `store_app` for storefront, catalog, cart, checkout, discounts, and admin telemetry.
- **Content Flow**: Requests arrive at Django, URLs defined in `ReFashionStore/urls.py`, routed to `store_app.views`. HTML templates live in `/templates`, leveraging template tags plus static assets in `/static`. Media uploads reside under `/media`.

---

## 2. Entry Point & Settings
### manage.py ([ReFashionStore/manage.py](manage.py))
Bootstrap script that sets `DJANGO_SETTINGS_MODULE` to `ReFashionStore.settings` and hands off to Django’s command utility.

### Settings ([ReFashionStore/ReFashionStore/settings.py](ReFashionStore/settings.py))
- Calculates `BASE_DIR` and enables `DEBUG` for development.
- Registers Django contrib apps plus `store_app`.
- Middleware chain is Django defaults for security/session/auth/CSRF/etc.
- Template engine looks in `/templates` and app templates; includes built-in context processors.
- Uses SQLite (`db.sqlite3`) with default auth validators.
- Static assets: served from `/static`, uploaded media from `/media`.
- Enforces **Python 3.12** and **Django 5.0.4** at import time to avoid drift.

### URL routing ([ReFashionStore/ReFashionStore/urls.py](ReFashionStore/urls.py))
- `/admin/` → Django admin.
- `/` → `store_app.urls` (storefront).
- Under `DEBUG`, maps static and media URLs to local folders for development convenience.

### WSGI ([ReFashionStore/ReFashionStore/wsgi.py](ReFashionStore/wsgi.py))
Standard Django WSGI application factory used by deployment servers.

---

## 3. store_app Application
### URLs ([store_app/urls.py](store_app/urls.py))
Defines customer-facing routes:
1. `/` → `index`
2. `/cart/` → `cart_detail`
3. `/cart/add/<product_id>/` → `cart_add`
4. `/cart/remove/<product_id>/` → `cart_remove`
5. `/checkout/` → `checkout`

### Models ([store_app/models.py](store_app/models.py))
- **Choice enums**: `CategoryChoices` (Men/Women/Child) and `SizeChoices`.
- **Product**: Core catalog entity with description, price, condition, category, JSON list of available sizes, optional discount window, image, and `is_sold` flag. Helper methods:
  - `has_size(size)` handles one-size SKUs and validates user selections.
  - `_discount_window_active` / `_product_discount_active` ensure time-boxed discounts only trigger within configured windows.
  - `active_discount_percentage` merges product-level and category-wide markdowns.
  - `get_sale_price()` returns rounded decimal price after discount.
- **Coupon**: Stores code, discount amount, percentage flag, and active state.
- **Order / OrderItem**: Checkout persistence. Orders track customer info, last 4 card digits, total paid, timestamp. Items link to products (PROTECT to keep history) and hold the chosen size.
- **CategoryDiscount**: Optional category-wide discount with unique constraint and helper `active_percentage_for(category)` to compute effective percentages per category.

### Admin Customization ([store_app/admin.py](store_app/admin.py))
- Custom `ProductAdminForm` surfaces multi-select sizes with checkboxes.
- `ProductAdmin` shows sale price, thumbnail preview, fieldsets for organization, and search/filter functionality.
- Registers `Coupon`, `Order`, `OrderItem`, `CategoryDiscount` with tailored list displays.
- Overrides admin branding strings to "Refession Store" and sets `index_template` to the bespoke dashboard.

### Template Tags
- **Storefront tags** ([store_app/templatetags/storefront_tags.py](store_app/templatetags/storefront_tags.py)):
  - `lookup` safe dictionary lookup.
  - `size_label`/`category_label` convert codes to human labels.
- **Dashboard tags** ([store_app/templatetags/dashboard_tags.py](store_app/templatetags/dashboard_tags.py)) power the admin homepage:
  - `headline_metrics()` aggregates last-30-day revenue/orders, average order, sold pieces, and live inventory.
  - `sales_trend(days)` returns JSON arrays for Chart.js line graph of revenue over the last `days`.
  - `inventory_breakdown()` counts live inventory per category for Chart.js doughnut.
  - `latest_orders(limit)` fetches most recent orders for the dashboard table.

### Views ([store_app/views.py](store_app/views.py))
Helpers:
- `_catalog_categories(include_empty=True)` counts unsold items per category, guaranteeing Men/Women/Child chips always render with counts.
- `_base_context()` stuffs `brand_name` and nav categories into every template.
- `_get_cart()` normalizes the cart representation stored in the session (list of `{product_id, size}` dicts).
- `_cart_items()` fetches actual `Product` objects, groups by product/size combinations, tallies quantities, and calculates `line_total`, `unit_price`, and `base_price` for templates.

Primary endpoints:
1. **index(request)**
   - Base queryset: unsold products ordered newest first.
   - Category filtering done in SQL; size filtering done in Python via `Product.has_size()` (works across DBs, including SQLite which lacks JSON contains).
   - Builds context with filter metadata, size options, active filters, and passes to `index.html`.
2. **cart_add(request, product_id)**
   - Guarded to POST only; ensures required sizes selected if applicable.
   - Appends entry to session cart, sets `request.session.modified`, and emits success/error flash messages.
3. **cart_remove(request, product_id)**
   - Removes the first matching product/size combination from session cart and persists the change.
4. **cart_detail(request)**
   - Computes cart lines and subtotal via `_cart_items()`.
   - On POST, captures a coupon code, validates against active `Coupon` records, and stores it in session.
   - Applies coupon (percentage or fixed) but never allows discounts beyond subtotal.
   - Renders `cart.html` with totals, active coupon, and bag contents.
5. **checkout(request)**
   - Redirects home if cart empty (prevents bookmarking the page mid-session).
   - Recomputes totals + coupon, same as cart.
   - On POST, validates that `card_number` is exactly 16 digits using regex. If invalid, re-renders with `error` message.
   - Creates `Order` row capturing customer info and last 4 digits, iterates cart lines to create `OrderItem` rows, flips `Product.is_sold=True`, clears session cart/coupon, and redirects to `index`.

---

## 4. Templates & Frontend
### Layout ([templates/base.html](templates/base.html))
- Loads Google Fonts and `static/css/custom.css`.
- Header contains brand mark plus nav actions (“Collection”, “Cart” with pill count derived from session, “Express Checkout”).
- Flash message stack shows success/error notices from Django’s messaging framework.
- Footer repeats brand and motto.

### Storefront ([templates/index.html](templates/index.html))
- Hero section tagline with CTA buttons (bag review + scroll to catalog).
- Filter panel forms:
  - Category chips (buttons) using `_catalog_categories` data, including inventory counts, `aria-pressed` for accessibility.
  - Size dropdown with `SizeChoices`; includes filter + reset controls.
- Product grid iterates `products`:
  - Lazy-loaded image, optional badge showing active discount %, condition, brand/name, truncated description.
  - Pricing cluster showing strike-through when discount active.
  - Add-to-bag form with size selector (or one-size note) and CSRF token.

### Cart ([templates/cart.html](templates/cart.html))
- Intro copy summarizing count of pieces.
- `cart-lines` list each item with image, brand, condition, size, quantity, price cluster, and accessible remove form (hidden size field ensures removal of correct variation).
- Sidebar coupon form posts back to same view; totals break down subtotal, discount, grand total, ending with CTA to checkout.

### Checkout ([templates/checkout.html](templates/checkout.html))
- Summary card mirrors cart totals, enumerating each item and quantity.
- Checkout form collects name, email, address, and 16-digit card number (`pattern="\d{16}"` + `maxlength=16`).
- Error banner displays when views pass `error` in context.

### Admin Skin ([templates/admin/base_site.html](templates/admin/base_site.html))
- Extends Django admin base, injecting dashboard styles and custom branding header with "Refession Store" and quick storefront link.

### Admin Dashboard ([templates/admin/dashboard.html](templates/admin/dashboard.html))
- Calls dashboard template tags to prefetch metrics + chart data, then renders metric tiles, Chart.js charts (line + doughnut), and a “Latest Orders” table. Embeds CDN Chart.js script plus initialization logic reading JSON payloads from `data-chart` attributes.

---

## 5. Static Assets
### custom.css ([static/css/custom.css](static/css/custom.css))
- Declares CSS variables for the light luxury palette (`--ink`, `--gold`, `--ivory`, etc.) and consistent drop shadows.
- Global reset sets typography, gradient background, and selection colors.
- `.shell-nav`, `.nav-link`, `.nav-link.ghost` configure header, pill nav buttons, focus-visible outlines, and hover/active states (including Express Checkout’s gold highlight when pressed).
- Utility styles for hero section, CTA buttons, filter chips, size selectors, product cards (glassmorphism backgrounds), forms, cart layout, summaries, and responsive breakpoints down to 600px.
- Form controls share a `focus-visible` outline and consistent pill styling; buttons define hover/active/disabled states and maintain readability on the new light theme.
- Cart remove button restyled as outlined pill for visibility, flash messages and footer align with palette, and CSS grid/flex patterns drive layout responsiveness.

### admin-dashboard.css ([static/css/admin-dashboard.css](static/css/admin-dashboard.css))
- Sets neon-on-dark aesthetic for Django admin login + dashboard.
- Defines layout for metric grid, panels, Chart.js canvases, recent orders table, and ensures consistent typography/casing for admin KPIs.

---

## 6. Template Tags & Chart Data
- `dashboard_tags` produce serialized JSON for Chart.js; JavaScript in `dashboard.html` parses from `data-chart` attributes, instantiating line/doughnut charts without hitting extra views.
- `storefront_tags` keep templates clean by translating enum codes, e.g., `{{ product.category|category_label }}`.

---

## 7. Request Lifecycle Summary
1. **Browse catalog**: `/` loads inventory context, filters applied via GET params `category` and `size`.
2. **Add to cart**: POST `/cart/add/<id>/` validates size availability → success message → redirect to `/cart/`.
3. **Cart management**: `/cart/` shows aggregated lines, allows removal or coupon submission; coupon POST simply sets `request.session["coupon_code"]` and redirects (PRG pattern).
4. **Checkout**: `/checkout/` recalculates totals, ensures cart not empty; POST validates card pattern, creates order/items, flips products to sold, clears cart/coupon, then redirects to `/`.
5. **Admin workflow**: Logging into Django admin exposes the skinned dashboard with metrics, Chart.js visualizations, quick access to catalog/order models, and ability to edit products (multi-size form), coupons, category discounts, etc.

---

## 8. Media & Static Pipeline
- Product images stored under `media/products/`, uploaded via admin `ImageField`.
- Development uses `django.conf.urls.static` to serve `MEDIA_URL` and `STATIC_URL`. Production would rely on a proper static server/collectstatic process.

---

## 9. Extensibility Notes
- Size filtering is intentionally done in Python to stay compatible with SQLite’s limited JSON support. Switching to PostgreSQL would allow moving the filter into SQL for performance.
- Category chips currently render inside `index.html`’s filter form; if reintroducing a global category rail, reuse `_catalog_categories()` context data already available in `_base_context()`.
- Payment processing is placeholder-only (card number stored only as last four digits). Integrating a gateway would replace the regex check with actual tokenization.

---

This document provides file-by-file understanding across configuration, models, views, templates, admin customizations, and styling, enabling anyone to onboard quickly and extend the ReFashionStore codebase with confidence.
