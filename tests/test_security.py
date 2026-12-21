from datetime import timedelta

from flask import g

from storefront import create_app
from storefront.extensions import db
from storefront.models import AdminUser, AuditLog, utcnow

from .conftest import PASSWORD


def test_security_headers(client):
    resp = client.get("/")
    csp = resp.headers["Content-Security-Policy"]
    assert "default-src 'self'" in csp and "frame-ancestors 'none'" in csp and "unsafe-inline" not in csp
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert "Server" not in resp.headers


def test_admin_requires_login(client):
    for path in ["/admin/", "/admin/products", "/admin/settings/brand", "/admin/enquiries",
                 "/admin/activity", "/admin/account", "/admin/faq", "/admin/categories"]:
        resp = client.get(path)
        assert resp.status_code == 302 and "/admin/login" in resp.headers["Location"], path
    assert client.post("/admin/products/1/delete").status_code == 302


def test_admin_pages_not_cached(admin):
    assert admin.get("/admin/").headers["Cache-Control"] == "no-store"


def test_wrong_password_is_logged_and_generic(client):
    resp = client.post("/admin/login", data={"username": "owner", "password": "nope"})
    assert resp.status_code == 401
    assert "Wrong username or password" in resp.get_data(as_text=True)
    resp2 = client.post("/admin/login", data={"username": "ghost", "password": "nope"})
    assert resp2.get_data(as_text=True).count("Wrong username or password") == 1
    assert AuditLog.query.filter_by(action="login_failed").count() == 2


def test_account_lockout(client):
    for _ in range(5):
        client.post("/admin/login", data={"username": "owner", "password": "bad"})
    resp = client.post("/admin/login", data={"username": "owner", "password": PASSWORD})
    assert resp.status_code == 401  # locked even with the right password
    user = AdminUser.query.one()
    user.locked_until = utcnow() - timedelta(seconds=1)
    db.session.commit()
    assert client.post("/admin/login", data={"username": "owner", "password": PASSWORD}).status_code == 302


def test_open_redirect_blocked(client):
    resp = client.post("/admin/login?next=//evil.example", data={"username": "owner", "password": PASSWORD})
    assert resp.headers["Location"].endswith("/admin/")


def test_password_change_signs_out_other_sessions(app, admin):
    other = app.test_client()
    other.post("/admin/login", data={"username": "owner", "password": PASSWORD})
    assert other.get("/admin/").status_code == 200
    new = "a-brand-new-phrase"
    resp = admin.post("/admin/account", data={"current": PASSWORD, "new": new, "confirm": new})
    assert resp.status_code == 302
    assert admin.get("/admin/").status_code == 200
    g.pop("_login_user", None)  # the fixture shares one app context; real requests each get a fresh `g`
    assert other.get("/admin/").status_code == 302


def test_weak_password_rejected(admin):
    admin.post("/admin/account", data={"current": PASSWORD, "new": "password1", "confirm": "password1"})
    assert AdminUser.query.one().check_password(PASSWORD)


def test_csrf_enforced(tmp_path):
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'c.db'}"})
    with app.app_context():
        db.create_all()
        resp = app.test_client().post("/enquiry", data={"name": "a", "phone": "1", "items": "x"})
        assert resp.status_code == 400


def test_production_requires_secret(monkeypatch):
    from storefront.config import Config
    monkeypatch.setattr(Config, "SECRET_KEY", "")
    try:
        create_app()
    except RuntimeError as e:
        assert "SECRET_KEY" in str(e)
    else:
        raise AssertionError("expected RuntimeError")


def test_allowed_hosts(app, client):
    app.config["ALLOWED_HOSTS"] = ["myshop.com"]
    assert client.get("/", headers={"Host": "evil.com"}).status_code == 400


def test_production_requires_allowed_hosts(monkeypatch):
    from storefront.config import Config
    monkeypatch.setattr(Config, "SECRET_KEY", "x" * 32)
    monkeypatch.setattr(Config, "PRODUCTION", True)
    monkeypatch.setattr(Config, "ALLOWED_HOSTS", [])
    try:
        create_app()
    except RuntimeError as e:
        assert "ALLOWED_HOSTS" in str(e)
    else:
        raise AssertionError("expected RuntimeError")


def test_vercel_deploys_are_production(monkeypatch):
    from storefront.config import _is_production
    monkeypatch.delenv("STOREFRONT_ENV", raising=False)
    for env, expected in (("production", True), ("preview", True), ("development", False), ("", False)):
        monkeypatch.setenv("VERCEL_ENV", env)
        assert _is_production() is expected, env


def test_allowed_hosts_include_vercel_production_domain(monkeypatch):
    from storefront.config import _allowed_hosts
    monkeypatch.setenv("ALLOWED_HOSTS", "MyShop.com, www.myshop.com")
    monkeypatch.setenv("VERCEL_PROJECT_PRODUCTION_URL", "myshop-store.vercel.app")
    assert _allowed_hosts() == ["myshop.com", "www.myshop.com", "myshop-store.vercel.app"]
    monkeypatch.delenv("ALLOWED_HOSTS")
    assert _allowed_hosts() == ["myshop-store.vercel.app"]
    monkeypatch.delenv("VERCEL_PROJECT_PRODUCTION_URL")
    assert _allowed_hosts() == []


def test_upload_limit_fits_vercel(monkeypatch):
    from storefront.config import _upload_limit_bytes
    monkeypatch.delenv("MAX_UPLOAD_MB", raising=False)
    monkeypatch.delenv("VERCEL", raising=False)
    assert _upload_limit_bytes() == 16 * 1024 * 1024
    monkeypatch.setenv("VERCEL", "1")
    assert _upload_limit_bytes() == 4 * 1024 * 1024  # Vercel rejects request bodies over 4.5 MB
    monkeypatch.setenv("MAX_UPLOAD_MB", "8")
    assert _upload_limit_bytes() == 8 * 1024 * 1024


def test_admin_pages_expose_upload_limit(app, admin):
    html = admin.get("/admin/").get_data(as_text=True)
    assert f'data-upload-limit="{app.config["MAX_CONTENT_LENGTH"]}"' in html


def test_no_folder_named_public():
    """Vercel leaves folders named `public` out of the Python bundle, so the app must not have one."""
    from pathlib import Path

    import storefront
    root = Path(storefront.__file__).parent
    assert not [p for p in root.rglob("public") if p.is_dir()]


def test_neon_pooler_settings(monkeypatch):
    from storefront.config import _database_url, _engine_options
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@ep-x-pooler.example.neon.tech/neondb?sslmode=require")
    url = _database_url()
    assert url.startswith("postgresql+psycopg://")
    # PgBouncer in transaction mode can't keep server-side prepared statements between transactions.
    assert _engine_options(url)["connect_args"] == {"prepare_threshold": None}
    assert "connect_args" not in _engine_options("sqlite:///x.db")


def test_engine_options_follow_final_uri(app):
    # The test app runs on SQLite even when .env names a Neon database.
    assert "connect_args" not in app.config["SQLALCHEMY_ENGINE_OPTIONS"]
    assert app.config["SQLALCHEMY_ENGINE_OPTIONS"]["pool_pre_ping"] is True


def test_app_on_postgres_disables_prepared_statements(monkeypatch):
    import psycopg
    import pytest

    from storefront import create_app
    from storefront.extensions import db

    seen = {}

    def fake_connect(*args, **kwargs):
        seen.update(kwargs)
        raise RuntimeError("stop before the network")

    monkeypatch.setattr(psycopg, "connect", fake_connect)
    pg = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "postgresql+psycopg://u:p@ep-x-pooler.example/neondb"})
    with pg.app_context(), pytest.raises(RuntimeError):
        db.engine.connect()
    # What the app's engine hands psycopg, not only what the config says.
    assert "prepare_threshold" in seen and seen["prepare_threshold"] is None
