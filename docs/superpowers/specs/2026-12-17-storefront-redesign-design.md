# Storefront redesign (customer-facing pages)

## Why
The shop is sold to many clients, so the customer side has to feel premium and "alive" on a phone the moment a prospect opens the demo. The admin, security model and hosting stay as they are.

## Goals
- Smoother, more interactive feel: entrance and scroll-reveal motion, a nav that tightens on scroll, richer product cards.
- A page per product (`/p/<id>-<name-slug>`): shareable on WhatsApp/Instagram, findable on Google (own title, description, link-preview image, Product structured data, listed in sitemap.xml).
- Better photo galleries: swipe on phones, arrows/keyboard on desktop, thumbnails, tap to zoom.
- A slide-out bag from the right with quantity steppers, a "added to bag" confirmation and badge bump; a sticky "View bag" bar on phones once the bag has items.
- Shop grid: search box and sort (featured / price low-high / high-low / newest) alongside the category chips.

## Non-goals
- No admin redesign, no new admin settings, no database migration.
- No hosting change in this piece of work.

## Anti-goals (a failure even if it works)
- Weakening any OWASP control: no inline scripts or styles without the nonce, no `innerHTML` with store data, no new third-party scripts, CDNs or fonts beyond the existing Google Fonts list.
- Motion that ignores `prefers-reduced-motion`, or a page that breaks without JavaScript (products, product pages, FAQ and the enquiry form must work with JS off).
- Slower first load: no frameworks; vanilla JS and CSS only.

## Constraints
- Flask + Jinja templates, CSP with per-request nonce, store colours/fonts via CSS variables set from admin.
- Product URL uses the id as the source of truth; a wrong or old name slug 301-redirects to the current one. Hidden products return 404.
- Existing tests keep passing; new routes get tests (product page, slug redirect, hidden 404, sitemap, structured data escaping).

## Approaches considered
1. **Restyle in place (chosen)**: keep the Flask/Jinja app, rewrite site.css/site.js/templates, add one product route. Keeps every security control and test; fastest to ship.
2. Rebuild the storefront as a Next.js/React front end over a JSON API. Flashier tooling but doubles the attack surface, duplicates the security work, and Vercel's free plan forbids commercial client sites.
3. Bolt on a UI kit/animation library (e.g. GSAP, Swiper). Less code to write, but adds third-party JS to every store and loosens the CSP story.

## Left to the builder
Exact visual details (spacing, easing curves, card layout), structure of site.js, and how the quick view and product page share gallery code.
