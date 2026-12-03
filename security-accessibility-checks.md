# Security and accessibility checks

**Status: passing.** All three checks passed on 2026-12-02 at commit `a3a063ea96`. Nothing is open. Advisory items below are optional.

> The checkout's only uncommitted files were the checker's own working files (`.checks/`, `.review/`); the code checked is commit `a3a063ea96`.

| | |
|---|---|
| Explorer | https://github.com/internetarchivecanada/happybody |
| Commit | `a3a063ea96` on `explorer-checks` |
| Date | 2026-12-02 |
| Pages checked | `./`, `years.html`, `changes.html`, `pages.html`, `sitemap.html`, `moved.html`, `missing.html`, `search.html?q=posture`, `about.html`, `site/home/history.html`, `site/mentors/history.html` |
| Served from | https://wayback-labs.sf.archive.org/happybody/ |
| Live site (headers) | https://wayback-labs.sf.archive.org/happybody/ |
| Standard | WCAG 2.2 Level AA |
| Security references | OWASP Top 10:2025 and ASVS 5.0.0 |
| Tools | axe-core 4.14.1, html5lib, ruff, bandit, pip-audit, headless Chromium |
| Reviewed by | Claude (claude-opus-5-5) via the explorer-checks skill |
| Skill version | 2026.11.30.1 |

## Scope

The checks cover the explorer's own pages (listed above, built by `tools/build.py` and `tools/pages_static.py`), the bar the rebuild adds to every archived copy, and the compare page's own controls (the last two by hand). They do not cover the 2,869 archived copies themselves: those are thehappybody.com's original HTML as the Wayback Machine saved it, reproduced on purpose, and many fail WCAG (old menus, low contrast, fixed-width layouts). What the rebuild changes in them is checked: the added bar, the removal of trackers, embedded videos replaced by links, and a content security policy that keeps a reader's browser from contacting the live site or third parties.

## Summary

| Check | Result | Must fix | Needs review | Advisory |
|---|---|---:|---:|---:|
| Code validity | Pass | 0 | 0 | 16 |
| Code security | Pass | 0 | 0 | 21 |
| Accessibility (WCAG 2.2 AA) | Pass | 0 | 0 | 0 |

## Standards met

Checked December 2, 2026 at commit `a3a063ea96`, on the pages listed above:

- **WCAG 2.2 Level AA**: every Level A and AA success criterion, by automated tests and a manual review of each criterion (checklists under each check below).
- **WCAG 2.1 Level AA** and **WCAG 2.0 Level AA**, which WCAG 2.2 includes. 4.1.1 Parsing, dropped from 2.2 but still in 2.0 and 2.1, is covered by the code validity check (no HTML parse errors, no duplicate ids).
- These are the web content requirements of **Section 508** (US federal; WCAG 2.0 AA) and **EN 301 549** clause 9 (WCAG 2.1 AA).
- Security was checked against the OWASP Top 10:2025 risks and ASVS 5.0.0 chapters that apply to an explorer; each finding and checklist item names its category. That is not an ASVS verification at any level.

## What a pass means

Each check combines automated tools with a review of the code and pages against a written checklist. A pass means neither found anything open on the date and commit above. The standards are met as far as those checks can establish: it is a self-assessment, not third-party certification. Automated testing finds a minority of accessibility barriers. Testing with people who use assistive technology is still worth doing, and a change to the explorer needs a re-run.

## Code validity

No open items.

## Code security

No open items.

<details><summary>Manual checklist (10 pass, 0 fail, 11 n/a)</summary>

| Item | Result | Note |
|---|---|---|
| No secrets | pass | No credentials anywhere in the repository; the scanner found none. The tools use public Wayback Machine endpoints only. |
| Untrusted data is escaped | pass | Every page is generated in Python; all harvested values (titles, addresses, dates, live-check results, CSV fields) pass through esc() (html.escape, quote=True) in tools/build.py and tools/pages_static.py. Client JS writes only textContent (bar.js, compare.js status/notice) and Option text; Pagefind  |
| URLs from data are safe | pass | Links built from data are https://web.archive.org/web/<ts>/<url> (fixed prefix), relative ../<slug>/<ts>.html paths, or http(s) addresses that came from saved copies and were parsed by abs_url(), which drops every scheme but http and https. Video links use only http(s) URLs (checked before use). |
| Harvested data is validated | pass | fetch.py stores only CDX rows; html_ok() rejects redirect stubs; key() normalises addresses and abs_url() rejects non-http(s); timestamps come from the CDX and are used as 14-digit file names; obj files are named by Wayback digest. Truncated (exactly 1 MiB) copies are flagged. |
| Third-party code is pinned | pass | No CDN scripts on the explorer's own pages. Pagefind's UI is generated from the pinned pagefind[bin]==1.6.0 and served from the site. Scripts inside archived copies are the original site's, served from the rebuild or the Wayback Machine. |
| No mixed content | pass | Explorer pages load only same-origin files over https. Archived copies are limited by a Content-Security-Policy to 'self', web.archive.org and web-static.archive.org (https). |
| Dependencies are pinned and maintained | pass | requirements.txt pins exact versions (requests 2.34.2, beautifulsoup4 4.15.0, lxml 6.2.1, pagefind 1.6.0). Python 3.13 (Mac) / Homebrew python3 on the studio, both supported. |
| Dependencies have no known vulnerabilities | pass | pip-audit on the pinned requirements: no findings. No package.json. No vendored front-end libraries in the repository. |
| Third parties a visitor's browser contacts | pass | Explorer pages contact only apollo.archive.org, the Wayback Labs studio's visitor counter that the studio's web server adds to every tile (not part of this repository). Archived copies are held to the rebuild, web.archive.org and that counter by a Content-Security-Policy meta tag (tools/build.py CSP |
| What Pages publishes | n/a | Not served from GitHub Pages; the studio serves public/, which is built on the studio and holds only generated pages, copies and the two report CSVs. |
| Server input is validated | n/a | Static site: Caddy serves files; no server code takes input. |
| Response headers reflect no CR or LF | n/a | No server code sets headers. |
| Configuration is safe to serve | n/a | No app server. The Caddy snippet serves public/ only, with a real 404 page. |
| Errors are handled and do not leak | n/a | No server code. Search runs in the browser (Pagefind); a query cannot reach a server. |
| Commands built from data | pass | tools/shots.py and tools/thumbs.py run Chrome and ImageMagick with argument lists (no shell); the only variable parts are file paths built from 14-digit timestamps and slugs made of [a-z0-9-], and a local base URL given by the operator. |
| Who can write | n/a | No contributions, uploads or write routes. Forms in archived copies are disabled (action '#', submit blocked). |
| Fetches of submitted URLs | n/a | Nothing is fetched on a visitor's behalf; the build fetches only web.archive.org and, for the live check, addresses found in the site's own saved pages, offline. |
| Scope of writes | n/a | No uploads. |
| Limits | n/a | No queue anyone can feed. |
| Model output is untrusted | n/a | No AI components. |
| Models are pinned | n/a | No AI components. |

</details>

<details><summary>Cleared on review (2)</summary>

| Id | Item | Where | Why cleared |
|---|---|---|---|
| `S-c6d88f` | String rendered as markup or code (html) | `templates/bar.js:30` | templates/bar.js:30 only matches the link's own href against /^\.\.\/([^/]+)\/(\d{14})\.html(#.*)?$/ and then sets location.href to '../' + slug + '/' + 14-digit timestamp + '.html?at=' + 8 digits + the original fragment. The result always starts with '../', so no scheme such as javascript: can reac |
| `S-7ead79` | Possible SQL injection vector through string-based query construction. | `tools/links.py:252` | tools/links.py:252 interpolates only ','.join(cols), where cols is the fixed list literal on lines 250-251; no data reaches the SQL text. It is an offline build tool, not a server. |

</details>

## Accessibility (WCAG 2.2 AA)

No open items.

<details><summary>Manual checklist (40 pass, 0 fail, 13 n/a)</summary>

| Item | Result | Note |
|---|---|---|
| 1.1.1 Non-text content | pass | Front-page screenshots: hero has alt 'The home page as saved <date>'; the looks grid uses alt='' inside links whose text gives the years, period and date. Thumbnails in history and All pages are alt='' beside the linked heading/title. The month chart has a visually hidden text per bar; the period ba |
| 1.3.1 Info and relationships | pass | Real headings (h1, h2; history version headings are h2 after round 3), lists for lists, tables with th scope=col. The compare view's mode choice is a fieldset with a legend. |
| 1.3.2 Meaningful sequence | pass | DOM order matches reading order; grids only wrap. |
| 1.4.1 Use of color | pass | Timeline dots differ by fill as well as colour (hollow = code only, filled = words changed, larger = current) and carry titles; the same information is in text on each history page. Period bands carry text labels and a legend. |
| 1.4.11 Non-text contrast | pass | Inputs have #ddd8cb borders on white plus labels; focus ring is #f2c14e 3px on the page background and on the dark bar (#1d3a2a), above 3:1; chart bars #1d5c3a on #fbfaf6. |
| 1.4.4 Resize text / 1.4.12 Text spacing | pass | At 200% zoom the explorer pages reflow without clipping; text uses relative sizes. |
| 1.4.10 Reflow | pass | Fixed in round 1; the automated 320 px check passes on every explorer page. Tables sit in a scroll container. |
| 1.4.3 Contrast (minimum) | pass | axe passes; the two undetermined items (search highlights) measured at about 9.5:1. |
| 2.4.4 Link purpose | pass | Repeated links ('compare with the version before', 'open in the Wayback Machine', 'history') sit in a list item or table row that names the version or page. |
| 2.4.6 Headings and labels | pass | Headings describe their sections; inputs are labelled (Filter, Year, Earlier/Later, Search). |
| 3.1.1 Language of page | pass | lang=en on every explorer page. Archived copies keep the original site's markup. |
| 2.1.1 Keyboard | pass | All controls are links, buttons, inputs, selects or a range input. The bar's dot timeline is a mouse shortcut (tabindex -1, aria-hidden); the same versions are reachable by the previous/next links, the year menu and the history page. |
| 2.1.2 No keyboard trap | pass | Focus leaves the compare frames with Tab/Shift+Tab. |
| 2.4.1 Bypass blocks | pass | Skip link and main/nav landmarks on every explorer page; the bar on archived copies is a labelled region. |
| 2.4.3 Focus order | pass | Tab order follows reading order; filters update in place without moving focus. |
| 2.4.7 Focus visible | pass | Gold 3px outline on links, inputs, selects and buttons; the compare area gets a gold outline while focus is inside a frame (round 1). |
| 2.4.11 Focus not obscured | pass | No sticky header or footer. |
| 2.5.8 Target size | pass | Bar controls at least 24px tall (round 1); explorer buttons and inputs are larger; inline links in text are exempt. |
| 1.4.13 Content on hover or focus | pass | Only native title tooltips (browser-controlled). |
| 2.2.2 Pause, stop, hide | pass | The explorer adds no moving content. Archived copies' own sliders are original content. |
| 3.2.2 On input | pass | Round 3: the bar's year menu waits for a Go button. Other selects filter or change the compare frames in place, without navigating or moving focus. |
| 3.3.2 Labels or instructions | pass | Every input has a visible label; the search page's box gained one in round 3 and the front-page box in round 2. |
| 4.1.2 Name, role, value | pass | The bar's More button exposes aria-expanded; native controls elsewhere. |
| 4.1.3 Status messages | pass | Filter counts (All pages, Changes, history) since round 2, and the search result count since round 3, are announced through role=status elements. |
| 1.2.2 Captions | n/a | The explorer plays no media; archived video embeds are replaced with links. |
| 1.2.1 Audio-only and video-only | n/a | No media played. |
| 1.2.3 / 1.2.5 Audio description | n/a | No media played. |
| 1.2.4 Captions (live) | n/a | No live media. |
| 1.4.2 Audio control | n/a | Nothing plays sound. |
| 1.3.3 Sensory characteristics | pass | Instructions name things by label ('Year', 'Compare two versions'), not shape or colour alone; colour descriptions of the dots are paired with 'hollow'/'filled'. |
| 1.3.4 Orientation | pass | Works in both orientations. |
| 1.3.5 Identify input purpose | n/a | No fields ask for personal details. |
| 1.4.5 Images of text | pass | Explorer text is text; screenshots are of archived pages (images of past pages are the content). |
| 2.1.4 Character key shortcuts | n/a | No key shortcuts. |
| 2.2.1 Timing adjustable | n/a | No time limits. |
| 2.3.1 Three flashes or below threshold | pass | Nothing flashes. |
| 2.4.2 Page titled | pass | Each page has a descriptive title (e.g. 'History: <page title>', 'Compare: <page title>'). |
| 2.4.5 Multiple ways | pass | Navigation, search, all-pages list, site map, by-year and changes lists. |
| 2.5.1 Pointer gestures | pass | The swipe compare uses a range input (single pointer or keyboard). |
| 2.5.2 Pointer cancellation | pass | Native controls act on release. |
| 2.5.3 Label in name | pass | Accessible names start with the visible text. |
| 2.5.4 Motion actuation | n/a | No motion input. |
| 2.5.7 Dragging movements | pass | The swipe slider also works by clicking the track and with arrow keys. |
| 3.1.2 Language of parts | n/a | Explorer text is English; archived copies are the original site. |
| 3.2.1 On focus | pass | Focus changes nothing by itself. |
| 3.2.3 Consistent navigation | pass | The same header navigation in the same order on every explorer page; the same bar on every archived copy. |
| 3.2.4 Consistent identification | pass | Same names for the same functions across pages. |
| 3.2.6 Consistent help | pass | About is in the same place in the header on every page. |
| 3.3.1 Error identification | pass | An empty search or filter shows a text count ('0 pages shown'); missing addresses get a 404 page that says so. |
| 3.3.3 Error suggestion | pass | The 404 page points to All pages, Search and the start. |
| 3.3.4 Error prevention (legal, financial, data) | n/a | No submissions. |
| 3.3.7 Redundant entry | n/a | No multi-step input. |
| 3.3.8 Accessible authentication (minimum) | n/a | No sign-in. |

</details>

<details><summary>Cleared on review (2)</summary>

| Id | Item | Where | Why cleared |
|---|---|---|---|
| `A-55f690` | Elements must meet minimum color contrast ratio thresholds | `/happybody/search.html color-contrast` | axe could not read the background because of a pseudo-element. Measured in the browser on the live page: search highlights are rgb(28,33,30) on rgb(242,193,78), about 9.5:1 (templates/style.css '#search mark'). |
| `A-672143` | Elements must meet minimum color contrast ratio thresholds (dark mode) | `/happybody/search.html color-contrast (dark mode)` | Dark mode uses the same fixed '#search mark' colours as light mode (rgb(28,33,30) on rgb(242,193,78), about 9.5:1), measured on the live page. |

</details>

## Advisory (37)

Optional. These items never block a pass.

| Id | Check | Item | Where | Reference | Suggestion |
|---|---|---|---|---|---|
| `V-145612` | validity | Multiple imports on one line | `tools/build.py:15` |  | Split imports |
| `V-aca44c` | validity | `csv` imported but unused | `tools/build.py:15` |  | Remove unused import |
| `V-1eb294` | validity | Module level import not at top of file | `tools/build.py:22` |  | See https://docs.astral.sh/ruff/rules/ for this rule. |
| `V-02a316` | validity | Do not assign a `lambda` expression, use a `def` | `tools/build.py:425` |  | Rewrite `pos` as a `def` |
| `V-098f68` | validity | f-string without any placeholders | `tools/build.py:736` |  | Remove extraneous `f` prefix |
| `V-845f8a` | validity | Multiple imports on one line | `tools/common.py:2` |  | Split imports |
| `V-70cb9e` | validity | Multiple imports on one line | `tools/fetch.py:11` |  | Split imports |
| `V-88aa68` | validity | `json` imported but unused | `tools/fetch.py:11` |  | Remove unused import: `json` |
| `V-1e2a27` | validity | Local variable `e` is assigned to but never used | `tools/fetch.py:41` |  | Remove assignment to unused variable `e` |
| `V-9e0ca6` | validity | Local variable `e` is assigned to but never used | `tools/fetch.py:126` |  | Remove assignment to unused variable `e` |
| `V-a9b96c` | validity | Multiple imports on one line | `tools/links.py:8` |  | Split imports |
| `V-f5f6a6` | validity | Module level import not at top of file | `tools/links.py:16` |  | See https://docs.astral.sh/ruff/rules/ for this rule. |
| `V-42ffc3` | validity | `common.EMBED_TAGS` imported but unused | `tools/links.py:16` |  | Remove unused import: `common.EMBED_TAGS` |
| `V-155890` | validity | Multiple imports on one line | `tools/pages_static.py:2` |  | Split imports |
| `V-14e4a9` | validity | Multiple imports on one line | `tools/shots.py:9` |  | Split imports |
| `V-cd6bf0` | validity | Multiple imports on one line | `tools/thumbs.py:8` |  | Split imports |
| `S-c42aee` | security | Try, Except, Pass detected. | `tools/build.py:215` |  | See https://bandit.readthedocs.io/en/1.9.4/plugins/b110_try_except_pass.html. If the flagged input can never come from outside (say why in the review), clear it. |
| `S-d66da7` | security | Try, Except, Pass detected. | `tools/links.py:140` |  | See https://bandit.readthedocs.io/en/1.9.4/plugins/b110_try_except_pass.html. If the flagged input can never come from outside (say why in the review), clear it. |
| `S-62e9a6` | security | Consider possible security implications associated with the subprocess module. | `tools/shots.py:9` |  | See https://bandit.readthedocs.io/en/1.9.4/blacklists/blacklist_imports.html#b404-import-subprocess. If the flagged input can never come from outside (say why in the review), clear it. |
| `S-f9905c` | security | subprocess call - check for execution of untrusted input. | `tools/shots.py:47` | A05:2025 · ASVS V1 | See https://bandit.readthedocs.io/en/1.9.4/plugins/b603_subprocess_without_shell_equals_true.html. If the flagged input can never come from outside (say why in the review), clear it. |
| `S-099c28` | security | subprocess call - check for execution of untrusted input. | `tools/shots.py:50` | A05:2025 · ASVS V1 | See https://bandit.readthedocs.io/en/1.9.4/plugins/b603_subprocess_without_shell_equals_true.html. If the flagged input can never come from outside (say why in the review), clear it. |
| `S-f509a7` | security | subprocess call - check for execution of untrusted input. | `tools/shots.py:54` | A05:2025 · ASVS V1 | See https://bandit.readthedocs.io/en/1.9.4/plugins/b603_subprocess_without_shell_equals_true.html. If the flagged input can never come from outside (say why in the review), clear it. |
| `S-f5c88d` | security | Consider possible security implications associated with the subprocess module. | `tools/thumbs.py:8` |  | See https://bandit.readthedocs.io/en/1.9.4/blacklists/blacklist_imports.html#b404-import-subprocess. If the flagged input can never come from outside (say why in the review), clear it. |
| `S-eec199` | security | subprocess call - check for execution of untrusted input. | `tools/thumbs.py:40` | A05:2025 · ASVS V1 | See https://bandit.readthedocs.io/en/1.9.4/plugins/b603_subprocess_without_shell_equals_true.html. If the flagged input can never come from outside (say why in the review), clear it. |
| `S-e83336` | security | subprocess call - check for execution of untrusted input. | `tools/thumbs.py:43` | A05:2025 · ASVS V1 | See https://bandit.readthedocs.io/en/1.9.4/plugins/b603_subprocess_without_shell_equals_true.html. If the flagged input can never come from outside (say why in the review), clear it. |
| `S-29eedc` | security | No content-security-policy header | `https://wayback-labs.sf.archive.org/happybody/` | A02:2025 · ASVS V3 | Set it; it limits the damage of any XSS that gets through; a <meta http-equiv> CSP works on static hosts. |
| `S-ba2477` | security | Page contacts a third party: apollo.archive.org | `/happybody/` | ASVS V3 | Every visitor's IP address and the page they are on go to this host. Serve the file from the explorer itself (fonts and libraries can be vendored), or keep it and say so in the review. |
| `S-bb7db7` | security | Page contacts a third party: apollo.archive.org | `/happybody/years.html` | ASVS V3 | Every visitor's IP address and the page they are on go to this host. Serve the file from the explorer itself (fonts and libraries can be vendored), or keep it and say so in the review. |
| `S-6a89bb` | security | Page contacts a third party: apollo.archive.org | `/happybody/changes.html` | ASVS V3 | Every visitor's IP address and the page they are on go to this host. Serve the file from the explorer itself (fonts and libraries can be vendored), or keep it and say so in the review. |
| `S-c0b896` | security | Page contacts a third party: apollo.archive.org | `/happybody/pages.html` | ASVS V3 | Every visitor's IP address and the page they are on go to this host. Serve the file from the explorer itself (fonts and libraries can be vendored), or keep it and say so in the review. |
| `S-39ae5d` | security | Page contacts a third party: apollo.archive.org | `/happybody/sitemap.html` | ASVS V3 | Every visitor's IP address and the page they are on go to this host. Serve the file from the explorer itself (fonts and libraries can be vendored), or keep it and say so in the review. |
| `S-c3afcd` | security | Page contacts a third party: apollo.archive.org | `/happybody/moved.html` | ASVS V3 | Every visitor's IP address and the page they are on go to this host. Serve the file from the explorer itself (fonts and libraries can be vendored), or keep it and say so in the review. |
| `S-36454b` | security | Page contacts a third party: apollo.archive.org | `/happybody/missing.html` | ASVS V3 | Every visitor's IP address and the page they are on go to this host. Serve the file from the explorer itself (fonts and libraries can be vendored), or keep it and say so in the review. |
| `S-e03b0d` | security | Page contacts a third party: apollo.archive.org | `/happybody/search.html` | ASVS V3 | Every visitor's IP address and the page they are on go to this host. Serve the file from the explorer itself (fonts and libraries can be vendored), or keep it and say so in the review. |
| `S-deaf27` | security | Page contacts a third party: apollo.archive.org | `/happybody/about.html` | ASVS V3 | Every visitor's IP address and the page they are on go to this host. Serve the file from the explorer itself (fonts and libraries can be vendored), or keep it and say so in the review. |
| `S-a1ea82` | security | Page contacts a third party: apollo.archive.org | `/happybody/site/home/history.html` | ASVS V3 | Every visitor's IP address and the page they are on go to this host. Serve the file from the explorer itself (fonts and libraries can be vendored), or keep it and say so in the review. |
| `S-89e2c8` | security | Page contacts a third party: apollo.archive.org | `/happybody/site/mentors/history.html` | ASVS V3 | Every visitor's IP address and the page they are on go to this host. Serve the file from the explorer itself (fonts and libraries can be vendored), or keep it and say so in the review. |

<!-- explorer-checks:state {"passing": true, "date": "2026-12-02", "commit": "a3a063ea9698e8afc2766c677c419c9d14eacda8", "open": [], "titles": {}} -->
