import re
import unicodedata


def slugify(text: str) -> str:
    """URL-safe ASCII slug: 'Rosé Wrap' -> 'rose-wrap'. Never empty."""
    ascii_text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")[:60].strip("-")
    return slug or "item"
