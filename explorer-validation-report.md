# Explorer validation report: The Happy Body, Rebuilt

| | |
|---|---|
| Explorer | The Happy Body, Rebuilt |
| Live | https://wayback-labs.sf.archive.org/happybody/ |
| Repository | https://github.com/internetarchivecanada/happybody |
| Commit checked | `13f3f34f34` (re-run after PR #4 added the Claude notice, Labs footer, Internet Archive logo, accessibility statement and new About page) |
| Date | 2026-12-03 (first run 2026-12-02) |
| Checker | explorer-checks skill 2026.11.30.1 (axe-core 4.14.1, html5lib, ruff, bandit, pip-audit, headless Chromium) |
| Pages checked | front page, years, changes, pages, sitemap, moved, missing, search (`?q=posture`), about, two history pages, 404; by hand: the bar on archived copies and the compare page |

Full results: [security-accessibility-checks.md](security-accessibility-checks.md).

## Summary

| Category | Must fix now | Fixed during this run | Issues filed |
|---|---:|---:|---|
| Accessibility | 0 | 16 | none |
| Security | 0 | 3 | none |
| Code validity | 0 | 1 | none |
| Best practices: missing element | not checked (`/explorer-design-checker` was not run) | | |

All three checks pass. The fixes went out in three pull requests, all merged and deployed:
[#1](https://github.com/internetarchivecanada/happybody/pull/1),
[#2](https://github.com/internetarchivecanada/happybody/pull/2),
[#3](https://github.com/internetarchivecanada/happybody/pull/3).

## Findings (all fixed)

| What | Category | Where | Fixed in |
|---|---|---|---|
| Changes page scrolled sideways at 320 px (chart year labels) | Accessibility, WCAG 1.4.10 | `templates/style.css` | #1 |
| All pages table scrolled sideways at 320 px | Accessibility, WCAG 1.4.10 | `templates/style.css` | #1 |
| Site map columns too wide for 320 px | Accessibility, WCAG 1.4.10 | `templates/style.css` | #1 |
| About page: long link did not wrap | Accessibility, WCAG 1.4.10 | `templates/style.css` | #1 |
| Compare page menus too wide for 320 px | Accessibility, WCAG 1.4.10 | `templates/style.css` | #1 |
| Search box text black on dark background in dark mode | Accessibility, WCAG 1.4.3 | `templates/style.css` | #1 |
| Search highlights' colours not set (contrast undetermined) | Accessibility, WCAG 1.4.3 | `templates/style.css` | #1 |
| No visible focus around the compare frames | Accessibility, WCAG 2.4.7 | `templates/style.css` | #1 |
| Bar links and controls under 24 px with little spacing | Accessibility, WCAG 2.5.8 | `templates/bar.css` | #1 |
| Filter results (All pages, Changes, history) not announced | Accessibility, WCAG 4.1.3 | `tools/build.py` | #2 |
| History filter checkbox never shown | Accessibility, WCAG 2.1.1 | `tools/build.py` | #2 |
| Front-page search box had only placeholder text | Accessibility, WCAG 3.3.2 | `tools/pages_static.py` | #2 |
| Search result count not announced | Accessibility, WCAG 4.1.3 | `tools/pages_static.py` | #3 |
| Search page's search box had no visible label | Accessibility, WCAG 3.3.2 | `tools/pages_static.py` | #3 |
| Bar's year menu navigated when its value changed | Accessibility, WCAG 3.2.2 | `tools/build.py`, `templates/bar.js` | #3 |
| History headings skipped from h1 to h3 | Accessibility, WCAG 1.3.1 (advisory) | `tools/build.py` | #3 |
| Archived copies made readers' browsers contact the live site, YouTube/DoubleClick and an ActiveCampaign tracker | Security/privacy, OWASP A08:2025 · ASVS V3 | `tools/build.py` (content security policy, video links, tracker removal) | #2 |
| SHA-1 calls flagged as security use (they name files and compare versions) | Security, OWASP A04:2025 · ASVS V11 | `tools/build.py` | #1 |
| Dependencies without exact versions | Security, OWASP A03:2025 · ASVS V15 | `requirements.txt` | #3 |
| Tile cover source pointed to a screenshot no longer in the repo | Code validity | `tools/cover/cover.html` | #1 |

## Looked at, not failing

- **Code validity:** HTML of every explorer page parses; JSON loads; no console errors or failed requests on the explorer pages. Ruff's 16 advisories are style (several imports on one line, unused imports); none is an error.
- **Security:** every place harvested text becomes markup goes through `esc()` (Python `html.escape`); the browser scripts write only text. The bar's link handling can only produce links inside the rebuild. The one f-string SQL query uses a fixed column list. No secrets; pip-audit clean on the pinned requirements. The only third party an explorer page contacts is `apollo.archive.org`, the studio's visitor counter, which the studio's web server adds to every tile.
- **Accessibility:** axe-core finds no WCAG 2.0/2.1/2.2 A or AA violation on the pages checked, in light and dark mode; no sideways scrolling at 320 px; every WCAG 2.2 A and AA criterion reviewed by hand (see the full report).

## Not decided, for the owners

- Whether to add the page note (a dated accessibility statement) to the explorer's footer. It was not added.
- Ruff's style advisories in `tools/` could be tidied.

## Could not check

- The 2,869 archived copies' own HTML: it is thehappybody.com's original markup, reproduced on purpose, and many copies fail WCAG. Out of scope; what the rebuild adds to them (the bar, removal of trackers, video links, the content security policy) was checked.
- The studio host itself (Caddy configuration beyond the tile's snippet).
