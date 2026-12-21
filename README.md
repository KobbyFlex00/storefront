# Storefront

A resellable, single-page **fashion & lifestyle storefront** with a phone-friendly admin dashboard.
Customers browse the collection, build a bag and send the order straight to the store's **WhatsApp**, or use an enquiry form.
Store owners change *everything* themselves: name, logo, colours, fonts, hero video, products, FAQ and contact details. No code required.

Built to be deployed once per client: one codebase, many stores.

## What's in it

**Storefront (public)**
- Hero with video or image, brand story, a "Shop the edit" grid with category filters, FAQ, a closing banner, order section and footer
- Product quick view, plus a **page for every product** (`/p/12-rose-wrap-dress`) that customers can share on WhatsApp/Instagram and Google can index (own title, link preview, Product structured data, listed in `sitemap.xml`)
- Swipeable photo galleries with thumbnails and tap-to-zoom
- Search and sort (featured, newest, price) alongside the category filters
- Slide-out bag with quantity steppers, an "added to bag" confirmation and a sticky "View bag" bar on phones
- Smooth entrance and scroll animations (switched off for visitors who ask their device for reduced motion); everything still works with JavaScript off
- **Bag → WhatsApp checkout**: an itemised message with sizes, quantities, total and delivery location
- **Pay online with Paystack**: card and Mobile Money (MTN MoMo, Telecel Cash, AirtelTigo, M-Pesa…) in GHS, NGN, KES, ZAR or USD
- Enquiry form (saved to the dashboard, optionally emailed to the owner)
- SEO title/description, link-preview image, favicon, `sitemap.xml`, `robots.txt`
- Mobile-first, accessible, respects reduced-motion

**Admin (`/admin`)**
- **Look & content**: store name, logo, browser icon, 5 brand colours, 6 font pairings, currency (GHS, NGN, KES, ZAR, USD, GBP, EUR), every piece of text, and show/hide for each section
- **Products**: price, sale price, sizes, category, multiple photos (auto-resized), featured, sold out, hidden, sort order
- **Orders** (paid online, with a "to send" / "sent" workflow), **Categories**, **FAQ**, **Enquiries inbox** (with one-tap WhatsApp reply), **Security log**, **Account** (change password)
- **Support tools** (only for you, the developer): store health, unlock or reset the owner's login, add owner logins

**Security**: hardened against the OWASP Top 10. See [SECURITY.md](SECURITY.md).

## Run it locally

```bash
python -m venv .venv && . .venv/bin/activate
```
```bash
pip install -r requirements-dev.txt
```
```bash
cp .env.example .env   # then edit ADMIN_PASSWORD
```
```bash
flask db upgrade && flask ensure-admin && flask seed-demo && flask run
```

Open http://localhost:5000 for the shop and http://localhost:5000/admin for the dashboard.

Tests and checks:

```bash
pytest -q && ruff check . && pip-audit -r requirements.txt
```

## Your support login (superadmin in every store)

You get one login that works in **every** client store, so you can fix things remotely. Because it opens every store, it's protected by a strong password **and** an authenticator-app code (2FA). Production refuses it without 2FA.

1. Once, on your own computer, run the command below and follow the prompts:
   ```bash
   flask superadmin-setup
   ```
   It prints three values and a setup key for your authenticator app (Google Authenticator, Authy, 1Password…).
2. Paste the same `SUPERADMIN_USERNAME`, `SUPERADMIN_PASSWORD_HASH` and `SUPERADMIN_TOTP_SECRET` into **each** store's Vercel environment variables. Only a hash of your password is stored, never the password itself.
3. Sign in at `https://<store>/admin` with your support username, password and the 6-digit code. You'll see **Support tools** in the menu.

Being open with clients: the owner's **Account** page says that support access exists, and every support sign-in and action shows up in their **Security log**. Mention it in your service agreement.
To revoke access to a store, delete the three variables there and redeploy. To change your password everywhere, run `superadmin-setup` again and update each store; old support sessions are signed out.

## Paystack (card + Mobile Money)

1. The client creates a Paystack account (paystack.com) for their business and gives you their **secret key**. Use `sk_test_…` first, then `sk_live_…`.
2. Set `PAYSTACK_SECRET_KEY` in that store's Vercel environment variables.
3. In the Paystack dashboard → Settings → API Keys & Webhooks, set the **webhook URL** to `https://<store-domain>/paystack/webhook`.
4. The store currency must be GHS, NGN, KES, ZAR or USD (Admin → Look & content → Brand). The owner can switch online payment off under **Payments**. WhatsApp ordering always stays available.
5. Paid orders appear under **Orders** (and are emailed to the owner if SMTP is set).

Money goes straight from Paystack to the client's bank or MoMo account. The store never sees card details.

## Hosting: Vercel + Neon

Each client store is one **Vercel project** (runs the app) plus one **Neon database** (stores everything, photos included).
- **Neon free plan**: plenty for a small shop, and it never deletes or pauses your data.
- **Vercel**: the free Hobby plan is for personal, non-commercial use, so it's fine for building and showing demos. Once you are paid for client stores, use **Vercel Pro** ($20/month for your account, covering all your client projects).
- The site doesn't "sleep": a visitor never waits for a server to wake up.
- **Upload limit**: Vercel accepts at most 4.5 MB per request, so the admin shrinks photos in the browser before uploading (the server re-encodes them anyway). Hero videos must be under 4 MB.

## New client in 10 minutes

1. **Database**: in Neon, create a project for the client. From **Connect**, copy the *pooled* connection string (host contains `-pooler`) and the *direct* one.
2. **Project**: in Vercel, go to **Add New → Project** and import this GitHub repo. Vercel detects Flask by itself.
3. **Environment variables** (in the import screen, or later under **Settings → Environment Variables**; tick **Production** only):
   - `DATABASE_URL` (pooled) and `DATABASE_URL_UNPOOLED` (direct)
   - `SECRET_KEY`: a long random value. Generate one with `python -c "import secrets; print(secrets.token_urlsafe(48))"`
   - `ADMIN_USERNAME` and a long `ADMIN_PASSWORD`
   - Your three `SUPERADMIN_*` values (same in every store)
   - The client's `PAYSTACK_SECRET_KEY` (optional; see above)
   - Optional `SMTP_*` to email enquiries (a Gmail app password works)
4. **Deploy**. Each production deploy first updates the database (`flask db upgrade`) and creates the owner login, then goes live. If a step fails, the build fails and the old version stays live.
5. **Brand it**: sign in at `https://<project>.vercel.app/admin` → **Look & content**, and set the name, logo, colours, fonts, hero, WhatsApp number and socials.
6. **Products**: add categories, then products with photos. *(Optional demo for a sales pitch: on your computer, run `flask seed-demo` with `DATABASE_URL` set to the client's direct Neon URL. Delete the demo products before handing over.)*
7. **Domain**: add the client's domain under **Settings → Domains**, then set `ALLOWED_HOSTS` to it (e.g. `myshop.com,www.myshop.com`) and redeploy. The `.vercel.app` production address is allowed automatically; any other address gets a 400.
8. Ask the client to change their password under **Account**.

Production settings (secure cookies, HSTS, required `SECRET_KEY`) switch on automatically on Vercel. Preview deployments of other branches never touch the database schema.

### Reusing a store as a template

```bash
flask export-store template.store.json
```
```bash
flask import-store template.store.json --replace
```

Export copies settings, categories, products, FAQ and photos (never logins or enquiries). Import it into a new client's database to start from a design you've already built.

### Customising further (developers)

- **A new editable field**: add one line to `storefront/settings_schema.py` and use `{{ site.<key> }}` in a template. It appears in the admin automatically, and no migration is needed.
- **Look**: `storefront/static/css/site.css` uses CSS variables (`--primary`, `--accent`, `--bg`, `--surface`, `--text`, `--font-head`, `--font-body`) fed from the admin settings.
- **Font pairs / currencies**: `FONT_PAIRS` and `CURRENCIES` in `settings_schema.py`.

## Stack

Flask · SQLAlchemy/Alembic · Flask-Login · Flask-WTF (CSRF) · Pillow · Postgres (Neon) or SQLite locally · Vercel.
Uploaded images and videos are stored in the database, so a store has no external file storage to manage (Vercel functions have no lasting disk).

## Roadmap ideas

- Multiple stores served from one deployment
