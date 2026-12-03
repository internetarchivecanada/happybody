"""Screenshots of the home page through the years, into templates/shots/ (kept in the repo).

  python tools/shots.py /path/to/public http://localhost:8813/     # public/ served over HTTP; needs Chrome + ImageMagick

For each year, picks the home-page version whose stylesheets and images were all saved
(years with no such version are left out), screenshots it over HTTP, then keeps one shot
per distinct look and records the dates that look covers in templates/shots/shots.json.
"""
import json, os, re, shutil, subprocess, sys, tempfile
import requests

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "templates", "shots")
CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
MAGICK = shutil.which("magick") or "/opt/homebrew/bin/magick"
SITE_REMOTE = re.compile(r"https://web\.archive\.org/web/\d+\w*/https?://(www\.)?thehappybody\.com", re.I)
remote_ok = {}


def resolves(src, d):
    if src.startswith("../../a/"):
        return os.path.exists(os.path.join(d, src))
    if SITE_REMOTE.match(src):  # a file of the site the rebuild could not find: ask the Wayback Machine
        if src not in remote_ok:
            try:
                r = requests.head(src, allow_redirects=True, timeout=30)
                remote_ok[src] = r.status_code == 200
            except requests.RequestException:
                remote_ok[src] = False
        return remote_ok[src]
    return True  # other sites' files (fonts, players) are not the page's own look


def completeness(path, d):
    h = open(path, encoding="utf-8", errors="replace").read()
    css = re.findall(r'<link[^>]+rel="stylesheet"[^>]*href="([^"]+)"|<link[^>]+href="([^"]+)"[^>]*rel="stylesheet"', h)
    css = [a or b for a, b in css]
    imgs = re.findall(r'<img[^>]+src="([^"]+)"', h)[:15]
    c_ok = sum(resolves(s, d) for s in css)
    i_ok = sum(resolves(s, d) for s in imgs)
    return (c_ok == len(css), i_ok / len(imgs) if imgs else 1.0)


def shoot(url, dst):
    with tempfile.TemporaryDirectory() as tmp:
        png = os.path.join(tmp, "s.png")
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={tmp}/p",
                        "--window-size=1280,960", "--virtual-time-budget=25000", f"--screenshot={png}", url],
                       check=True, capture_output=True, timeout=180)
        subprocess.run([MAGICK, png, "-resize", "640x480!", "-quality", "75", dst], check=True)


def signature(jpg):
    out = subprocess.run([MAGICK, jpg, "-resize", "32x24!", "-colorspace", "gray", "-depth", "8", "gray:-"],
                         check=True, capture_output=True).stdout
    return list(out)


def main(pub, base):
    d = os.path.join(pub, "site", "home")
    vers = sorted(f[:14] for f in os.listdir(d) if f[:14].isdigit())
    best = {}
    for ts in vers:
        css_ok, img_share = completeness(os.path.join(d, ts + ".html"), d)
        if not css_ok or img_share < 0.9:
            continue
        y = ts[:4]
        score = (img_share, -abs(int(ts[4:8]) - 701))
        if y not in best or score > best[y][0]:
            best[y] = (score, ts)
    print("years with a complete home page:", " ".join(sorted(best)))
    tmpdir = tempfile.mkdtemp()
    shots = []
    for y in sorted(best):
        ts = best[y][1]
        jpg = os.path.join(tmpdir, ts + ".jpg")
        shoot(f"{base.rstrip('/')}/site/home/{ts}.html#hbx-shot", jpg)
        sig = signature(jpg)
        if shots:
            diff = sum(abs(a - b) for a, b in zip(sig, shots[-1]["sig"])) / len(sig)
            if diff < 6:  # same look as the shot before: extend its date range
                shots[-1]["until"] = ts
                print(y, ts, f"same look (diff {diff:.1f})")
                continue
        shots.append({"ts": ts, "until": ts, "sig": sig, "jpg": jpg})
        print(y, ts, "new look")
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    for s in shots:
        shutil.copyfile(s["jpg"], os.path.join(OUT, s["ts"] + ".jpg"))
    with open(os.path.join(OUT, "shots.json"), "w") as f:
        json.dump([{"ts": s["ts"], "until": s["until"]} for s in shots], f, indent=1)
    print(len(shots), "looks")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
