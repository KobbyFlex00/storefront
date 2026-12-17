import logging
import re
import smtplib
from email.message import EmailMessage

from flask import Blueprint, Response, abort, current_app, flash, redirect, render_template, request, url_for
from markupsafe import escape
from sqlalchemy.orm import joinedload, selectinload

from ..extensions import db
from ..models import FAQ, Category, Enquiry, Media, Product, ProductImage
from ..security import client_ip, rate_limited
from ..settings_schema import EMAIL_RE
from ..site import get_site

bp = Blueprint("public", __name__)
log = logging.getLogger("storefront.public")

ENQUIRY_LIMITS = {"name": 100, "email": 200, "phone": 40, "items": 2000, "location": 200}


# Load images (without the image bytes) and categories up front, so pages don't run a query per product.
CARD_LOAD = (
    selectinload(Product.images).joinedload(ProductImage.media).defer(Media.data),
    joinedload(Product.category),
)


def _catalogue():
    categories = Category.query.order_by(Category.position, Category.name).all()
    products = (
        Product.query.options(*CARD_LOAD)
        .filter_by(visible=True)
        .order_by(Product.featured.desc(), Product.position, Product.created_at.desc())
        .all()
    )
    used = {p.category_id for p in products}
    return [c for c in categories if c.id in used], products


def _product_dict(site, p: Product) -> dict:
    """Data for the cart/quick-view script; rendered with |tojson so it is safe inside <script>."""
    return {
        "id": p.id,
        "name": p.name,
        "url": p.url_path,
        "price": p.current_price_minor,
        "priceText": site.money(p.current_price_minor),
        "wasText": site.money(p.price_minor) if p.on_sale else "",
        "sizes": p.size_list,
        "soldOut": p.sold_out,
        "description": p.description,
        "images": [img.media.url for img in p.images],
        "category": p.category.slug if p.category else "",
    }


def _store_data(site, products: list[Product]) -> dict:
    """Every visible product, so the bag can price and show all its lines on any page."""
    return {
        "products": [_product_dict(site, p) for p in products],
        "currency": site.currency_symbol,
        "store": site.store_name,
        "whatsapp": site.raw("whatsapp"),
        "cart": site.enable_cart,
    }


@bp.route("/")
def home():
    site = get_site()
    categories, products = _catalogue()
    faqs = FAQ.query.filter_by(visible=True).order_by(FAQ.position, FAQ.id).all()
    return render_template(
        "public/home.html",
        categories=categories,
        products=products,
        store_data=_store_data(site, products),
        faqs=faqs,
        has_faq=bool(faqs),
    )


def _has_faq() -> bool:
    return db.session.query(FAQ.query.filter_by(visible=True).exists()).scalar()


PRODUCT_REF = re.compile(r"(\d{1,9})(?:-[a-z0-9-]*)?")


@bp.route("/p/<ref>")
def product(ref: str):
    m = PRODUCT_REF.fullmatch(ref)
    if not m:
        abort(404)
    p = db.session.get(Product, int(m.group(1)))
    if p is None or not p.visible:
        abort(404)
    canonical = f"{p.id}-{p.slug}"
    if ref != canonical:
        return redirect(url_for("public.product", ref=canonical), code=301)
    site = get_site()
    catalogue = _catalogue()[1]
    others = Product.query.options(*CARD_LOAD).filter(Product.visible.is_(True), Product.id != p.id)
    related = []
    if p.category_id:
        related = others.filter_by(category_id=p.category_id).order_by(Product.position, Product.id).limit(4).all()
    if len(related) < 4:
        seen = {r.id for r in related}
        extra = others.order_by(Product.featured.desc(), Product.position, Product.id).limit(8).all()
        related += [r for r in extra if r.id not in seen][: 4 - len(related)]
    return render_template(
        "public/product.html",
        product=p,
        related=related,
        abs_images=[request.url_root.rstrip("/") + img.media.url for img in p.images],
        store_data=_store_data(site, catalogue),
        has_faq=_has_faq(),
    )


@bp.route("/enquiry", methods=["POST"])
def enquiry():
    site = get_site()
    form = {k: (request.form.get(k) or "").strip() for k in ENQUIRY_LIMITS}
    # Honeypot: real people never see or fill this field.
    if request.form.get("website"):
        flash(site.enquiry_success, "success")
        return redirect(url_for("public.home", _anchor="order"))
    errors = []
    if not form["name"]:
        errors.append("Please add your name.")
    if not form["phone"]:
        errors.append("Please add a phone number so we can reach you.")
    if not form["items"]:
        errors.append("Tell us what you'd like to order.")
    if form["email"] and not EMAIL_RE.match(form["email"]):
        errors.append("That email address doesn't look right.")
    for key, limit in ENQUIRY_LIMITS.items():
        if len(form[key]) > limit:
            errors.append(f"The {key} field is too long.")
    if errors:
        for e in errors:
            flash(e, "danger")
        return redirect(url_for("public.home", _anchor="order"))
    if rate_limited(f"enquiry:{client_ip()}", limit=5, window_seconds=60 * 60):
        flash("You've sent several enquiries already. Please message us on WhatsApp instead.", "danger")
        return redirect(url_for("public.home", _anchor="order"))

    enq = Enquiry(**form)
    db.session.add(enq)
    db.session.commit()
    _email_owner(site, enq)
    flash(site.enquiry_success, "success")
    return redirect(url_for("public.home", _anchor="order"))


def _email_owner(site, enq: Enquiry) -> None:
    cfg = current_app.config
    to = site.enquiry_email
    if not (cfg["SMTP_HOST"] and to):
        return
    msg = EmailMessage()  # rejects CR/LF in headers, so no header injection
    msg["Subject"] = f"New order enquiry from {enq.name[:60]}"
    msg["From"] = cfg["SMTP_FROM"] or cfg["SMTP_USER"]
    msg["To"] = to
    if enq.email:
        msg["Reply-To"] = enq.email
    msg.set_content(
        f"Name: {enq.name}\nPhone: {enq.phone}\nEmail: {enq.email}\nDelivery: {enq.location}\n\n"
        f"Order:\n{enq.items}\n\nSee all enquiries at {url_for('admin.enquiries', _external=True)}"
    )
    try:
        with smtplib.SMTP(cfg["SMTP_HOST"], cfg["SMTP_PORT"], timeout=10) as smtp:
            smtp.starttls()
            if cfg["SMTP_USER"]:
                smtp.login(cfg["SMTP_USER"], cfg["SMTP_PASSWORD"])
            smtp.send_message(msg)
    except (OSError, smtplib.SMTPException):
        log.exception("Could not email enquiry %s; it is saved in the dashboard.", enq.id)


@bp.route("/robots.txt")
def robots():
    body = f"User-agent: *\nDisallow: /admin\nSitemap: {url_for('public.sitemap', _external=True)}\n"
    return Response(body, mimetype="text/plain")


@bp.route("/sitemap.xml")
def sitemap():
    urls = [url_for("public.home", _external=True)]
    for p in Product.query.filter_by(visible=True).order_by(Product.id):
        urls.append(url_for("public.product", ref=f"{p.id}-{p.slug}", _external=True))
    body = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + "".join(f"<url><loc>{escape(u)}</loc></url>" for u in urls)
        + "</urlset>"
    )
    return Response(body, mimetype="application/xml")


@bp.route("/healthz")
def healthz():
    return {"ok": True}
