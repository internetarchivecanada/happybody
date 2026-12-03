"""Screenshots of the home page, one per year, into templates/shots/ (kept in the repo).

  python tools/shots.py /path/to/public      # needs Google Chrome
"""
import os, subprocess, sys, tempfile
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


def main(pub):
    d = os.path.join(pub, "site", "home")
    vers = sorted(f[:14] for f in os.listdir(d) if f[:14].isdigit())
    by_year = {}
    for ts in vers:  # the version closest to July 1 of each year
        y = ts[:4]
        if y not in by_year or abs(int(ts[4:8]) - 701) < abs(int(by_year[y][4:8]) - 701):
            by_year[y] = ts
    out = os.path.join(ROOT, "templates", "shots")
    os.makedirs(out, exist_ok=True)
    for y, ts in sorted(by_year.items()):
        dst = os.path.join(out, ts + ".jpg")
        if os.path.exists(dst):
            continue
        with tempfile.TemporaryDirectory() as tmp:
            png = os.path.join(tmp, "s.png")
            subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                            f"--user-data-dir={tmp}/p", "--window-size=1280,960",
                            "--virtual-time-budget=15000", f"--screenshot={png}",
                            "file://" + os.path.join(d, ts + ".html") + "#hbx-shot"],
                           check=True, capture_output=True, timeout=120)
            subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "70", "-z", "480", "640", png,
                            "--out", dst], check=True, capture_output=True)
        print(y, ts)


if __name__ == "__main__":
    main(sys.argv[1])
