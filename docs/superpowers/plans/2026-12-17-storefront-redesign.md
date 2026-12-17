# Storefront Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the customer-facing shop feel premium and interactive, and give every product its own shareable, indexable page.

**Architecture:** Keep the Flask/Jinja app. Add one route (`/p/<id>-<slug>`), shared Jinja partials for the product card, gallery and bag, and rewrite `site.css` / `site.js` as vanilla CSS/JS. No migration; the slug is computed from the name.

**Tech Stack:** Flask 3, Jinja2, SQLAlchemy, pytest, vanilla JS (ES2017), CSS custom properties, Playwright (verification only, not a dependency).

**Spec:** `docs/superpowers/specs/2026-12-17-storefront-redesign-design.md`

## Global Constraints

- No new Python or JS dependencies, no CDNs, no third-party scripts; fonts only from the existing Google Fonts list.
- CSP unchanged: every `<script>`/`<style>` carries `nonce="{{ csp_nonce }}"`; no inline event handlers; no `style=` attributes set from templates.
- JS inserts store data with `textContent` / `setAttribute` only, never `innerHTML`.
- All motion is disabled under `prefers-reduced-motion: reduce`.
- With JS off: home lists products as links to product pages, product pages render fully, FAQ and enquiry form work.
- No database migration; no admin changes.
- `pytest -q` and `ruff check .` pass after every task.

## Review Focus

1. Product names with accents/emoji/only symbols ("Rosé", "✨", "---") → slug is ASCII, never empty (falls back to `item`). Test in Task 1.
2. Product description containing `</script>` → JSON-LD stays inside its script tag (escaped). Test in Task 2.
3. Old or wrong slug (`/p/3-old-name`) → 301 to canonical; non-numeric id (`/p/abc`) → 404, not 500. Test in Task 1.
4. Product with zero images → product page and card render without broken `<img>` and without JS errors. Test in Task 2 (HTML) and Task 4 (browser check).
5. Bag in localStorage holding a product that is now hidden or sold out → dropped silently on load (existing behaviour must survive the rewrite). Checked in Task 4.

---

### Task 1: Product URL and route

**Files:**
- Create: `storefront/text.py`
- Modify: `storefront/models.py`, `storefront/admin/routes.py`, `storefront/public/routes.py`
- Create: `storefront/templates/public/product.html` (minimal for now: extends base, shows `product.name`)
- Test: `tests/test_product_page.py`

**Interfaces:**
- Produces: `slugify(text: str) -> str` in `storefront/text.py` (NFKD → ASCII, lowercase, non-alnum runs → `-`, trimmed, max 60, fallback `"item"`). Admin's `_slugify` is replaced by this import.
- Produces: `Product.slug -> str` (property) and `Product.url_path -> str` (`f"/p/{id}-{slug}"`).
- Produces: route `public.product(ref: str)` at `/p/<ref>`; context `product`, `related` (up to 4 visible products from same category, excluding itself, else featured), `product_json` (dict in the same shape as home's `product_data` entries; factor home's dict-building into `_product_dict(site, p) -> dict` and reuse).

- [ ] **Step 1: Write failing tests**
  - `test_slugify_accents_and_symbols`: `slugify("Rosé Wrap Dress") == "rose-wrap-dress"`, `slugify("✨") == "item"`, `slugify("---") == "item"`.
  - `test_product_page_renders`: product "Rosé Wrap" id N → `GET /p/N-rose-wrap` 200, contains name and `GH₵450`.
  - `test_product_wrong_slug_redirects`: `GET /p/N-old` → 301, `Location` ends `/p/N-rose-wrap`; `GET /p/N` → 301 too.
  - `test_product_hidden_404`: hidden product → 404. `test_product_bad_ref_404`: `/p/abc` and `/p/999999-x` → 404.
- [ ] **Step 2:** `pytest tests/test_product_page.py -v` → FAIL (import error / 404).
- [ ] **Step 3:** Implement as per Interfaces. Parse `ref` with `re.fullmatch(r"(\d{1,9})(?:-[a-z0-9-]*)?", ref)`.
- [ ] **Step 4:** `pytest -q && ruff check .` → all pass.
- [ ] **Step 5:** Commit "Add product pages at /p/<id>-<slug>".

### Task 2: Product page content, SEO and sitemap

**Files:**
- Modify: `storefront/templates/public/product.html`, `storefront/templates/base.html` (blocks `title`, `meta`, `og_image`, `canonical`), `storefront/public/routes.py` (sitemap)
- Create: `storefront/templates/public/_macros.html` (move `icon()` here; add `product_card(p, site)` and `gallery(images, name)`); `home.html` imports from it
- Test: `tests/test_product_page.py`

**Interfaces:**
- Consumes: `Product.url_path`, `_product_dict`.
- Produces: macros `icon(name)`, `product_card(p, site)` (an `<a href=p.url_path data-product=id>` card; JS intercepts for quick view, JS-off follows link), `gallery(images, name)` (markup: `.gallery > .gallery-track > img*`, `.gallery-thumbs > button*`, prev/next buttons).
- Product page: breadcrumb (Shop / category / name), gallery, name, price + was-price, sizes, qty, Add to bag / WhatsApp ask button, description paragraphs, related products grid, `<link rel=canonical>`, `og:image` = first image, JSON-LD `Product` (name, description, image[], offers: price as decimal string, priceCurrency = store currency code, availability InStock/OutOfStock) rendered as `{{ ld|tojson }}` inside `<script type="application/ld+json" nonce>`.

- [ ] **Step 1: Failing tests**
  - `test_product_page_seo`: canonical href ends `/p/N-rose-wrap`; `<title>` starts "Rosé Wrap"; JSON-LD parses (extract between tags, `json.loads`) with `offers.price == "450.00"` and `availability` ending `InStock`.
  - `test_product_jsonld_escapes_script`: description `"</script><script>alert(1)</script>"` → raw `</script><script>alert(1)` does not appear in HTML.
  - `test_product_without_images`: renders 200, no `<img src="">`.
  - `test_sitemap_lists_products`: visible product path present, hidden one absent.
  - `test_home_cards_link_to_product_pages`: home HTML contains `href="/p/N-rose-wrap"`.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement. Currency code: add `Site.currency_code` property if not present (read `settings_schema.CURRENCIES`).
- [ ] **Step 4:** `pytest -q && ruff check .` → pass.
- [ ] **Step 5:** Commit "Product page content, structured data and sitemap".

### Task 3: Visual redesign (CSS + templates)

**Files:**
- Rewrite: `storefront/static/css/site.css`
- Modify: `storefront/templates/public/home.html`, `product.html`, `order_done.html`, `error.html` (class names only where needed)

Design calls (builder may refine): sticky translucent nav that shrinks after 40px scroll (`.nav.scrolled`); hero with staggered text entrance; `[data-reveal]` elements fade-up when in view; cards with image-swap on hover, quick-add pill on hover (desktop) and always-visible small bag button (touch); shop toolbar row = chips + search input + sort select; bag as right-side sheet sliding in (`dialog.drawer[open]` transform animation) and full-width bottom sheet under 640px; `.bagbar` sticky bottom bar on phones; toast `.toast` bottom-centre; gallery scroll-snap track with thumbs; zoom overlay. All colours/fonts from existing CSS variables.

- [ ] **Step 1:** Implement CSS and template markup (search `<input type=search id=shop-search>`, `<select id=shop-sort>` with values `featured|price-asc|price-desc|newest`; cards carry `data-price`, `data-name`, `data-created` (ISO), `data-index`).
- [ ] **Step 2:** `pytest -q && ruff check .` → pass.
- [ ] **Step 3:** Screenshot home and a product page at 1280×800 and 390×844 with JS **disabled**: layout intact, products visible and linked.
- [ ] **Step 4:** Commit "Redesign storefront styles".

### Task 4: Interactions (JS)

**Files:**
- Rewrite: `storefront/static/js/site.js` (single IIFE, sections: nav, reveal, shop filter/search/sort, gallery, quick view, bag, Paystack). Product page loads the same file; `#store-data` on product page carries `products: [product_json] + related dicts` plus same keys as home.

**Interfaces:**
- Keeps: `localStorage` key `storefront-bag-v1`, line shape `{id, size, qty}`, load-time filtering of unknown/sold-out ids, qty clamp 1–20, `window.__storefrontMessage`, Paystack request body and URL check (`https://checkout.paystack.com/` prefix) exactly as today.
- Note: on product page only that product + related are known, so `load()` must keep (not drop) lines whose id is unknown *on this page*, and render them only where known. Use a separate `known` check: drop only ids that are present and sold out; lines for ids absent from this page are kept but not rendered/totalled, and the bag shows "Open the shop to see all items" when any are hidden. Home page has all visible products, so there unknown ids are dropped as today.
- New: filter + search (case-insensitive substring on `data-name`) + sort combine; `aria-live` count "N pieces"; empty-state message.
- Gallery: scroll-snap track, arrows, ←/→ keys, thumbs sync via IntersectionObserver; click image → zoom overlay (Esc closes).
- Add to bag: toast "Added to bag" with "View bag" action, badge bump animation, `.bagbar` shows count + total on phones.
- Reveal: IntersectionObserver adds `.in` to `[data-reveal]`; skipped entirely under reduced motion (elements visible by default without JS: reveal styles apply only under `html.js`).

- [ ] **Step 1:** Implement.
- [ ] **Step 2:** `pytest -q && ruff check .` → pass.
- [ ] **Step 3:** Playwright check script (scratchpad, not committed): on home — filter chip, search "sage" leaves 1 card, sort price-asc orders by `data-price`, quick view opens, pick size, add → badge 1 and toast; reload → bag persists; open product page → add → bag count 2; product page with zero-image product → no console errors; inject a bag line for a hidden product id on home → dropped. Zero console errors and zero CSP violations throughout.
- [ ] **Step 4:** Screenshots desktop + mobile (home, open bag, product page) for the user.
- [ ] **Step 5:** Commit "Interactive storefront: gallery, search/sort, slide-out bag".

### Task 5: Docs

**Files:** `README.md` (features list: product pages, search/sort, gallery; roadmap: drop "Product detail pages for SEO"), `SECURITY.md` (A03 row: mention JSON-LD via `tojson`).

- [ ] **Step 1:** Edit. **Step 2:** `pytest -q && ruff check .`. **Step 3:** Commit "Document storefront redesign".
