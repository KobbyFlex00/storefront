import os


def _database_url(name: str = "DATABASE_URL") -> str:
    url = os.environ.get(name, "").strip()
    if not url:
        os.makedirs("instance", exist_ok=True)
        return "sqlite:///" + os.path.abspath(os.path.join("instance", "storefront.db"))
    # Hosts hand out "postgres://" or driver-less "postgresql://" URLs; pin the psycopg 3 driver.
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def _engine_options(url: str) -> dict:
    # Free Postgres tiers (Neon) suspend idle connections, so check them before use.
    options: dict = {"pool_pre_ping": True, "pool_recycle": 280}
    if url.startswith("postgresql+psycopg://"):
        # Neon's pooled URL goes through PgBouncer in transaction mode, where a server-side prepared
        # statement can land on another backend. psycopg 3 prepares repeated queries by default; turn it off.
        options["connect_args"] = {"prepare_threshold": None}
    return options


def _is_production() -> bool:
    # A deployed Vercel site (production or preview) always runs with production settings.
    return os.environ.get("STOREFRONT_ENV", "development") == "production" or os.environ.get("VERCEL_ENV") in (
        "production",
        "preview",
    )


def _allowed_hosts() -> list[str]:
    hosts = [h.strip().lower() for h in os.environ.get("ALLOWED_HOSTS", "").split(",") if h.strip()]
    # Vercel sets this to the project's production domain; it comes from Vercel, not from the request.
    vercel_domain = os.environ.get("VERCEL_PROJECT_PRODUCTION_URL", "").strip().lower()
    if vercel_domain and vercel_domain not in hosts:
        hosts.append(vercel_domain)
    return hosts


def _upload_limit_bytes() -> int:
    # Vercel refuses request bodies over 4.5 MB, so stay under that there unless told otherwise.
    default = "4" if os.environ.get("VERCEL") else "16"
    return int(os.environ.get("MAX_UPLOAD_MB", default)) * 1024 * 1024


def _flag(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).lower() in ("1", "true", "yes", "on")


class Config:
    PRODUCTION = _is_production()
    SECRET_KEY = os.environ.get("SECRET_KEY") or ("" if PRODUCTION else "dev-only-insecure-key")
    SQLALCHEMY_DATABASE_URI = _database_url()
    # Neon's pooled URL (PgBouncer) serves the app; Alembic migrations use the direct URL when set.
    MIGRATIONS_DATABASE_URI = (
        _database_url("DATABASE_URL_UNPOOLED") if os.environ.get("DATABASE_URL_UNPOOLED") else None
    )
    # SQLALCHEMY_ENGINE_OPTIONS is set in create_app from the final URI (see _engine_options).

    # Session / cookie hardening (OWASP A02, A07).
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _flag("SESSION_COOKIE_SECURE", PRODUCTION)
    REMEMBER_COOKIE_SECURE = SESSION_COOKIE_SECURE
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = 60 * 60 * 8  # admin sessions expire after 8 hours
    WTF_CSRF_TIME_LIMIT = 60 * 60 * 8

    # Upload limits (OWASP A04): images are re-encoded, videos capped.
    MAX_CONTENT_LENGTH = _upload_limit_bytes()
    MAX_VIDEO_BYTES = min(15 * 1024 * 1024, MAX_CONTENT_LENGTH)

    # Optional SMTP for emailing enquiries to the store owner.
    SMTP_HOST = os.environ.get("SMTP_HOST", "").strip()
    SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
    SMTP_USER = os.environ.get("SMTP_USER", "").strip()
    SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
    SMTP_FROM = os.environ.get("SMTP_FROM", "").strip()

    # Superadmin ("support") login: the same three values go into every client store, so one login
    # (protected by an authenticator app) works everywhere. Generate them with `flask superadmin-setup`.
    SUPERADMIN_USERNAME = os.environ.get("SUPERADMIN_USERNAME", "").strip()
    SUPERADMIN_PASSWORD_HASH = os.environ.get("SUPERADMIN_PASSWORD_HASH", "").strip()
    SUPERADMIN_TOTP_SECRET = os.environ.get("SUPERADMIN_TOTP_SECRET", "").strip()

    # Paystack (card + Mobile Money). The secret key never leaves the server.
    PAYSTACK_SECRET_KEY = os.environ.get("PAYSTACK_SECRET_KEY", "").strip()
    PAYSTACK_API = "https://api.paystack.co"

    # Comma-separated list of hostnames the site answers on (blocks Host-header attacks). Empty = any,
    # which production refuses. On Vercel the project's production domain is added automatically.
    ALLOWED_HOSTS = _allowed_hosts()
