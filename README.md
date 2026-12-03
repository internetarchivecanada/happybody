# The Happy Body, Rebuilt

A static, read-only rebuild of **thehappybody.com** made only from copies in the
[Wayback Machine](https://web.archive.org/web/*/thehappybody.com*), with every saved version of
every page, so you can see how the site changed from 2004 to today.

Live: https://wayback-labs.sf.archive.org/happybody/

## What it does

- `tools/fetch.py` lists every capture of the domain (CDX) and downloads each distinct copy once,
  raw (`id_`), into `data/obj/<digest>`.
- `tools/links.py` reads every saved page and stylesheet for the addresses they linked to or showed,
  looks each one up in the Wayback Machine, and asks the live web for those with no good capture
  (one request per 10 s to thehappybody.com, as its robots.txt asks). `report` writes
  `data/report/not-archived-not-live.csv` and `all-addresses.csv`.
- `tools/build.py` writes `public/`:
  - `site/<page>/<timestamp>.html` – every version of every page, with links and images pointing
    to the copy saved closest in time, and a bar on top to step to the version before or after;
  - `site/<page>/history.html` – every version with what changed in its words;
  - `site/<page>/compare.html` – any two versions side by side;
  - `years.html`, `changes.html`, `pages.html`, `missing.html`, `about.html`.
  Copies whose only difference is per-visit noise (session ids, nonces, `?ver=` cache-busters,
  inline script settings) count as one version.
- `tools/shots.py` makes the home-page screenshots in `templates/shots/` (needs Chrome).

## Run

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python tools/fetch.py cdx && .venv/bin/python tools/fetch.py fetch
.venv/bin/python tools/links.py extract && .venv/bin/python tools/links.py wayback
.venv/bin/python tools/links.py live && .venv/bin/python tools/links.py report
.venv/bin/python tools/build.py
```

On the studio this is a static tile: `/opt/services/happybody` is a checkout of this repo;
`data/` and `public/` are data kept there, never committed. Use `tools/studio.sh build` after a deploy.
