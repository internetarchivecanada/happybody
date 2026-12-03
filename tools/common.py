"""Shared helpers: URL keys, link extraction."""
import os, re, sqlite3
from urllib.parse import urlsplit, urljoin, parse_qsl, urlencode, unquote

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("HB_DATA", os.path.join(HERE, "..", "data"))
DB = os.path.join(DATA, "hb.db")
OBJ = os.path.join(DATA, "obj")
DROP_PARAMS = {"cfid", "cftoken", "jsessionid", "phpsessid", "fbclid", "gclid", "_ga", "replytocom"}
SITE_HOSTS = {"thehappybody.com", "promo.thehappybody.com"}

# attributes that can carry an address
URL_ATTRS = ["href", "src", "srcset", "data-src", "data-srcset", "data-lazy-src", "data-lazy-srcset",
             "data-bg", "data-background", "data-href", "action", "background", "poster", "data"]
EMBED_TAGS = {"img", "script", "link", "iframe", "frame", "source", "video", "audio", "embed",
              "object", "input", "body", "table", "td"}


def host_of(url):
    h = (urlsplit(url).hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


def is_site(url):
    return host_of(url) in SITE_HOSTS


def key(url):
    """Scheme- and www-insensitive key, query params sorted, fragment dropped."""
    try:
        p = urlsplit(url.strip())
    except ValueError:
        return None
    if p.scheme not in ("http", "https", ""):
        return None
    h = (p.hostname or "").lower()
    if h.startswith("www."):
        h = h[4:]
    if not h:
        return None
    path = re.sub(r";(jsessionid|cfid|cftoken)=[^/;?]*", "", unquote(p.path or "/").lower())
    if len(path) > 1:
        path = path.rstrip("/") or "/"
    q = sorted((k.lower(), v.lower()) for k, v in parse_qsl(p.query, keep_blank_values=True)
               if k and k.lower() not in DROP_PARAMS and not k.lower().startswith("utm_"))
    return h + path + ("?" + urlencode(q) if q else "")


def abs_url(base, raw):
    raw = (raw or "").strip()
    if not raw or raw.startswith(("#", "javascript:", "mailto:", "tel:", "data:", "about:", "sms:")):
        return None
    # Wayback-rewritten addresses inside id_ copies are rare, but strip them
    m = re.match(r"^(?:https?://web\.archive\.org)?/web/\d+[a-z_]*/(.*)$", raw)
    if m:
        raw = m.group(1)
    try:
        u = urljoin(base, raw)
    except ValueError:
        return None
    if not u.startswith(("http://", "https://")):
        return None
    return u.split("#")[0]


def srcset_urls(v):
    return [part.strip().split()[0] for part in v.split(",") if part.strip()]


def db():
    return sqlite3.connect(DB, timeout=60)
