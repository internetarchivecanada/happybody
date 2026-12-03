"""Build the static rebuild of thehappybody.com from the saved Wayback copies.

  python tools/build.py            # writes public/

public/site/<slug>/<ts>.html     one file per distinct version of each page
public/site/<slug>/index.html    the newest version
public/site/<slug>/history.html  every version, with what changed in the words
public/site/<slug>/compare.html  any two versions side by side or as a swipe
public/a/<digest>.<ext>          the site's own images, stylesheets, scripts, documents
public/x/<name>                  other sites' stylesheets and fonts, copied from the Wayback Machine
public/versions.json             every page's versions (used by the bar to keep you in one period)
public/index.html, years.html, changes.html, pages.html, sitemap.html, moved.html, missing.html,
       search.html, about.html
"""
import bisect, csv, difflib, hashlib, html, json, os, re, shutil, sys
from collections import defaultdict, Counter
from datetime import datetime, date
import warnings
import requests
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning, Comment
warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)
from common import DATA, OBJ, URL_ATTRS, db, key, abs_url, is_site, host_of

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PUB = os.environ.get("HB_PUBLIC", os.path.join(ROOT, "public"))
TPL = os.path.join(ROOT, "templates")
EXT_DIR = os.path.join(DATA, "ext")
THUMBS = os.path.join(DATA, "thumbs")
SITE = "thehappybody.com"
TITLE = "The Happy Body, Rebuilt"
DESCRIPTION = ("See thehappybody.com as it was from 2004 to today, rebuilt from web pages the Wayback Machine saved, "
               "with every saved version of every page.")
WB = "https://web.archive.org/web/"
STYLE_V = "5"
CSS_URL = re.compile(r"""url\(\s*(['"]?)([^'")]+)\1\s*\)""", re.I)
CSS_IMPORT = re.compile(r"""@import\s+(['"])([^'"]+)\1""", re.I)
FONT_EXT = re.compile(r"\.(woff2?|ttf|otf|eot)(\?|#|$)", re.I)
TRACKERS = re.compile(r"google-analytics|googletagmanager|gtag\(|_gaq|fbevents|connect\.facebook\.net|"
                      r"hotjar|statcounter|quantserve|doubleclick|clarity\.ms|hs-scripts|"
                      r"stats\.wp\.com|pixel|matomo|piwik|trackcmp", re.I)
# Archived copies may load only from the rebuild itself and the Wayback Machine (and the studio's own
# visitor counter), so no copy makes a reader's browser contact the live site or a tracker.
CSP = ("default-src 'self' https://web.archive.org https://web-static.archive.org; "
       "script-src 'self' 'unsafe-inline' 'unsafe-eval' https://web.archive.org https://web-static.archive.org https://apollo.archive.org; "
       "style-src 'self' 'unsafe-inline' https://web.archive.org https://web-static.archive.org; "
       "img-src 'self' data: https://web.archive.org https://web-static.archive.org https://apollo.archive.org; "
       "font-src 'self' data: https://web.archive.org; media-src 'self' https://web.archive.org; "
       "frame-src 'self' https://web.archive.org; connect-src 'self' https://web.archive.org https://apollo.archive.org; "
       "object-src 'none'; base-uri 'self'; form-action 'self'")
VIDEO_HOST = re.compile(r"(^|\.)(youtube\.com|youtube-nocookie\.com|youtu\.be|vimeo\.com|sproutvideo\.com|wistia\.(com|net))$", re.I)
EXT = {"image/jpeg": ".jpg", "image/png": ".png", "image/gif": ".gif", "image/webp": ".webp",
       "image/svg+xml": ".svg", "image/x-icon": ".ico", "image/vnd.microsoft.icon": ".ico",
       "text/css": ".css", "application/javascript": ".js", "application/x-javascript": ".js",
       "text/javascript": ".js", "application/pdf": ".pdf", "application/json": ".json",
       "text/plain": ".txt", "text/xml": ".xml", "application/rss+xml": ".xml",
       "font/woff": ".woff", "font/woff2": ".woff2", "application/font-woff": ".woff",
       "application/font-woff2": ".woff2", "application/vnd.ms-fontobject": ".eot",
       "font/ttf": ".ttf", "application/x-font-ttf": ".ttf", "audio/mpeg": ".mp3",
       "video/mp4": ".mp4", "video/x-ms-wmv": ".wmv", "application/x-shockwave-flash": ".swf"}
PERIODS = {"hand": "Hand-built pages", "cfm": "index.cfm pages", "wp": "WordPress"}


def fmt_date(ts):
    return datetime.strptime(ts[:8], "%Y%m%d").strftime("%B %-d, %Y")


def short_date(ts):
    return datetime.strptime(ts[:8], "%Y%m%d").strftime("%b %-d, %Y")


def day(ts):
    return date(int(ts[:4]), int(ts[4:6]), int(ts[6:8])).toordinal()


def esc(s):
    return html.escape(s or "", quote=True)


def plural(n, word):
    return f"{n:,} {word}{'' if n == 1 else 's'}"


def slugify(k):
    path = k[len(SITE):] if k.startswith(SITE) else k
    if k.startswith("promo." + SITE):
        path = "promo" + k[len("promo." + SITE):]
    s = re.sub(r"[^a-z0-9]+", "-", path.lower()).strip("-")
    return s[:90] or "home"


def html_ok(body):
    """Reject tiny Wayback redirect stubs that sometimes stand in for a page."""
    if len(body) < 1500 and (b"Got an HTTP 30" in body or b"Redirecting to" in body):
        return False
    return len(body) > 200


def norm_hash(body):
    """Hash of a page with per-visit noise taken out (session ids, nonces, cache-busters),
    so two copies that differ only in that noise count as one version."""
    t = body.decode("utf-8", "replace")
    t = re.sub(r"(?i)(cfid|cftoken|jsessionid)=[\w.-]+", "", t)
    t = re.sub(r"(?i)(nonce\w*|security)(['\"]?\s*[:=]\s*['\"]?)[0-9a-f]{6,}", r"\1\2", t)
    t = re.sub(r"\?ver=[\w.-]+", "", t)
    t = re.sub(r'":"[0-9a-f]{10}"', '":""', t)  # WordPress nonces in script settings
    t = re.sub(r"<!--.*?-->", "", t, flags=re.S)
    # inline script settings change on every visit (nonces, tokens); they are not what a reader sees
    t = re.sub(r"(?is)(<script\b[^>]*>).*?</script>", r"\1</script>", t)
    t = re.sub(r"\s+", " ", t)
    return hashlib.sha1(t.encode(), usedforsecurity=False).hexdigest()


def address_period(k):
    """Which kind of address this is: observable from the address itself."""
    path = k.split("/", 1)[1] if "/" in k else ""
    if ".cfm" in path:
        return "cfm"
    if re.search(r"\.html?$", path.split("?")[0]) or " " in path:
        return "hand"
    return "wp"


def body_period(body):
    """What the home page's own code shows: WordPress files, index.cfm links, or neither."""
    if b"wp-content" in body:
        return "wp"
    if b"index.cfm" in body.lower():
        return "cfm"
    return "hand"


# ----------------------------------------------------------------------------- other sites' stylesheets and fonts

class ExtCache:
    """Copies of other sites' stylesheets and fonts, taken from the Wayback Machine, so pages
    can use them from this site (fonts served from web.archive.org are blocked by browsers'
    cross-site rules)."""

    def __init__(self):
        os.makedirs(EXT_DIR, exist_ok=True)
        self.idx_path = os.path.join(EXT_DIR, "index.json")
        self.idx = json.load(open(self.idx_path)) if os.path.exists(self.idx_path) else {}
        self.s = requests.Session()
        self.s.headers["User-Agent"] = "WaybackMachineLabs-rebuild/1.0 (Internet Archive)"
        self.written = set()

    def save(self):
        json.dump(self.idx, open(self.idx_path, "w"), indent=0)

    def prefetch(self, urls, ts, kind):
        """Fetch many at once (a Google Fonts stylesheet lists hundreds of font files)."""
        from concurrent.futures import ThreadPoolExecutor
        todo = [u for u in dict.fromkeys(urls) if u not in self.idx]
        if todo:
            with ThreadPoolExecutor(8) as ex:
                list(ex.map(lambda u: self.get(u, ts, kind), todo))
            self.save()

    def get(self, url, ts, kind):
        """-> file name under public/x/, or None"""
        if url in self.idx:
            name = self.idx[url]
        else:
            name = ""
            try:
                r = self.s.get(f"{WB}{ts}id_/{url}", timeout=30)
                if r.status_code == 200 and r.content:
                    ext = ".css" if kind == "css" else (FONT_EXT.search(url).group(0).rstrip("?#").lower()
                                                        if FONT_EXT.search(url) else ".font")
                    name = hashlib.sha1(url.encode(), usedforsecurity=False).hexdigest()[:20] + ext
                    with open(os.path.join(EXT_DIR, name), "wb") as f:
                        f.write(r.content)
            except requests.RequestException:
                pass
            self.idx[url] = name
        return name or None


# ----------------------------------------------------------------------------- load

class Site:
    def __init__(self):
        c = db()
        self.objs = {d: (mime, state, orig) for d, mime, state, orig in
                     c.execute("select digest,mime,state,original from obj")}
        caps = c.execute("select urlkey,ts,original,mime,status,digest from cap order by ts").fetchall()
        self.pages = defaultdict(list)
        self.assets = defaultdict(list)
        self.captures = Counter()
        self.cap_ts = [r[1] for r in caps]
        html_digests = {d for d, (mime, state, orig) in self.objs.items()
                        if state == "ok" and mime and mime.startswith("text/html")}
        self.asset_ts = defaultdict(list)
        for uk, ts, orig, mime, st, d in caps:
            k = key(orig)
            if not k:
                continue
            self.captures[k] += 1
            if st in ("301", "302", "303", "307", "308"):
                continue
            o = self.objs.get(d)
            if not o or o[1] != "ok":
                continue
            if d in html_digests:
                if html_ok(self.body(d)):
                    self.pages[k].append((ts, d, orig))
            elif st in ("200", "-"):
                self.assets[k].append((ts, d))
                self.asset_ts[d].append(ts)
        # redirects: where each saved redirect pointed
        self.redir = defaultdict(list)   # key -> [(ts, target url)]
        try:
            for orig, ts, target in c.execute("select original, ts, target from redir where target like 'http%' order by ts"):
                k, tk = key(orig), key(target)
                if k and tk and k != tk:
                    self.redir[k].append((ts, target))
        except Exception:  # noqa: BLE001 - table appears after `fetch.py redirects`
            pass
        # versions: runs of the same content
        self.versions = {}
        nh = {}
        for k, caps_ in self.pages.items():
            runs = []
            for ts, d, orig in caps_:
                if d not in nh:
                    nh[d] = norm_hash(self.body(d))
                if runs and runs[-1]["nh"] == nh[d]:
                    runs[-1]["last"] = ts
                    runs[-1]["n"] += 1
                else:
                    runs.append({"ts": ts, "last": ts, "digest": d, "nh": nh[d], "orig": orig, "n": 1})
            self.versions[k] = runs
        self.slugs = {}
        used = set()
        for k in sorted(self.versions, key=lambda k: (len(k), k)):
            s = "home" if k == SITE else slugify(k)
            base, i = s, 2
            while s in used:
                s, i = f"{base}-{i}", i + 1
            used.add(s)
            self.slugs[k] = s
        self.vts = {k: [r["ts"] for r in v] for k, v in self.versions.items()}
        self.ats = {k: [t for t, _ in v] for k, v in self.assets.items()}
        self.asset_files = {}
        self.ext = ExtCache()
        self.t0, self.t1 = min(self.cap_ts), max(self.cap_ts)

    def body(self, d):
        with open(os.path.join(OBJ, d), "rb") as f:
            return f.read()

    def nearest(self, tss, ts):
        i = bisect.bisect_right(tss, ts)
        cands = [j for j in (i - 1, i) if 0 <= j < len(tss)]
        return min(cands, key=lambda j: abs(day(tss[j]) - day(ts)))

    def page_key(self, k):
        if k in self.versions:
            return k
        for cand in (k + "/", k.rstrip("/"), k.replace("/index.html", ""), k.split("?")[0] if "?ver=" in k else None):
            if cand and cand in self.versions:
                return cand
        return None

    def page_version(self, k, ts, hops=0):
        pk = self.page_key(k)
        if pk:
            return pk, self.versions[pk][self.nearest(self.vts[pk], ts)]["ts"]
        # an address saved only as a redirect: follow it to where it pointed at the time
        if k in self.redir and hops < 3:
            lst = self.redir[k]
            t = lst[self.nearest([x[0] for x in lst], ts)][1]
            tk = key(t)
            if tk and is_site(t):
                return self.page_version(tk, ts, hops + 1)
        return None

    def asset(self, k, ts):
        if k not in self.assets:
            if "?" in k and k.split("?")[0] in self.assets:
                k = k.split("?")[0]
            else:
                return None
        d = self.assets[k][self.nearest(self.ats[k], ts)][1]
        return self.write_asset(d)

    def write_asset(self, d):
        if d in self.asset_files:
            return self.asset_files[d]
        mime, state, orig = self.objs[d]
        ext = EXT.get(mime) or os.path.splitext(orig.split("?")[0])[1][:6].lower() or ".bin"
        if not re.fullmatch(r"\.[a-z0-9]{1,5}", ext):
            ext = ".bin"
        name = d.lower() + ext
        self.asset_files[d] = name
        dst = os.path.join(PUB, "a", name)
        if ext == ".css":
            text = self.body(d).decode("utf-8", "replace")
            text = self.rewrite_css(text, orig, min(self.asset_ts[d]), prefix="", ext_prefix="../x/")
            with open(dst, "w") as f:
                f.write(text)
        elif not os.path.exists(dst):
            shutil.copyfile(os.path.join(OBJ, d), dst)
        return name

    def ext_file(self, url, ts, kind, ext_prefix):
        name = self.ext.get(url, ts, kind)
        if not name:
            return None
        dst = os.path.join(PUB, "x", name)
        if name not in self.ext.written:
            self.ext.written.add(name)
            src = os.path.join(EXT_DIR, name)
            if kind == "css":
                text = open(src, "rb").read().decode("utf-8", "replace")
                fonts = [u for u in (abs_url(url, m[1]) for m in CSS_URL.findall(text)) if u and not is_site(u)
                         and (FONT_EXT.search(u) or "fonts.gstatic.com" in u)]
                self.ext.prefetch(fonts, ts, "font")
                with open(dst, "w") as f:
                    f.write(self.rewrite_css(text, url, ts, prefix="../a/", ext_prefix=""))
            else:
                shutil.copyfile(src, dst)
        return ext_prefix + name

    def rewrite_css(self, text, base, ts, prefix, ext_prefix):
        def sub(m):
            raw = m.group(2)
            is_imp = m.re is CSS_IMPORT
            new = self.embed_url(base, raw, ts, prefix, "cs_" if is_imp or raw.split("?")[0].endswith(".css") else "im_",
                                 ext_prefix, "css" if is_imp else None)
            if new is None:
                return m.group(0)
            return f'@import "{new}"' if is_imp else f'url("{new}")'
        text = CSS_URL.sub(sub, text)
        return CSS_IMPORT.sub(sub, text)

    def embed_url(self, base, raw, ts, prefix, flag="im_", ext_prefix="../../x/", kind=None):
        u = abs_url(base, raw)
        if not u:
            return None
        k = key(u)
        if is_site(u) and k:
            name = self.asset(k, ts)
            if name:
                return prefix + name
            return None if kind == "img" else f"{WB}{ts}{flag}/{u}"
        if kind == "css" or flag == "cs_":
            local = self.ext_file(u, ts, "css", ext_prefix)
            if local:
                return local
        elif FONT_EXT.search(u) or "fonts.gstatic.com" in u:
            local = self.ext_file(u, ts, "font", ext_prefix)
            if local:
                return local
        return f"{WB}{ts}{flag}/{u}"


# ----------------------------------------------------------------------------- text and diffs

def visible_text(body):
    soup = BeautifulSoup(body, "lxml")
    for t in soup(["script", "style", "noscript", "template"]):
        t.decompose()
    root = soup.body or soup
    lines = []
    for line in root.get_text("\n").split("\n"):
        line = re.sub(r"\s+", " ", line).strip()
        if line:
            lines.append(line)
    return lines


def page_title(soup, k):
    t = soup.title.get_text(" ", strip=True) if soup.title else ""
    return re.sub(r"\s+", " ", t)[:150] or k


def word_diff(a, b):
    wa, wb = a.split(" "), b.split(" ")
    sm = difflib.SequenceMatcher(None, wa, wb, autojunk=False)
    if sm.ratio() < 0.4:
        return None
    out = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            out.append(esc(" ".join(wa[i1:i2])))
            continue
        if i2 > i1:
            out.append(f'<del><span class="sr">removed: </span>{esc(" ".join(wa[i1:i2]))}</del>')
        if j2 > j1:
            out.append(f'<ins><span class="sr">added: </span>{esc(" ".join(wb[j1:j2]))}</ins>')
    return " ".join(out)


def diff_html(a, b, limit=80):
    """Lines removed, added, and lines edited (shown word by word)."""
    out, added, removed = [], 0, 0
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        removed += i2 - i1
        added += j2 - j1
        olds, news = a[i1:i2], b[j1:j2]
        if tag == "replace":
            for x in range(min(len(olds), len(news))):
                wd = word_diff(olds[x], news[x])
                if wd:
                    out.append(f'<li class="chg"><span class="sr">edited: </span>{wd}</li>')
                else:
                    out.append(f'<li class="del"><span class="sr">removed: </span>{esc(olds[x])}</li>')
                    out.append(f'<li class="add"><span class="sr">added: </span>{esc(news[x])}</li>')
            olds, news = olds[len(news):], news[len(olds):]
        out += [f'<li class="del"><span class="sr">removed: </span>{esc(t)}</li>' for t in olds]
        out += [f'<li class="add"><span class="sr">added: </span>{esc(t)}</li>' for t in news]
    more = len(out) - limit
    out = out[:limit]
    if more > 0:
        out.append(f'<li class="more">…and {more} more changed lines</li>')
    return out, added, removed


# ----------------------------------------------------------------------------- the bar on every copy

def timeline(site, v, i, slug):
    span = max(day(site.t1) - day(site.t0), 1)
    pos = lambda ts: 100 * (day(ts) - day(site.t0)) / span
    ticks = "".join(f'<span class="hbx-tick" style="left:{pos(f"{y}0101"):.2f}%">{y}</span>'
                    for y in range(int(site.t0[:4]) + 1, int(site.t1[:4]) + 1) if y % 2 == 0)
    dots = "".join(
        f'<a class="hbx-dot{" hbx-w" if r["wc"] else ""}{" hbx-cur" if j == i else ""}" tabindex="-1" '
        f'style="left:{pos(r["ts"]):.2f}%" href="{r["ts"]}.html" title="{short_date(r["ts"])}'
        f'{" · words changed" if r["wc"] else " · code or layout only"}"></a>' for j, r in enumerate(v))
    return f'<div class="hbx-tl" aria-hidden="true"><div class="hbx-track">{ticks}{dots}</div></div>'


def bar_html(site, k, i, years):
    v = site.versions[k]
    r = v[i]
    slug = site.slugs[k]
    prev_ = (f'<a href="{v[i-1]["ts"]}.html" rel="prev" title="Previous version">&larr; {short_date(v[i-1]["ts"])}</a>'
             if i > 0 else '<span class="hbx-off">&larr; first copy</span>')
    next_ = (f'<a href="{v[i+1]["ts"]}.html" rel="next" title="Next version">{short_date(v[i+1]["ts"])} &rarr;</a>'
             if i < len(v) - 1 else '<span class="hbx-off">newest &rarr;</span>')
    seen = short_date(r["ts"]) if r["ts"][:8] == r["last"][:8] else f'{short_date(r["ts"])} – {short_date(r["last"])}'
    opts = "".join(f'<option value="{y}"{" selected" if y == r["ts"][:4] else ""}>{y}</option>' for y in years)
    cmp = f'<a href="compare.html?a={v[i-1]["ts"]}&amp;b={r["ts"]}">compare with the one before</a>' if i > 0 else ""
    return f"""<div id="hbx-bar" data-pagefind-ignore="all" data-ts="{r['ts']}" data-slug="{slug}" role="region" aria-label="About this archived copy">
<link rel="stylesheet" href="../../bar.css?v={STYLE_V}">
<div class="hbx-in"><a class="hbx-home" href="../../index.html">{esc(TITLE)}</a>
<span class="hbx-when"><b>{esc(seen)}</b> <span class="hbx-n">· version {i+1} of {len(v)}</span></span>
<nav class="hbx-nav" aria-label="Versions of this page">{prev_}{next_}</nav>
<button type="button" class="hbx-more" aria-expanded="false" aria-controls="hbx-x" hidden>More</button>
<div class="hbx-x" id="hbx-x"><a href="history.html">all versions &amp; changes</a>{cmp}
<span class="hbx-year" hidden><label>this page in <select aria-label="Year">{opts}</select></label><button type="button" class="hbx-go">Go</button></span>
<a href="../../search.html">search</a>
<a class="hbx-wb" href="{WB}{r['ts']}/{esc(r['orig'])}">in the Wayback Machine</a></div></div>
{timeline(site, v, i, slug)}<p class="hbx-at" hidden></p>
<script src="../../bar.js?v={STYLE_V}" defer></script></div>"""


def rewrite_page(site, k, i, years, title_hint):
    r = site.versions[k][i]
    ts, base = r["ts"], r["orig"]
    soup = BeautifulSoup(site.body(r["digest"]), "lxml")
    title = page_title(soup, k)
    b = soup.find("base", href=True)
    if b:
        base = abs_url(base, b["href"]) or base
        b.decompose()
    for t in soup.find_all("script"):
        src = t.get("src") or ""
        if TRACKERS.search(src) or (not src and TRACKERS.search(t.string or "")):
            t.decompose()
    for c in soup.find_all(string=lambda s: isinstance(s, Comment)):
        if "google" in c.lower() and "analytic" in c.lower():
            c.extract()
    missing_img = "../../missing.svg"
    # embedded video players load the video site's scripts and trackers: show a plain link instead
    for t in soup.find_all(["iframe", "embed"]):
        u = abs_url(base, t.get("src") or t.get("data-src") or "")
        if u and VIDEO_HOST.search(host_of(u)):
            t.replace_with(video_link(soup, u))
    for t in soup.find_all(attrs={"data-settings": True}):
        m = re.search(r'"(?:youtube|vimeo)_url":"([^"]+)"', t["data-settings"])
        if m and t.parent is not None:
            u = m.group(1).replace("\\/", "/")
            if u.startswith(("https://", "http://")):
                t.insert_after(video_link(soup, u))
                t.decompose()
    for t in soup.find_all(attrs={"data-column-clickable": True}):
        u = abs_url(base, t["data-column-clickable"])
        t["data-column-clickable"] = link_target(site, u, ts) if u else ""
    for t in soup.find_all(True):
        if t.parent is None:
            continue
        for a in URL_ATTRS:
            v = t.get(a)
            if not v or not isinstance(v, str):
                continue
            is_img = t.name in ("img", "source") and a in ("src", "srcset", "data-src", "data-srcset", "data-lazy-src", "data-lazy-srcset")
            if "srcset" in a:
                parts = []
                for part in v.split(","):
                    bits = part.strip().split()
                    if not bits:
                        continue
                    new = site.embed_url(base, bits[0], ts, "../../a/", kind="img" if is_img else None)
                    parts.append(" ".join([new or missing_img] + bits[1:]))
                t[a] = ", ".join(parts)
                continue
            is_link = t.name in ("a", "area", "form", "iframe", "frame") or (
                t.name == "link" and not set(map(str.lower, t.get("rel") or [])) & {"stylesheet", "icon", "shortcut", "apple-touch-icon", "preload"})
            u = abs_url(base, v)
            if not u:
                continue
            if t.name == "form" and a == "action":
                t[a] = "#"
                t["onsubmit"] = "alert('This is an archived copy. Forms do not work here.');return false;"
                continue
            if is_link:
                new = link_target(site, u, ts)
                if t.name == "link" and new.startswith("http"):
                    t.decompose()
                    break
                t[a] = new
                if new.startswith(WB):
                    t["data-hbx"] = "wayback"
            else:
                flag = "js_" if t.name == "script" else "cs_" if t.name == "link" else "im_"
                kind = "css" if t.name == "link" else ("img" if is_img else None)
                new = site.embed_url(base, v, ts, "../../a/", flag, kind=kind)
                if new:
                    t[a] = new
                elif is_img:
                    t[a] = missing_img
                    t["data-hbx-missing"] = u
                    t["title"] = "This image was not saved by the Wayback Machine"
        if t.attrs:
            st = t.get("style")
            if st and "url(" in st:
                t["style"] = site.rewrite_css(st, base, ts, "../../a/", "../../x/")
    for st in soup.find_all("style"):
        if st.string:
            st.string = site.rewrite_css(st.string, base, ts, "../../a/", "../../x/")
    # inline script settings name the live site (e.g. where to load more script pieces from):
    # send those requests to the Wayback Machine instead, so the rebuild never calls the live site
    for sc in soup.find_all("script"):
        if not sc.get("src") and sc.string and "thehappybody.com" in sc.string:
            t_ = re.sub(r"https?:\\/\\/(www\.)?thehappybody\.com\\/",
                        lambda m: f"https:\\/\\/web.archive.org\\/web\\/{ts}js_\\/{m.group(0)}", sc.string)
            t_ = re.sub(r"(?<![/\w.])https?://(www\.)?thehappybody\.com/", lambda m: f"{WB}{ts}js_/{m.group(0)}", t_)
            sc.string = t_
    head = soup.head
    if not head:
        head = soup.new_tag("head")
        (soup.html or soup).insert(0, head)
    for m_ in soup.find_all("meta"):
        if m_.get("charset") or (m_.get("http-equiv") or "").lower() == "content-type":
            m_.decompose()
    head.insert(0, soup.new_tag("meta", attrs={"charset": "utf-8"}))
    head.insert(1, soup.new_tag("meta", attrs={"http-equiv": "Content-Security-Policy", "content": CSP}))
    if i < len(site.versions[k]) - 1:
        head.append(soup.new_tag("meta", attrs={"name": "robots", "content": "noindex"}))
    bar = BeautifulSoup(bar_html(site, k, i, years), "html.parser")
    body = soup.body
    if body:
        # search index: every version, with its date and year
        body["data-pagefind-body"] = ""
        meta = soup.new_tag("span", attrs={"hidden": "", "data-pagefind-meta": f"title:{title or k} ({short_date(ts)})",
                                           "data-pagefind-filter": f"year:{ts[:4]}",
                                           "data-pagefind-sort": f"date:{ts[:8]}"})
        body.append(meta)
        body.insert(0, bar)
    elif soup.find("frameset"):
        soup.find("frameset").insert_before(bar)
    else:
        soup.append(bar)
    return str(soup), title


def video_link(soup, u):
    p = soup.new_tag("p", attrs={"class": "hbx-video",
                                 "style": "padding:14px 16px;margin:8px 0;border:2px dashed #9aa39c;background:#f4f2ea;"
                                          "color:#1c211e;font:15px/1.4 system-ui,sans-serif;text-align:left"})
    p.append("A video was embedded here. ")
    a = soup.new_tag("a", attrs={"href": u, "rel": "noopener", "style": "color:#1d5c3a"})
    a.string = "Watch it on " + (host_of(u) or "the video site")
    p.append(a)
    p.append(" (leaves this archive; the video may no longer be there).")
    return p


def link_target(site, u, ts):
    k = key(u)
    if is_site(u) and k:
        pv = site.page_version(k, ts)
        if pv:
            return f"../{site.slugs[pv[0]]}/{pv[1]}.html"
        name = site.asset(k, ts)
        if name:
            return f"../../a/{name}"
    return f"{WB}{ts}/{u}"


# ----------------------------------------------------------------------------- explorer pages

NAV = [("search.html", "Search"), ("years.html", "By year"), ("changes.html", "Changes"), ("sitemap.html", "Site map"),
       ("pages.html", "All pages"), ("moved.html", "Moved"), ("missing.html", "Not archived"), ("about.html", "About")]


DIRECTOR = "Mark Graham"
CLAUDE_NOTICE = (f"This site was made by Claude, an AI model made by Anthropic, working in Claude Code at the direction of "
                 f"{DIRECTOR} (Internet Archive). {DIRECTOR} decided what it should be and what it should cover; "
                 f"Claude did the research and wrote the code.")
# The accessibility statement: only after the explorer checks pass (see security-accessibility-checks.md).
A11Y_CHECKED = "December 2, 2026"
A11Y_STATEMENT = (f"Meets WCAG 2.2 Level AA accessibility (and WCAG 2.1 AA and 2.0 AA), checked {A11Y_CHECKED} "
                  f"by automated tests and manual review.")


def last_updated():
    from zoneinfo import ZoneInfo
    now = datetime.now(ZoneInfo("America/Los_Angeles")).replace(second=0, microsecond=0)
    return (f'Last updated <time datetime="{now.isoformat()}">'
            f'{now.strftime("%B %-d, %Y, %-I:%M %p")} {now.tzname()}</time>')


def shell(title, body, depth=0, desc="", head_extra="", current=""):
    up = "../" * depth
    nav = "".join(f'<a href="{up}{h}"{" aria-current=\"page\"" if h == current else ""}>{t}</a>' for h, t in NAV)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title><meta name="description" content="{esc(desc or DESCRIPTION)}">
<link rel="stylesheet" href="{up}style.css?v={STYLE_V}">{head_extra}</head><body>
<a class="skip" href="#main">Skip to content</a>
<header class="top"><div class="wrap"><a class="ia" href="https://archive.org/"><img src="{up}internet-archive.png" alt="Internet Archive" width="36" height="36"></a>
<a class="brand" href="{up}index.html"><span class="dot" aria-hidden="true"></span>{esc(TITLE)}</a>
<nav aria-label="Explorer">{nav}</nav></div></header>
<main id="main" class="wrap">{body}</main>
<footer class="wrap foot">
<p>A Wayback Machine Labs experiment, Internet Archive. Made from copies of <b>{SITE}</b> saved by the
<a href="https://web.archive.org/">Wayback Machine</a>; not the official {SITE} site or a publication of The Happy Body or its creators.</p>
<p>Feedback? <a href="mailto:info@archive.org?subject=The%20Happy%20Body%2C%20Rebuilt">Email us</a></p>
<p>{esc(CLAUDE_NOTICE)}</p>
<p>{A11Y_STATEMENT}</p>
<p>{last_updated()}</p></footer></body></html>"""


def thumb(slug, ts, depth, cls="th", alt=""):
    p = os.path.join(THUMBS, slug, ts + ".jpg")
    if not os.path.exists(p):
        return ""
    dst = os.path.join(PUB, "thumbs", slug)
    os.makedirs(dst, exist_ok=True)
    shutil.copyfile(p, os.path.join(dst, ts + ".jpg"))
    return f'<img class="{cls}" src="{"../" * depth}thumbs/{slug}/{ts}.jpg" alt="{esc(alt)}" loading="lazy" width="320" height="240">'


COMPARE_JS = open(os.path.join(TPL, "compare.js")).read() if os.path.exists(os.path.join(TPL, "compare.js")) else ""
HISTORY_JS = """(()=>{const b=document.getElementById('only-words');if(!b)return;b.closest('.filter').hidden=false;
const st=document.getElementById('vcount'),all=document.querySelectorAll('.versions>li');
const f=()=>{document.querySelectorAll('.versions li.code-only').forEach(l=>l.hidden=b.checked);
st.textContent=[...all].filter(l=>!l.hidden).length+' of '+all.length+' versions shown.'};b.addEventListener('change',f);f();
if(location.hash){const t=document.querySelector(location.hash);if(t){t.hidden=false;t.scrollIntoView()}}})();"""


def compare_page(v, title):
    vers = json.dumps([[r["ts"], int(r["wc"])] for r in v])
    body = (f'<p class="crumb"><a href="history.html">All versions of this page</a></p>'
            f'<h1 class="cmp-h">Compare two versions</h1><p class="t">{esc(title)}</p>'
            f'<div class="cmp-pick"><label>Earlier <select id="sa"></select></label> <label>Later <select id="sb"></select></label>'
            f'<fieldset class="mode"><legend class="sr">View</legend>'
            f'<label><input type="radio" name="mode" value="side" checked> Side by side</label>'
            f'<label><input type="radio" name="mode" value="swipe"> Swipe</label></fieldset>'
            f'<label class="sw" hidden>Swipe <input type="range" id="sw" min="0" max="100" value="50"></label></div>'
            f'<p class="note">Scrolling one copy scrolls the other.</p>'
            f'<div class="cmp" id="cmp"><iframe id="fa" title="Earlier version"></iframe><iframe id="fb" title="Later version"></iframe>'
            f'<div class="cmp-line" hidden></div></div>'
            f'<script type="application/json" id="vers">{vers}</script><script>{COMPARE_JS}</script>')
    return shell(f"Compare: {title}", body, 2)


def build():
    site = Site()
    if os.path.isdir(PUB):
        for sub in ("site", "a", "x", "thumbs", "pagefind"):
            shutil.rmtree(os.path.join(PUB, sub), ignore_errors=True)
    for sub in ("a", "x"):
        os.makedirs(os.path.join(PUB, sub), exist_ok=True)
    for f in ("style.css", "bar.css", "bar.js", "missing.svg", "internet-archive.png"):
        shutil.copyfile(os.path.join(TPL, f), os.path.join(PUB, f))
    keys = sorted(site.versions)
    # first pass: the words of every version, and whether they changed
    texts, titles = {}, {}
    for k in keys:
        v = site.versions[k]
        texts[k] = [visible_text(site.body(r["digest"])) for r in v]
        for i, r in enumerate(v):
            r["wc"] = i == 0 or texts[k][i] != texts[k][i - 1]
    years = sorted({str(y) for k in keys for r in site.versions[k] for y in range(int(r["ts"][:4]), int(r["last"][:4]) + 1)})
    with open(os.path.join(PUB, "versions.json"), "w") as f:
        json.dump({site.slugs[k]: [r["ts"] for r in site.versions[k]] for k in keys}, f, separators=(",", ":"))
    info = {}
    change_months = Counter()
    for n, k in enumerate(keys):
        v = site.versions[k]
        slug = site.slugs[k]
        d = os.path.join(PUB, "site", slug)
        os.makedirs(d, exist_ok=True)
        ttl = []
        for i in range(len(v)):
            out, title = rewrite_page(site, k, i, years, None)
            with open(os.path.join(d, v[i]["ts"] + ".html"), "w") as f:
                f.write(out)
            ttl.append(title)
        titles[k] = ttl
        with open(os.path.join(d, v[-1]["ts"] + ".html")) as f:  # newest copy; left out of search (already in it)
            newest = f.read().replace(' data-pagefind-body=""', "", 1)
        with open(os.path.join(d, "index.html"), "w") as f:
            f.write(newest)
        # history page
        rows = []
        n_words = sum(1 for r in v[1:] if r["wc"])
        for i, r in enumerate(v):
            span = short_date(r["ts"]) if r["ts"][:8] == r["last"][:8] else f'{short_date(r["ts"])} – {short_date(r["last"])}'
            if r["wc"]:
                change_months[r["ts"][:6]] += 1
            if i == 0:
                what = '<p class="note">First copy in the Wayback Machine.</p>'
            elif not r["wc"]:
                what = '<p class="note">Same words as the version before; only the page’s code or layout changed.</p>'
            else:
                lis, added, removed = diff_html(texts[k][i - 1], texts[k][i])
                what = (f'<details><summary>What changed in the words ({plural(added, "line")} added or edited, '
                        f'{removed:,} removed or edited)</summary><ul class="diff">{"".join(lis)}</ul></details>')
            cmp = (f'<a href="compare.html?a={v[i-1]["ts"]}&amp;b={r["ts"]}">compare with the version before</a> · ' if i else "")
            rows.append(f'<li id="v{r["ts"]}" class="{"words" if r["wc"] else "code-only"}">'
                        f'{thumb(slug, r["ts"], 2, alt="")}<div><h2 class="vh"><a href="{r["ts"]}.html">{esc(span)}</a>'
                        f' <span class="muted">version {i+1} · {plural(r["n"], "capture")}</span></h2>'
                        f'<p class="t">{esc(ttl[i])}</p>{what}'
                        f'<p class="small">{cmp}<a href="{WB}{r["ts"]}/{esc(r["orig"])}">open in the Wayback Machine</a></p></div></li>')
        moved = ""
        if k in site.redir:
            lst = site.redir[k]
            moved = (f'<p class="note">This address was also saved as a redirect to '
                     f'<span class="addr">{esc(lst[-1][1])}</span> ({short_date(lst[0][0])}'
                     f'{" – " + short_date(lst[-1][0]) if lst[-1][0][:8] != lst[0][0][:8] else ""}). '
                     f'<a href="../../moved.html">See all moved addresses</a>.</p>')
        code_only = len(v) - 1 - n_words
        filt = (f'<p class="filter" hidden><label><input type="checkbox" id="only-words" checked> '
                f'Show only versions where the words changed (hides {plural(code_only, "version")} that changed only code or layout)</label> '
                f'<span id="vcount" class="muted" role="status"></span></p>'
                if code_only else "")
        body = (f'<p class="crumb"><a href="../../pages.html">All pages</a></p><h1>{esc(ttl[-1])}</h1>'
                f'<p class="addr">{esc(v[-1]["orig"])}</p>'
                f'<p>{plural(len(v), "different version")} saved between {fmt_date(v[0]["ts"])} and '
                f'{fmt_date(v[-1]["last"])}; the words changed {plural(n_words, "time")}.</p>'
                f'<p class="btns"><a class="btn" href="index.html">Open the newest version</a>'
                + (f'<a class="btn alt" href="compare.html">Compare two versions</a>' if len(v) > 1 else '') +
                f'<a class="btn alt" href="{WB}*/{esc(v[-1]["orig"])}">Every capture in the Wayback Machine</a></p>'
                f'{moved}{filt}<ol class="versions" reversed>{"".join(reversed(rows))}</ol>'
                f'<script>{HISTORY_JS}</script>')
        with open(os.path.join(d, "history.html"), "w") as f:
            f.write(shell(f"History: {ttl[-1]}", body, 2))
        if len(v) > 1:
            with open(os.path.join(d, "compare.html"), "w") as f:
                f.write(compare_page(v, ttl[-1]))
        info[k] = {"slug": slug, "title": ttl[-1], "first": v[0]["ts"], "last": v[-1]["last"],
                   "versions": len(v), "text_changes": n_words, "orig": v[-1]["orig"],
                   "period": address_period(k), "newest": v[-1]["ts"]}
        if n % 50 == 0:
            print(n, "/", len(keys), k, flush=True)
    site.ext.save()
    write_overview(site, info, change_months, years)
    write_sitemap(info)
    print(len(keys), "pages,", sum(len(v) for v in site.versions.values()), "versions,",
          len(site.asset_files), "files,", len(site.ext.written), "outside stylesheets and fonts")


def write_sitemap(info):
    """sitemap.xml for web archives: the explorer pages, and each page's newest copy and history."""
    base = "https://wayback-labs.sf.archive.org/happybody/"
    urls = [base] + [base + p for p, _ in NAV]
    for x in info.values():
        urls += [f"{base}site/{x['slug']}/index.html", f"{base}site/{x['slug']}/history.html"]
    with open(os.path.join(PUB, "sitemap.xml"), "w") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n')
        f.writelines(f"<url><loc>{html.escape(u)}</loc></url>\n" for u in urls)
        f.write("</urlset>\n")


def write_overview(site, info, change_months, years_list):
    home = site.page_key(SITE)
    years = defaultdict(set)
    for k, v in site.versions.items():
        for r in v:
            for y in range(int(r["ts"][:4]), int(r["last"][:4]) + 1):
                years[str(y)].add(k)
    ycards = []
    for y in sorted(years):
        pv = site.page_version(home, y + "0701")
        if not pv:
            continue
        hv = pv[1]
        ycards.append(f'<li><a href="site/home/{hv}.html?at={y}0701"><span class="y">{y}</span>'
                      f'<span class="s">{plural(len(years[y]), "page")} saved · home page as of {short_date(hv)}</span></a></li>')
    yhtml = (f'<h1>The site, year by year</h1><p>Pick a year to open the home page as the Wayback Machine saw it '
             f'closest to that year’s middle. As you click around from there, each link opens the copy of that page '
             f'saved closest to the same date, so you walk the site as it was. The bar at the top tells you when a '
             f'page’s nearest copy is far from that date.</p><ul class="years">{"".join(ycards)}</ul>')
    with open(os.path.join(PUB, "years.html"), "w") as f:
        f.write(shell("The site, year by year", yhtml, 0, current="years.html"))

    # Changes by month
    months = sorted(change_months)
    mx = max(change_months.values())
    allm = [f"{y}{m:02d}" for y in range(int(months[0][:4]), int(months[-1][:4]) + 1) for m in range(1, 13)
            if months[0] <= f"{y}{m:02d}" <= months[-1]]
    bars = "".join(f'<li style="--h:{change_months[m]/mx:.3f}" title="{datetime.strptime(m,"%Y%m").strftime("%B %Y")}: '
                   f'{plural(change_months[m], "page")}"><span class="sr">{datetime.strptime(m,"%Y%m").strftime("%B %Y")}: '
                   f'{plural(change_months[m], "page")} first saved or changed</span></li>' for m in allm)
    labels = "".join(f'<span>{y}</span>' for y in range(int(months[0][:4]), int(months[-1][:4]) + 1, 2))
    ch = []
    for k, v in site.versions.items():
        for i, r in enumerate(v):
            if r["wc"]:
                ch.append((r["ts"], k, i))
    ch.sort(reverse=True)
    items = "".join(f'<li data-y="{ts[:4]}"><time datetime="{ts[:4]}-{ts[4:6]}-{ts[6:8]}">{short_date(ts)}</time> '
                    f'<a href="site/{info[k]["slug"]}/history.html#v{ts}">{esc(info[k]["title"])}</a> '
                    f'<span class="muted">{"first saved" if i == 0 else "words changed"}</span></li>' for ts, k, i in ch)
    yopts = "".join(f'<option value="{y}">{y}</option>' for y in sorted({c[0][:4] for c in ch}, reverse=True))
    chtml = (f'<h1>How the site changed</h1><p>Each bar is a month. Its height is the number of pages '
             f'whose words were first saved or changed in a copy from that month. A taller bar can mean the site '
             f'changed more, or simply that the Wayback Machine saved more of it that month.</p>'
             f'<figure class="chart"><ol class="bars">{bars}</ol><div class="xl">{labels}</div></figure>'
             f'<h2>Every change in the words, newest first</h2>'
             f'<p><label for="cy">Year</label> <select id="cy"><option value="">all years</option>{yopts}</select> '
             f'<span id="ccount" class="muted" role="status"></span></p>'
             f'<ul class="changes">{items}</ul>'
             f'<script>document.getElementById("cy").addEventListener("change",e=>{{const y=e.target.value;'
             f'let n=0;document.querySelectorAll(".changes li").forEach(l=>{{l.hidden=!!(y&&l.dataset.y!==y);n+=!l.hidden}});'
             f'document.getElementById("ccount").textContent=n+" changes shown."}})</script>')
    with open(os.path.join(PUB, "changes.html"), "w") as f:
        f.write(shell("How the site changed", chtml, 0, current="changes.html"))

    # All pages
    rows = []
    for k, x in sorted(info.items(), key=lambda kv: (-kv[1]["versions"], kv[0])):
        rows.append(f'<tr><td class="thc">{thumb(x["slug"], x["newest"], 0, "th sm")}</td>'
                    f'<td><a href="site/{x["slug"]}/index.html">{esc(x["title"])}</a><div class="addr">{esc(x["orig"])}</div></td>'
                    f'<td>{x["first"][:4]}–{x["last"][:4]}</td><td class="n">{x["versions"]}</td>'
                    f'<td class="n">{x["text_changes"]}</td><td><a href="site/{x["slug"]}/history.html">history</a></td></tr>')
    phtml = (f'<h1>All {len(info)} pages</h1><p>Every page of {SITE} with at least one good copy in the Wayback Machine. '
             f'“Versions” counts different copies; “word changes” counts the versions whose words differ from the one before.</p>'
             f'<label for="flt">Filter</label> <input id="flt" type="search" placeholder="title or address"> '
             f'<span id="pcount" class="muted" role="status"></span>'
             f'<div class="table-wrap"><table class="pages"><thead><tr><th scope="col"><span class="sr">Picture</span></th><th scope="col">Page</th><th scope="col">Saved</th><th scope="col">Versions</th>'
             f'<th scope="col">Word changes</th><th scope="col"><span class="sr">History</span></th></tr></thead>'
             f'<tbody>{"".join(rows)}</tbody></table></div>'
             f'<script>document.getElementById("flt").addEventListener("input",e=>{{const q=e.target.value.toLowerCase();'
             f'let n=0;document.querySelectorAll(".pages tbody tr").forEach(r=>{{r.hidden=!!(q&&!r.textContent.toLowerCase().includes(q));n+=!r.hidden}});'
             f'document.getElementById("pcount").textContent=n+" pages shown."}})</script>')
    with open(os.path.join(PUB, "pages.html"), "w") as f:
        f.write(shell("All pages", phtml, 0, current="pages.html"))

    # periods of the home page, from its own code
    hv = site.versions[home]
    per = []
    for r in hv:
        p = body_period(site.body(r["digest"]))
        if per and per[-1]["p"] == p:
            per[-1]["last"] = r["last"]
        else:
            per.append({"p": p, "ts": r["ts"], "last": r["last"]})

    stats = {"pages": len(info), "versions": sum(x["versions"] for x in info.values()),
             "files": len(site.asset_files), "captures": sum(site.captures.values()),
             "first": min(x["first"] for x in info.values()), "cap_first": site.t0,
             "cap_last": site.t1, "last": max(x["last"] for x in info.values()),
             "years": sorted(years), "word_changes": sum(x["text_changes"] for x in info.values()),
             "periods": per}
    with open(os.path.join(PUB, "stats.json"), "w") as f:
        json.dump(stats, f, indent=1)
    import pages_static
    pages_static.write(site, info, stats, ycards, shell)


if __name__ == "__main__":
    build()
