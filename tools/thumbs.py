"""Small pictures of page versions, into data/thumbs/<page>/<timestamp>.jpg (used by build.py).

  python tools/thumbs.py /path/to/public http://localhost:8813/ [workers]

Takes the newest version of every page and every version whose words changed. Needs Chrome
and ImageMagick, and public/ served over HTTP. Skips pictures already made.
"""
import os, re, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA = os.environ.get("HB_DATA", os.path.join(ROOT, "data"))
CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
MAGICK = shutil.which("magick") or "/opt/homebrew/bin/magick"


def wanted(pub):
    out = []
    site = os.path.join(pub, "site")
    for slug in sorted(os.listdir(site)):
        h = os.path.join(site, slug, "history.html")
        if not os.path.exists(h):
            continue
        text = open(h, encoding="utf-8").read()
        vers = re.findall(r'<li id="v(\d{14})" class="(words|code-only)"', text)
        newest = max(t for t, _ in vers)
        out.append((0, slug, newest))
        out += [(1, slug, ts) for ts, cls in vers if cls == "words" and ts != newest]
    return [(slug, ts) for _, slug, ts in sorted(out)]  # newest copy of every page first


def one(base, slug, ts):
    dst = os.path.join(DATA, "thumbs", slug, ts + ".jpg")
    if os.path.exists(dst):
        return "had"
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        png = os.path.join(tmp, "s.png")
        try:
            subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={tmp}/p",
                            "--window-size=1280,960", "--virtual-time-budget=12000", f"--screenshot={png}",
                            f"{base.rstrip('/')}/site/{slug}/{ts}.html#hbx-shot"], check=True, capture_output=True, timeout=120)
            subprocess.run([MAGICK, png, "-resize", "320x240!", "-quality", "70", "-strip", dst], check=True)
            return "made"
        except (subprocess.SubprocessError, OSError):
            return "failed"


def main(pub, base, workers=4):
    todo = wanted(pub)
    print(len(todo), "pictures wanted", flush=True)
    done = 0
    with ThreadPoolExecutor(int(workers)) as ex:
        for r in ex.map(lambda x: one(base, *x), todo):
            done += 1
            if done % 100 == 0:
                print(done, r, flush=True)
    print("done")


if __name__ == "__main__":
    main(*sys.argv[1:])
