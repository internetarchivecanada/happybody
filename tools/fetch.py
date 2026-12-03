"""Copy every distinct Wayback Machine capture of thehappybody.com.

  python tools/fetch.py cdx      # refresh the capture list (CDX) into data/hb.db
  python tools/fetch.py fetch    # download each distinct copy (resumable)
  python tools/fetch.py status

One file per distinct content digest, saved as data/obj/<digest>. Each is the
earliest 200 capture carrying that digest, fetched raw (id_) so it is exactly
what the crawler saw.
"""
import json, os, sqlite3, sys, time, threading
from concurrent.futures import ThreadPoolExecutor
import requests

DATA = os.environ.get("HB_DATA", os.path.join(os.path.dirname(__file__), "..", "data"))
DB = os.path.join(DATA, "hb.db")
OBJ = os.path.join(DATA, "obj")
DOMAIN = "thehappybody.com"
UA = "WaybackMachineLabs-rebuild/1.0 (Internet Archive)"
S = requests.Session()
S.headers["User-Agent"] = UA


def db():
    c = sqlite3.connect(DB, timeout=60)
    c.execute("""create table if not exists cap(urlkey text, ts text, original text, mime text,
                 status text, digest text, length text, primary key(urlkey, ts, original))""")
    c.execute("""create table if not exists obj(digest text primary key, urlkey text, ts text,
                 original text, mime text, size int, state text, note text)""")
    return c


def get(url, tries=8, **kw):
    wait = 5
    for i in range(tries):
        try:
            r = S.get(url, timeout=120, allow_redirects=False, **kw)
            if r.status_code in (429, 500, 502, 503, 504):
                raise IOError(f"HTTP {r.status_code}")
            return r
        except Exception as e:  # noqa: BLE001 - retry any network failure
            if i == tries - 1:
                raise
            time.sleep(wait)
            wait = min(wait * 2, 300)


def cmd_cdx():
    r = get(f"https://web.archive.org/cdx/search/cdx?url={DOMAIN}&matchType=domain&output=json"
            "&fl=urlkey,timestamp,original,mimetype,statuscode,digest,length&limit=500000")
    rows = r.json()[1:]
    c = db()
    c.executemany("insert or ignore into cap values(?,?,?,?,?,?,?)", rows)
    # one object per digest: the earliest 200 capture that is not a revisit
    c.execute("""insert or ignore into obj(digest,urlkey,ts,original,mime,state)
                 select digest,urlkey,min(ts),original,mime,'todo' from cap
                 where status='200' and mime!='warc/revisit' group by digest""")
    c.commit()
    print(len(rows), "captures;", c.execute("select count(*) from obj").fetchone()[0], "distinct copies")


lock = threading.Lock()


def fetch_one(row):
    digest, ts, original = row
    path = os.path.join(OBJ, digest)
    try:
        r = get(f"https://web.archive.org/web/{ts}id_/{original}")
        loc = r.headers.get("location", "")
        if r.status_code in (301, 302) and loc.startswith("https://web.archive.org/web/") and "id_/" in loc:
            r = get(loc)  # the Wayback Machine points to the same copy under another capture time
        if r.status_code != 200:
            state, note, size = "bad", f"HTTP {r.status_code} {r.headers.get('location','')}", 0
        else:
            body = r.content
            with open(path + ".tmp", "wb") as f:
                f.write(body)
            os.replace(path + ".tmp", path)
            size = len(body)
            state, note = "ok", ""
            if size == 1048576:
                state, note = "truncated", "exactly 1 MiB (Common Crawl upload cut-off)"
    except Exception as e:  # noqa: BLE001
        state, note, size = "error", str(e)[:200], 0
    with lock:
        c = db()
        c.execute("update obj set state=?, note=?, size=? where digest=?", (state, note, size, digest))
        c.commit()
        c.close()
    return state


def cmd_fetch(workers=4):
    os.makedirs(OBJ, exist_ok=True)
    c = db()
    todo = c.execute("select digest,ts,original from obj where state in ('todo','error') order by mime='text/html' desc, ts").fetchall()
    c.close()
    print(len(todo), "to fetch", flush=True)
    n = 0
    with ThreadPoolExecutor(workers) as ex:
        for st in ex.map(fetch_one, todo):
            n += 1
            if n % 100 == 0:
                print(n, st, time.strftime("%H:%M:%S"), flush=True)
    cmd_status()


def cmd_redirects(workers=4):
    """Where each saved redirect pointed (the Wayback Machine replays it with the target address)."""
    import re
    c = db()
    c.execute("create table if not exists redir(urlkey text, ts text, original text, target text, primary key(urlkey, ts, original))")
    todo = c.execute("""select urlkey, ts, original from cap where status in ('301','302','303','307','308')
                        and (urlkey, ts, original) not in (select urlkey, ts, original from redir)""").fetchall()
    c.close()
    print(len(todo), "redirects to read", flush=True)

    def one(row):
        uk, ts, orig = row
        try:
            r = get(f"https://web.archive.org/web/{ts}id_/{orig}")
            loc = r.headers.get("location", "")
            m = re.search(r"/web/\d+[a-z_]*/(.+)$", loc)
            target = m.group(1) if m else ("" if r.status_code != 200 else "(no redirect in copy)")
        except Exception as e:  # noqa: BLE001
            target = ""
        with lock:
            c2 = db()
            c2.execute("insert or replace into redir values(?,?,?,?)", (uk, ts, orig, target))
            c2.commit()
            c2.close()

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(one, todo))
    c = db()
    print(c.execute("select count(*), sum(target!='') from redir").fetchone())


def cmd_status():
    c = db()
    for row in c.execute("select state,count(*),sum(size) from obj group by state"):
        print(*row)


if __name__ == "__main__":
    {"cdx": cmd_cdx, "fetch": cmd_fetch, "redirects": cmd_redirects, "status": cmd_status}[sys.argv[1]]()
