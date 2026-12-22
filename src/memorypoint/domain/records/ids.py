"""Record ids: `<kind>-<slug>-<4>`, or `<kind>-<6>` when the title has no latin."""

import hashlib
import re
import string
from base64 import urlsafe_b64encode

ALPHABET = string.digits + string.ascii_lowercase
SLUG_WORDS = 5
SLUG_LIMIT = 40


def id_parts(kind: str, title: str) -> tuple[str, int]:
    """Return the human-readable prefix and required suffix length."""
    words = " ".join(title.lower().split()[:SLUG_WORDS])
    slug = re.sub(r"[^a-z0-9]+", "-", words).strip("-")[:SLUG_LIMIT].rstrip("-")
    return (f"{kind}-{slug}", 4) if slug else (kind, 6)


def short_id(identity: str) -> str:
    """A stable store-qualified handle for one immutable version ID."""
    store = identity.partition("~")[0]
    digest = hashlib.sha256(identity.encode()).digest()[:9]
    return store + "~r-" + urlsafe_b64encode(digest).decode("ascii")
