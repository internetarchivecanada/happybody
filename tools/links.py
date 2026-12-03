"""Find every address the site linked to or embedded, and check each one.

  python tools/links.py extract   # parse every saved page/stylesheet copy -> table link
  python tools/links.py wayback   # is each address in the Wayback Machine? -> table target
  python tools/links.py live      # for addresses not in the Wayback Machine: does the live web answer?
  python tools/links.py report    # data/report/*.csv
"""
import csv, os, re, sys, time, threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote
import requests
import warnings
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning
warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)
from common import DATA, OBJ, URL_ATTRS, EMBED_TAGS, db, key, abs_url, is_site, host_of, srcset_urls

UA = "WaybackMachineLabs-rebuild/1.0 (Internet Archive)"
S = requests.Session()
S.headers["User-Agent"] = UA
CSS_URL = re.compile(r"url\(\s*['\"]?([^'\")]+)['\"]?\s*\)", re.I)
CSS_IMPORT = re.compile(r"@import\s+['\"]([^'\"]+)['\"]", re.I)


def setup(c):
    c.execute("""create table if not exists link(src_digest text, src_key text, src_ts text, url text,
                 key text, kind text, internal int)""")
    c.execute("create index if not exists link_key on link(key)")
    c.execute("""create table if not exists target(key text primary key, url text, internal int, kind text,
                 n_pages int, first_seen text, last_seen text, wb_ok int, wb_err int, wb_first text,
                 wb_last text, wb_checked text, live_status text, live_final text, live_checked text)""")


def read(d):
    with open(os.path.join(OBJ, d), "rb") as f:
        return f.read()


def links_in_html(base, body):
    soup = BeautifulSoup(body, "lxml")
    b = soup.find("base", href=True)
    if b:
        base = abs_url(base, b["href"]) or base
    out = []
    for tag in soup.find_all(True):
        for a in URL_ATTRS:
            v = tag.get(a)
            if not v or not isinstance(v, str):
                continue
            vals = srcset_urls(v) if "srcset" in a else [v]
            for raw in vals:
                u = abs_url(base, raw)
                if u:
                    kind = "link" if tag.name in ("a", "area") or (tag.name == "link" and a == "href" and
                            "stylesheet" not in " ".join(tag.get("rel") or []).lower() and
                            "icon" not in " ".join(tag.get("rel") or []).lower()) else "embed"
                    if tag.name == "form":
                        kind = "form"
                    out.append((u, kind))
        st = tag.get("style")
        if st:
            out += [(u, "embed") for u in (abs_url(base, m) for m in CSS_URL.findall(st)) if u]
    for st in soup.find_all("style"):
        out += [(u, "embed") for u in (abs_url(base, m) for m in CSS_URL.findall(st.get_text()) + CSS_IMPORT.findall(st.get_text())) if u]
    return out


def links_in_css(base, body):
    t = body.decode("utf-8", "replace")
    return [(u, "embed") for u in (abs_url(base, m) for m in CSS_URL.findall(t) + CSS_IMPORT.findall(t)) if u]


def cmd_extract():
    c = db()
    setup(c)
    c.execute("delete from link")
    rows = c.execute("""select digest,urlkey,ts,original,mime from obj where state='ok'
                        and (mime like 'text/html%' or mime='text/css' or original like '%.css%')""").fetchall()
    for i, (d, uk, ts, orig, mime) in enumerate(rows):
        body = read(d)
        fn = links_in_css if (mime == "text/css" or ".css" in orig.split("?")[0][-5:]) else links_in_html
        try:
            found = fn(orig, body)
        except Exception as e:  # noqa: BLE001
            print("parse failed", orig, e)
            continue
        sk = key(orig)
        seen = set()
        for u, kind in found:
            k = key(u)
            if not k or (k, kind) in seen:
                continue
            seen.add((k, kind))
            c.execute("insert into link values(?,?,?,?,?,?,?)", (d, sk, ts, u, k, kind, int(is_site(u))))
        if i % 500 == 0:
            c.commit()
            print(i, "/", len(rows), flush=True)
    c.commit()
    # one row per distinct address
    c.execute("delete from target where wb_checked is null")
    c.execute("""insert or ignore into target(key,url,internal,kind,n_pages,first_seen,last_seen)
                 select key, min(url), max(internal), case when sum(kind='link')>0 then 'link'
                        when sum(kind='form')=count(*) then 'form' else 'embed' end,
                        count(distinct src_key), min(src_ts), max(src_ts) from link group by key""")
    c.commit()
    print(c.execute("select internal,kind,count(*) from target group by 1,2").fetchall())


def site_capture_index(c):
    """key -> (n ok captures, n error captures, first, last) from the site's own CDX list."""
    idx = defaultdict(lambda: [0, 0, None, None])
    for orig, st, ts, mime in c.execute("select original,status,ts,mime from cap"):
        k = key(orig)
        if not k:
            continue
        r = idx[k]
        if st and (st[0] in "23" or st == "-"):
            r[0] += 1
        else:
            r[1] += 1
        r[2] = min(r[2] or ts, ts)
        r[3] = max(r[3] or ts, ts)
    return idx


lock = threading.Lock()


def cdx_query(url, q):
    u = ("https://web.archive.org/cdx/search/cdx?url=" + quote(url, safe="") +
         "&output=json&fl=timestamp,statuscode" + q)
    for i in range(8):
        try:
            r = S.get(u, timeout=60)
            if r.status_code == 200:
                j = r.json() if r.text.strip() else []
                return j[1] if len(j) > 1 else None
            if r.status_code in (400, 403):
                return None
        except Exception:  # noqa: BLE001
            pass
        time.sleep(min(5 * 2 ** i, 120))
    raise IOError("CDX not answering")


def cdx_check(url):
    """-> (first good ts, last good ts, has good, has only-error captures)"""
    good = "&filter=statuscode:[23]..|-"
    first = cdx_query(url, good + "&limit=1")
    if first:
        last = cdx_query(url, good + "&limit=-1")
        return first[0], (last or first)[0], 1, 0
    anyc = cdx_query(url, "&limit=1")
    if anyc:
        return anyc[0], anyc[0], 0, 1
    return None, None, 0, 0


def cmd_wayback(workers=3):
    c = db()
    setup(c)
    idx = site_capture_index(c)
    # internal addresses: answered from the site's own capture list
    for k, url in c.execute("select key,url from target where internal=1 and wb_checked is null").fetchall():
        ok, err, first, last = idx.get(k, [0, 0, None, None])
        if not ok and "?" in k:  # same page, ignoring a cache-busting query
            ok2, err2, f2, l2 = idx.get(k.split("?")[0], [0, 0, None, None])
            if ok2 and re.search(r"\?(ver|v|rev|itok|ts)=", k):
                ok, err, first, last = ok2, err2, f2, l2
        c.execute("update target set wb_ok=?,wb_err=?,wb_first=?,wb_last=?,wb_checked='site-cdx' where key=?",
                  (ok, err, first, last, k))
    c.commit()
    todo = c.execute("select key,url from target where internal=0 and wb_checked is null").fetchall()
    print(len(todo), "outside addresses to check", flush=True)

    def one(row):
        k, url = row
        try:
            first, last, ok, err = cdx_check(url)
        except IOError:
            return "error"
        with lock:
            c2 = db()
            c2.execute("update target set wb_ok=?,wb_err=?,wb_first=?,wb_last=?,wb_checked=? where key=?",
                       (ok, err, first, last, time.strftime("%Y-%m-%d"), k))
            c2.commit()
            c2.close()
        return ok

    n = 0
    with ThreadPoolExecutor(workers) as ex:
        for _ in ex.map(one, todo):
            n += 1
            if n % 200 == 0:
                print(n, time.strftime("%H:%M:%S"), flush=True)
    print(c.execute("select internal, wb_ok>0, wb_err>0, count(*) from target group by 1,2,3").fetchall())


def cmd_live(workers=6):
    c = db()
    # pages and files people clicked to first, then images and other embedded files
    todo = c.execute("""select key,url from target where coalesce(wb_ok,0)=0 and live_checked is null
                        and kind!='form' order by kind!='link', internal""").fetchall()
    print(len(todo), "addresses to check on the live web", flush=True)
    last_hit = defaultdict(float)
    hl = threading.Lock()

    def one(row):
        k, url = row
        h = host_of(url)
        gap = 10 if h.endswith("thehappybody.com") else 2  # the site's robots.txt asks for 10 s
        while True:
            with hl:
                if time.time() - last_hit[h] >= gap:
                    last_hit[h] = time.time()
                    break
            time.sleep(0.5)
        try:
            r = S.get(url, timeout=30, allow_redirects=True, stream=True)
            st, final = str(r.status_code), r.url
            r.close()
        except requests.exceptions.SSLError:
            st, final = "tls error", ""
        except requests.exceptions.ConnectionError as e:
            st, final = ("no such host" if "Name or service" in str(e) or "nodename" in str(e) or
                         "Failed to resolve" in str(e) else "no connection"), ""
        except requests.exceptions.Timeout:
            st, final = "timeout", ""
        except Exception as e:  # noqa: BLE001
            st, final = "error: " + type(e).__name__, ""
        with lock:
            c2 = db()
            c2.execute("update target set live_status=?, live_final=?, live_checked=? where key=?",
                       (st, final, time.strftime("%Y-%m-%d %H:%M"), k))
            c2.commit()
            c2.close()

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(one, todo))
    print(c.execute("select live_status,count(*) from target where live_checked is not null group by 1 order by 2 desc").fetchall())


def live_ok(st):
    return st and st[:1] == "2"


def cmd_report():
    c = db()
    os.makedirs(os.path.join(DATA, "report"), exist_ok=True)
    cols = ["url", "internal", "kind", "n_pages", "first_seen", "last_seen", "wb_ok", "wb_err",
            "wb_first", "wb_last", "live_status", "live_final", "live_checked"]
    rows = c.execute(f"select {','.join(cols)} from target order by internal desc, url").fetchall()
    with open(os.path.join(DATA, "report", "all-addresses.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        w.writerows(rows)
    lost = [r for r in rows if not r[6] and r[2] != "form" and r[12] and not live_ok(r[10])]
    pending = [r for r in rows if not r[6] and r[2] != "form" and not r[12]]
    with open(os.path.join(DATA, "report", "pending.txt"), "w") as f:
        f.write(str(len(pending)))
    with open(os.path.join(DATA, "report", "not-archived-not-live.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        w.writerows(lost)
    print(len(rows), "addresses;", len(lost), "neither in the Wayback Machine nor answering on the live web;",
          len(pending), "not yet checked on the live web")


if __name__ == "__main__":
    {"extract": cmd_extract, "wayback": cmd_wayback, "live": cmd_live, "report": cmd_report}[sys.argv[1]]()
