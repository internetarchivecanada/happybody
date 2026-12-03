"""Build the static rebuild of thehappybody.com from the saved Wayback copies.

  python tools/build.py            # writes public/

public/site/<slug>/<ts>.html   one file per distinct version of each page
public/site/<slug>/index.html  the newest version
public/site/<slug>/history.html every version, with what changed in the text
public/a/<digest>.<ext>         images, stylesheets, scripts, documents
public/index.html, about.html, years.html, pages.html, missing.html
"""
import bisect, csv, difflib, hashlib, html, json, os, re, shutil, sys
from collections import defaultdict, Counter
from datetime import datetime
import warnings
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning, Comment
warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)
from common import DATA, OBJ, URL_ATTRS, db, key, abs_url, is_site, srcset_urls

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PUB = os.environ.get("HB_PUBLIC", os.path.join(ROOT, "public"))
TPL = os.path.join(ROOT, "templates")
SITE = "thehappybody.com"
TITLE = "The Happy Body, Rebuilt"
WB = "https://web.archive.org/web/"
CSS_URL = re.compile(r"""url\(\s*(['"]?)([^'")]+)\1\s*\)""", re.I)
CSS_IMPORT = re.compile(r"""@import\s+(['"])([^'"]+)\1""", re.I)
TRACKERS = re.compile(r"google-analytics|googletagmanager|gtag\(|_gaq|fbevents|connect\.facebook\.net|"
                      r"hotjar|statcounter|quantserve|doubleclick|clarity\.ms|hs-scripts|"
                      r"stats\.wp\.com|pixel|matomo|piwik", re.I)
EXT = {"image/jpeg": ".jpg", "image/png": ".png", "image/gif": ".gif", "image/webp": ".webp",
       "image/svg+xml": ".svg", "image/x-icon": ".ico", "image/vnd.microsoft.icon": ".ico",
       "text/css": ".css", "application/javascript": ".js", "application/x-javascript": ".js",
       "text/javascript": ".js", "application/pdf": ".pdf", "application/json": ".json",
       "text/plain": ".txt", "text/xml": ".xml", "application/rss+xml": ".xml",
       "font/woff": ".woff", "font/woff2": ".woff2", "application/font-woff": ".woff",
       "application/font-woff2": ".woff2", "application/vnd.ms-fontobject": ".eot",
       "font/ttf": ".ttf", "application/x-font-ttf": ".ttf", "audio/mpeg": ".mp3",
       "video/mp4": ".mp4", "video/x-ms-wmv": ".wmv", "application/x-shockwave-flash": ".swf"}


def fmt_date(ts):
    return datetime.strptime(ts[:8], "%Y%m%d").strftime("%B %-d, %Y")


def short_date(ts):
    return datetime.strptime(ts[:8], "%Y%m%d").strftime("%b %-d, %Y")


def esc(s):
    return html.escape(s or "", quote=True)


def slugify(k):
    path = k[len(SITE):] if k.startswith(SITE) else k
    if k.startswith("promo." + SITE):
        path = "promo" + k[len("promo." + SITE):]
    s = re.sub(r"[^a-z0-9]+", "-", path.lower()).strip("-")
    return s[:90] or "home"


def is_html_obj(mime, body):
    if mime and mime.startswith("text/html"):
        return True
    head = body[:600].lower()
    return mime in ("warc/revisit", "unk", "") and (b"<html" in head or b"<!doctype html" in head)


def html_ok(body):
    """Reject tiny Wayback redirect stubs that sometimes stand in for a page."""
    if len(body) < 1500 and (b"Got an HTTP 30" in body or b"Redirecting to" in body):
        return False
    return len(body) > 200


# ----------------------------------------------------------------------------- load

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
    return hashlib.sha1(t.encode()).hexdigest()


class Site:
    def __init__(self):
        c = db()
        self.objs = {d: (mime, state, orig) for d, mime, state, orig in
                     c.execute("select digest,mime,state,original from obj")}
        caps = c.execute("select urlkey,ts,original,mime,status,digest from cap order by ts").fetchall()
        self.pages = defaultdict(list)    # key -> [(ts, digest, original)] every capture of an HTML copy
        self.assets = defaultdict(list)   # key -> [(ts, digest)]
        self.redirects = defaultdict(list)
        self.captures = Counter()
        self.cap_ts = [r[1] for r in caps]
        html_digests = set()
        for d, (mime, state, orig) in self.objs.items():
            if state == "ok" and mime and mime.startswith("text/html"):
                html_digests.add(d)
        for uk, ts, orig, mime, st, d in caps:
            k = key(orig)
            if not k:
                continue
            self.captures[k] += 1
            o = self.objs.get(d)
            if st in ("301", "302", "303", "307", "308"):
                self.redirects[k].append(ts)
                continue
            if not o or o[1] != "ok":
                continue
            if d in html_digests:
                body = self.body(d)
                if html_ok(body):
                    self.pages[k].append((ts, d, orig))
            elif st in ("200", "-"):
                self.assets[k].append((ts, d))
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

    def body(self, d):
        with open(os.path.join(OBJ, d), "rb") as f:
            return f.read()

    def nearest(self, tss, ts):
        i = bisect.bisect_right(tss, ts)
        cands = []
        if i > 0:
            cands.append(i - 1)
        if i < len(tss):
            cands.append(i)
        return min(cands, key=lambda j: abs(int(tss[j][:8]) - int(ts[:8])))

    def page_version(self, k, ts):
        if k not in self.versions:
            alt = k.rstrip("/")
            for cand in (k + "/", alt, k.replace("/index.html", ""), k.split("?")[0] if "?ver=" in k else None):
                if cand and cand in self.versions:
                    k = cand
                    break
            else:
                return None
        return k, self.versions[k][self.nearest(self.vts[k], ts)]["ts"]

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
            ts = min(t for t, dd in self.cap_of(d))
            text = self.rewrite_css(text, orig, ts, prefix="")
            with open(dst, "w") as f:
                f.write(text)
        elif not os.path.exists(dst):
            shutil.copyfile(os.path.join(OBJ, d), dst)
        return name

    def cap_of(self, d):
        for k, lst in self.assets.items():
            for t, dd in lst:
                if dd == d:
                    yield t, dd

    def rewrite_css(self, text, base, ts, prefix):
        def sub(m):
            raw = m.group(2) if m.re is CSS_URL else m.group(2)
            new = self.embed_url(base, raw, ts, prefix, "cs_" if raw.split("?")[0].endswith(".css") else "im_")
            if new is None:
                return m.group(0)
            return f'url("{new}")' if m.re is CSS_URL else f'@import "{new}"'
        text = CSS_URL.sub(sub, text)
        return CSS_IMPORT.sub(sub, text)

    def embed_url(self, base, raw, ts, prefix, flag="im_"):
        u = abs_url(base, raw)
        if not u:
            return None
        k = key(u)
        if is_site(u) and k:
            name = self.asset(k, ts)
            if name:
                return prefix + name
        return f"{WB}{ts}{flag}/{u}"


# ----------------------------------------------------------------------------- pages

def visible_text(soup_or_body):
    soup = soup_or_body if isinstance(soup_or_body, BeautifulSoup) else BeautifulSoup(soup_or_body, "lxml")
    for t in soup(["script", "style", "noscript", "template"]):
        t.decompose()
    body = soup.body or soup
    lines = []
    for line in body.get_text("\n").split("\n"):
        line = re.sub(r"\s+", " ", line).strip()
        if line:
            lines.append(line)
    return lines


def page_title(soup, k):
    t = soup.title.get_text(" ", strip=True) if soup.title else ""
    return re.sub(r"\s+", " ", t)[:150] or k


BAR_CSS = open(os.path.join(TPL, "bar.css")).read() if os.path.exists(os.path.join(TPL, "bar.css")) else ""


def bar_html(site, k, i, title):
    v = site.versions[k]
    r = v[i]
    slug = site.slugs[k]
    prev_ = f'<a href="{v[i-1]["ts"]}.html" rel="prev">&larr; {short_date(v[i-1]["ts"])}</a>' if i > 0 else '<span class="hbx-off">&larr; earliest</span>'
    next_ = f'<a href="{v[i+1]["ts"]}.html" rel="next">{short_date(v[i+1]["ts"])} &rarr;</a>' if i < len(v) - 1 else '<span class="hbx-off">newest &rarr;</span>'
    seen = fmt_date(r["ts"]) if r["ts"][:8] == r["last"][:8] else f'{fmt_date(r["ts"])} to {fmt_date(r["last"])}'
    years = sorted({t["ts"][:4] for t in v})
    return f"""<div id="hbx-bar" role="region" aria-label="About this archived copy"><style>{BAR_CSS}</style>
<div class="hbx-in"><a class="hbx-home" href="../../index.html">{esc(TITLE)}</a>
<span class="hbx-when">Version {i+1} of {len(v)} · captured {esc(seen)}</span>
<nav class="hbx-nav" aria-label="Versions of this page">{prev_}
<a href="history.html">all versions &amp; changes</a>{next_}</nav>
<a class="hbx-wb" href="{WB}{r['ts']}/{esc(r['orig'])}">this copy in the Wayback Machine</a></div>
<script>if(location.hash=="#hbx-shot")document.getElementById("hbx-bar").style.display="none"</script></div>"""


def rewrite_page(site, k, i):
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
    for t in soup.find_all(True):
        for a in URL_ATTRS:
            v = t.get(a)
            if not v or not isinstance(v, str):
                continue
            if "srcset" in a:
                parts = []
                for part in v.split(","):
                    bits = part.strip().split()
                    if not bits:
                        continue
                    new = site.embed_url(base, bits[0], ts, "../../a/")
                    parts.append(" ".join([new or bits[0]] + bits[1:]))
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
                new = site.embed_url(base, v, ts, "../../a/", flag)
                if new:
                    t[a] = new
        st = t.get("style") if t.attrs else None
        if st and "url(" in st:
            t["style"] = site.rewrite_css(st, base, ts, "../../a/")
    for st in soup.find_all("style"):
        if st.string:
            st.string = site.rewrite_css(st.string, base, ts, "../../a/")
    head = soup.head or soup.new_tag("head")
    if not soup.head and soup.html:
        soup.html.insert(0, head)
    for m_ in soup.find_all("meta"):
        if m_.get("charset") or (m_.get("http-equiv") or "").lower() == "content-type":
            m_.decompose()
    head.insert(0, soup.new_tag("meta", attrs={"charset": "utf-8"}))
    m = soup.new_tag("meta", attrs={"name": "robots", "content": "noindex"}) if i < len(site.versions[k]) - 1 else None
    if m:
        head.append(m)
    body = soup.body
    bar = BeautifulSoup(bar_html(site, k, i, title), "html.parser")
    if body:
        body.insert(0, bar)
    elif soup.find("frameset"):
        # framesets have no body: put the bar in a noframes-safe spot at the top of the frameset
        fs = soup.find("frameset")
        fs.insert_before(bar)
    else:
        soup.append(bar)
    return str(soup), title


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


# ----------------------------------------------------------------------------- shells

def shell(title, body, depth=0, desc=""):
    up = "../" * depth
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title><meta name="description" content="{esc(desc)}">
<link rel="stylesheet" href="{up}style.css?v={STYLE_V}"></head><body>
<a class="skip" href="#main">Skip to content</a>
<header class="top"><div class="wrap"><a class="brand" href="{up}index.html">{esc(TITLE)}</a>
<nav aria-label="Explorer"><a href="{up}years.html">By year</a><a href="{up}changes.html">Changes</a><a href="{up}pages.html">All pages</a><a href="{up}missing.html">Not archived</a><a href="{up}about.html">About</a></nav></div></header>
<main id="main" class="wrap">{body}</main>
<footer class="wrap foot"><p>A Wayback Machine Labs rebuild of <b>{SITE}</b>, made from copies in the
<a href="https://web.archive.org/web/*/{SITE}*">Wayback Machine</a> at the Internet Archive.
Built {datetime.now().strftime('%B %-d, %Y')}.</p></footer></body></html>"""


STYLE_V = "2"


def plural(n, word):
    return f"{n:,} {word}{'' if n == 1 else 's'}"


def diff_html(a, b, limit=80):
    out, added, removed = [], 0, 0
    for line in difflib.unified_diff(a, b, lineterm="", n=0):
        if line.startswith(("---", "+++", "@@")):
            continue
        cls = "add" if line.startswith("+") else "del"
        added += cls == "add"
        removed += cls == "del"
        out.append(f'<li class="{cls}"><span class="sr">{"added" if cls=="add" else "removed"}: </span>{esc(line[1:])}</li>')
    more = len(out) - limit
    out = out[:limit]
    if more > 0:
        out.append(f'<li class="more">…and {more} more changed lines</li>')
    return out, added, removed


def cmp_link(v, i):
    if i == 0:
        return ""
    return f'<a href="compare.html?a={v[i-1]["ts"]}&amp;b={v[i]["ts"]}">Compare side by side with the version before</a> · '


COMPARE_JS = """const V=JSON.parse(document.getElementById('vers').textContent),q=new URLSearchParams(location.search);
const fmt=t=>new Date(t.slice(0,4)+'-'+t.slice(4,6)+'-'+t.slice(6,8)+'T12:00:00Z').toLocaleDateString('en-US',{year:'numeric',month:'short',day:'numeric',timeZone:'UTC'});
for(const s of ['a','b']){const el=document.getElementById('s'+s);
 V.forEach((t,i)=>{const o=document.createElement('option');o.value=t;o.textContent=fmt(t)+' (version '+(i+1)+')';el.append(o)});
 el.value=q.get(s)&&V.includes(q.get(s))?q.get(s):(s=='a'?V[Math.max(0,V.length-2)]:V[V.length-1]);
 el.addEventListener('change',show)}
function show(){const a=document.getElementById('sa').value,b=document.getElementById('sb').value;
 document.getElementById('fa').src=a+'.html';document.getElementById('fb').src=b+'.html';
 history.replaceState(null,'','?a='+a+'&b='+b)}
show();"""


def compare_page(v, title):
    vers = json.dumps([r["ts"] for r in v])
    body = (f'<p class="crumb"><a href="history.html">All versions of this page</a></p>'
            f'<h1 class="cmp-h">Compare two versions: {esc(title)}</h1>'
            f'<div class="cmp-pick"><label>Left <select id="sa"></select></label> <label>Right <select id="sb"></select></label></div>'
            f'<div class="cmp"><iframe id="fa" title="Earlier version"></iframe><iframe id="fb" title="Later version"></iframe></div>'
            f'<script type="application/json" id="vers">{vers}</script><script>{COMPARE_JS}</script>')
    return shell(f"Compare: {title}", body, 2)


def build():
    site = Site()
    if os.path.isdir(PUB):
        for sub in ("site", "a"):
            shutil.rmtree(os.path.join(PUB, sub), ignore_errors=True)
    os.makedirs(os.path.join(PUB, "a"), exist_ok=True)
    shutil.copyfile(os.path.join(TPL, "style.css"), os.path.join(PUB, "style.css"))
    info = {}
    change_months = Counter()
    keys = sorted(site.versions)
    for n, k in enumerate(keys):
        v = site.versions[k]
        slug = site.slugs[k]
        d = os.path.join(PUB, "site", slug)
        os.makedirs(d, exist_ok=True)
        texts, titles = [], []
        for i in range(len(v)):
            out, title = rewrite_page(site, k, i)
            with open(os.path.join(d, v[i]["ts"] + ".html"), "w") as f:
                f.write(out)
            texts.append(visible_text(site.body(v[i]["digest"])))
            titles.append(title)
        shutil.copyfile(os.path.join(d, v[-1]["ts"] + ".html"), os.path.join(d, "index.html"))
        # history page
        rows = []
        last_text_i = None
        text_changes = 0
        for i, r in enumerate(v):
            span = short_date(r["ts"]) if r["ts"][:8] == r["last"][:8] else f'{short_date(r["ts"])} – {short_date(r["last"])}'
            if i == 0:
                what = '<p class="note">First copy in the Wayback Machine.</p>'
                text_changes += 1
                change_months[r["ts"][:6]] += 1
            elif texts[i] == texts[i - 1]:
                what = '<p class="note">Same words as the version before; only the page’s code or layout changed.</p>'
            else:
                text_changes += 1
                change_months[r["ts"][:6]] += 1
                lis, added, removed = diff_html(texts[i - 1], texts[i])
                what = (f'<details><summary>What changed in the words ({plural(added, "line")} added, '
                        f'{removed:,} removed)</summary><ul class="diff">{"".join(lis)}</ul></details>')
            rows.append(f'<li id="v{r["ts"]}"><h3><a href="{r["ts"]}.html">{esc(span)}</a>'
                        f' <span class="muted">version {i+1} · {r["n"]} capture{"s" if r["n"]!=1 else ""}</span></h3>'
                        f'<p class="t">{esc(titles[i])}</p>{what}'
                        f'<p class="small">{cmp_link(v, i)}<a href="{WB}{r["ts"]}/{esc(r["orig"])}">Open in the Wayback Machine</a></p></li>')
        body = (f'<p class="crumb"><a href="../../pages.html">All pages</a></p><h1>{esc(titles[-1])}</h1>'
                f'<p class="addr">{esc(v[-1]["orig"])}</p>'
                f'<p>{len(v)} different version{"s" if len(v)!=1 else ""} saved between {fmt_date(v[0]["ts"])} and '
                f'{fmt_date(v[-1]["last"])}; the words changed {plural(max(text_changes-1,0), "time")}. '
                f'<a href="index.html">Open the newest version</a> · '
                + (f'<a href="compare.html">Compare any two versions side by side</a> · ' if len(v) > 1 else '') +
                f'<a href="{WB}*/{esc(v[-1]["orig"])}">every capture in the Wayback Machine</a></p>'
                f'<ol class="versions" reversed>{"".join(reversed(rows))}</ol>')
        with open(os.path.join(d, "history.html"), "w") as f:
            f.write(shell(f"History: {titles[-1]}", body, 2))
        if len(v) > 1:
            with open(os.path.join(d, "compare.html"), "w") as f:
                f.write(compare_page(v, titles[-1]))
        info[k] = {"slug": slug, "title": titles[-1], "first": v[0]["ts"], "last": v[-1]["last"],
                   "versions": len(v), "text_changes": max(text_changes - 1, 0), "orig": v[-1]["orig"],
                   "years": sorted({r["ts"][:4] for r in v})}
        if n % 50 == 0:
            print(n, "/", len(keys), k, flush=True)
    write_overview(site, info, change_months)
    with open(os.path.join(PUB, "404.html"), "w") as f:
        f.write(shell("Not here", '<h1>Not in this rebuild</h1><p>There is no page at this address in the rebuild. '
                      '<a href="/happybody/pages.html">See all pages</a> or <a href="/happybody/">go to the start</a>.</p>', 0)
                .replace('href="style.css', 'href="/happybody/style.css').replace('href="index.html"', 'href="/happybody/"')
                .replace('<a href="years.html">', '<a href="/happybody/years.html">').replace('<a href="changes.html">', '<a href="/happybody/changes.html">')
                .replace('<a href="pages.html">', '<a href="/happybody/pages.html">').replace('<a href="missing.html">', '<a href="/happybody/missing.html">')
                .replace('<a href="about.html">', '<a href="/happybody/about.html">'))
    print(len(keys), "pages,", sum(len(v) for v in site.versions.values()), "versions,",
          len(site.asset_files), "files")


# ----------------------------------------------------------------------------- overview pages

def write_overview(site, info, change_months):
    home = SITE
    years = defaultdict(set)
    for k, v in site.versions.items():
        for r in v:
            for y in range(int(r["ts"][:4]), int(r["last"][:4]) + 1):
                years[str(y)].add(k)
    # By year: the home page as it was that year, and which pages were saved that year
    ycards = []
    for y in sorted(years):
        pv = site.page_version(home, y + "0701")
        if not pv:
            continue
        hv = pv[1]
        ycards.append(f'<li><a href="site/home/{hv}.html"><span class="y">{y}</span>'
                      f'<span class="s">{len(years[y])} pages · home page as of {short_date(hv)}</span></a></li>')
    yhtml = (f'<h1>The site, year by year</h1><p>Pick a year to open the home page as the Wayback Machine saw it '
             f'closest to that year’s middle. Links from there take you to the copy of each page nearest that date, '
             f'so you can walk the site as it was.</p><ul class="years">{"".join(ycards)}</ul>')
    with open(os.path.join(PUB, "years.html"), "w") as f:
        f.write(shell("The site, year by year", yhtml, 0))

    # Changes by month
    months = sorted(change_months)
    if months:
        mx = max(change_months.values())
        allm = []
        y0, y1 = int(months[0][:4]), int(months[-1][:4])
        for y in range(y0, y1 + 1):
            for m in range(1, 13):
                ym = f"{y}{m:02d}"
                if months[0] <= ym <= months[-1]:
                    allm.append(ym)
        bars = "".join(f'<li style="--h:{change_months[m]/mx:.3f}" title="{datetime.strptime(m,"%Y%m").strftime("%B %Y")}: {change_months[m]} pages"><span class="sr">{datetime.strptime(m,"%Y%m").strftime("%B %Y")}: {change_months[m]} pages first saved or changed</span></li>' for m in allm)
        labels = "".join(f'<span>{y}</span>' for y in range(y0, y1 + 1, 2))
    # recent changes list (text changes), newest first
    ch = []
    for k, v in site.versions.items():
        for i, r in enumerate(v):
            ch.append((r["ts"], k, i))
    ch.sort(reverse=True)
    items = []
    for ts, k, i in ch[:400]:
        what = "first saved" if i == 0 else "changed"
        items.append(f'<li><time>{short_date(ts)}</time> <a href="site/{info[k]["slug"]}/history.html#v{ts}">{esc(info[k]["title"])}</a> <span class="muted">{what}</span></li>')
    chtml = (f'<h1>How the site changed</h1><p>Each bar is a month. Its height is the number of pages '
             f'whose words were first saved or changed in a copy from that month. A taller bar can mean the site '
             f'changed more, or simply that the Wayback Machine saved more of it that month.</p>'
             f'<figure class="chart"><ol class="bars">{bars}</ol><div class="xl">{labels}</div></figure>'
             f'<h2>Newest versions first</h2><ul class="changes">{"".join(items)}</ul>')
    with open(os.path.join(PUB, "changes.html"), "w") as f:
        f.write(shell("How the site changed", chtml, 0))

    # All pages
    rows = []
    for k, x in sorted(info.items(), key=lambda kv: (-kv[1]["versions"], kv[0])):
        rows.append(f'<tr><td><a href="site/{x["slug"]}/index.html">{esc(x["title"])}</a><div class="addr">{esc(x["orig"])}</div></td>'
                    f'<td>{x["first"][:4]}–{x["last"][:4]}</td><td class="n">{x["versions"]}</td>'
                    f'<td class="n">{x["text_changes"]}</td><td><a href="site/{x["slug"]}/history.html">history</a></td></tr>')
    phtml = (f'<h1>All {len(info)} pages</h1><p>Every page of {SITE} with at least one good copy in the Wayback Machine. '
             f'“Versions” counts different copies; “word changes” counts the versions whose words differ from the one before.</p>'
             f'<label for="flt">Filter</label> <input id="flt" type="search" placeholder="title or address">'
             f'<table class="pages"><thead><tr><th scope="col">Page</th><th scope="col">Saved</th><th scope="col">Versions</th>'
             f'<th scope="col">Word changes</th><th scope="col"><span class="sr">History</span></th></tr></thead>'
             f'<tbody>{"".join(rows)}</tbody></table>'
             f'<script>document.getElementById("flt").addEventListener("input",e=>{{const q=e.target.value.toLowerCase();'
             f'document.querySelectorAll(".pages tbody tr").forEach(r=>r.hidden=q&&!r.textContent.toLowerCase().includes(q))}})</script>')
    with open(os.path.join(PUB, "pages.html"), "w") as f:
        f.write(shell("All pages", phtml, 0))

    stats = {"pages": len(info), "versions": sum(x["versions"] for x in info.values()),
             "files": len(site.asset_files), "captures": sum(site.captures.values()),
             "first": min(x["first"] for x in info.values()), "cap_first": min(site.cap_ts),
             "cap_last": max(site.cap_ts), "last": max(x["last"] for x in info.values()),
             "years": sorted(years)}
    with open(os.path.join(PUB, "stats.json"), "w") as f:
        json.dump(stats, f, indent=1)
    import pages_static
    pages_static.write(site, info, stats, ycards, shell)


if __name__ == "__main__":
    build()
