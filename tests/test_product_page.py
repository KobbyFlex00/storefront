import json
import re

from storefront.extensions import db
from storefront.models import Category, Product
from storefront.text import slugify


def _product(**kw):
    cat = Category(name="Dresses", slug="dresses")
    defaults = {"name": "Rosé Wrap", "price_minor": 45000, "category": cat, "sizes": "S, M"}
    defaults.update(kw)
    p = Product(**defaults)
    db.session.add(p)
    db.session.commit()
    return p


def test_slugify_accents_and_symbols():
    assert slugify("Rosé Wrap Dress") == "rose-wrap-dress"
    assert slugify("✨") == "item"
    assert slugify("---") == "item"
    assert len(slugify("a" * 200)) == 60


def test_product_page_renders(client):
    p = _product()
    resp = client.get(f"/p/{p.id}-rose-wrap")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Rosé Wrap" in html
    assert "GH₵450" in html


def test_product_wrong_slug_redirects(client):
    p = _product()
    for ref in (f"{p.id}-old", str(p.id)):
        resp = client.get(f"/p/{ref}")
        assert resp.status_code == 301
        assert resp.headers["Location"].endswith(f"/p/{p.id}-rose-wrap")


def test_product_hidden_404(client):
    p = _product(visible=False)
    assert client.get(f"/p/{p.id}-rose-wrap").status_code == 404


def test_product_bad_ref_404(client):
    assert client.get("/p/abc").status_code == 404
    assert client.get("/p/999999-x").status_code == 404
    assert client.get("/p/1-<script>").status_code == 404


def _jsonld(html):
    m = re.search(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', html, re.S)
    assert m, "no JSON-LD block"
    return json.loads(m.group(1))


def test_product_page_seo(client):
    p = _product(description="Soft satin.\nMidi length.")
    html = client.get(f"/p/{p.id}-rose-wrap").get_data(as_text=True)
    assert re.search(rf'<link rel="canonical" href="[^"]*/p/{p.id}-rose-wrap">', html)
    assert re.search(r"<title>Rosé Wrap", html)
    ld = _jsonld(html)
    assert ld["@type"] == "Product"
    assert ld["offers"]["price"] == "450.00"
    assert ld["offers"]["priceCurrency"] == "GHS"
    assert ld["offers"]["availability"].endswith("InStock")


def test_product_sold_out_availability(client):
    p = _product(sold_out=True)
    ld = _jsonld(client.get(f"/p/{p.id}-rose-wrap").get_data(as_text=True))
    assert ld["offers"]["availability"].endswith("OutOfStock")


def test_product_jsonld_escapes_script(client):
    p = _product(description="</script><script>alert(1)</script>")
    html = client.get(f"/p/{p.id}-rose-wrap").get_data(as_text=True)
    assert "</script><script>alert(1)" not in html
    assert _jsonld(html)["description"].startswith("</script>")


def test_product_without_images(client):
    p = _product()
    html = client.get(f"/p/{p.id}-rose-wrap").get_data(as_text=True)
    assert 'src=""' not in html


def test_related_products_exclude_self_and_hidden(client):
    p = _product()
    db.session.add(Product(name="Sage Set", price_minor=100, category=p.category))
    db.session.add(Product(name="Secret", price_minor=100, category=p.category, visible=False))
    db.session.commit()
    html = client.get(f"/p/{p.id}-rose-wrap").get_data(as_text=True)
    assert "Sage Set" in html
    assert "Secret" not in html


def test_sitemap_lists_products(client):
    p = _product()
    hidden = Product(name="Hidden One", price_minor=100, visible=False)
    db.session.add(hidden)
    db.session.commit()
    xml = client.get("/sitemap.xml").get_data(as_text=True)
    assert f"/p/{p.id}-rose-wrap" in xml
    assert f"/p/{hidden.id}-" not in xml


def test_home_cards_link_to_product_pages(client):
    p = _product()
    html = client.get("/").get_data(as_text=True)
    assert f'href="/p/{p.id}-rose-wrap"' in html


def test_faq_links_hidden_without_visible_faqs(client):
    from storefront.models import FAQ
    p = _product()
    db.session.add(FAQ(question="Hidden?", answer="Yes", visible=False))
    db.session.commit()
    for url in ("/", f"/p/{p.id}-rose-wrap"):
        assert "#faq" not in client.get(url).get_data(as_text=True), url
    db.session.add(FAQ(question="Shipping?", answer="Yes", visible=True))
    db.session.commit()
    for url in ("/", f"/p/{p.id}-rose-wrap"):
        assert "#faq" in client.get(url).get_data(as_text=True), url


def test_qty_stepper_only_with_cart(client):
    from storefront.models import Setting
    p = _product()
    db.session.add(Setting(key="enable_cart", value="0"))
    db.session.commit()
    for url in ("/", f"/p/{p.id}-rose-wrap"):
        assert "data-qty-value" not in client.get(url).get_data(as_text=True), url


def test_product_page_query_count(app, client):
    """Queries for the product and home pages must not grow with the catalogue (no N+1)."""
    from sqlalchemy import event

    from storefront.models import Media, ProductImage
    cat = Category(name="Tops", slug="tops")
    db.session.add(cat)

    def add_products(n):
        for i in range(n):
            prod = Product(name=f"Top {i}", price_minor=1000, category=cat)
            media = Media(content_type="image/webp", data=b"x", size=1)
            prod.images.append(ProductImage(media=media, position=0))
            db.session.add(prod)
        db.session.commit()

    def count():
        p = Product.query.first()
        statements = []
        listener = lambda *a: statements.append(a[2])  # noqa: E731
        event.listen(db.engine, "before_cursor_execute", listener)
        try:
            assert client.get(f"/p/{p.id}-{p.slug}").status_code == 200
            assert client.get("/").status_code == 200
        finally:
            event.remove(db.engine, "before_cursor_execute", listener)
        return len(statements)

    add_products(3)
    count()  # warm-up: first requests also load one-off data
    small = count()
    add_products(10)
    assert count() <= small  # fewer is fine: related products may need one query less
