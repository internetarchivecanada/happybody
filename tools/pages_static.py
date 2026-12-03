"""Front page, site map, moved addresses, search, Not archived and About."""
import csv, json, os, re, shutil
from collections import defaultdict
from build import PUB, ROOT, DATA, SITE, TITLE, WB, PERIODS, CLAUDE_NOTICE, A11Y_STATEMENT, esc, short_date, fmt_date, day, plural, key, is_site

SHOTS = os.path.join(ROOT, "templates", "shots")


def n(x):
    return f"{x:,}"


def live_words(st, final, checked):
    if not st:
        return "not checked yet"
    d = checked[:10] if checked else ""
    if st[:1] in "45":
        return f"answered HTTP {st} on {d}"
    if st[:1] == "3":
        return f"answered a redirect (HTTP {st}) on {d}"
    return f"{st} on {d}"


def period_bar(stats):
    """Bands for the home page's periods, drawn to scale between the first and last capture."""
    t0, t1 = stats["cap_first"], stats["cap_last"]
    span = day(t1) - day(t0)
    per = stats["periods"]
    segs = []
    for j, p in enumerate(per):
        start = t0 if j == 0 else p["ts"]
        end = per[j + 1]["ts"] if j + 1 < len(per) else t1
        w = 100 * (day(end) - day(start)) / span
        label = f'{PERIODS[p["p"]]}, {start[:4]}–{end[:4] if j + 1 < len(per) else "today"}'
        segs.append(f'<span class="p-{p["p"]}" style="width:{w:.2f}%" title="{esc(label)}">'
                    f'<span class="sr">{esc(label)}</span><span aria-hidden="true">{PERIODS[p["p"]] if w > 12 else ""}</span></span>')
    ticks = "".join(f'<span style="left:{100 * (day(f"{y}0101") - day(t0)) / span:.2f}%">{y}</span>'
                    for y in range(int(t0[:4]) + 1, int(t1[:4]) + 1) if y % 4 == 0)
    return f'<div class="pbar">{"".join(segs)}</div><div class="paxis" aria-hidden="true">{ticks}</div>'


def period_of(stats, ts):
    p = stats["periods"][0]["p"]
    for x in stats["periods"]:
        if x["ts"] <= ts:
            p = x["p"]
    return p


def write(site, info, stats, ycards, shell):
    # ------------------------------------------------------------------ front page
    shots = json.load(open(os.path.join(SHOTS, "shots.json"))) if os.path.exists(os.path.join(SHOTS, "shots.json")) else []
    os.makedirs(os.path.join(PUB, "shots"), exist_ok=True)
    looks = []
    for s in shots:
        ts, until = s["ts"], s["until"]
        f = ts + ".jpg"
        shutil.copyfile(os.path.join(SHOTS, f), os.path.join(PUB, "shots", f))
        p = period_of(stats, ts)
        yrs = ts[:4] if until[:4] == ts[:4] else f"{ts[:4]}–{until[:4]}"
        looks.append(f'<li><a href="site/home/{ts}.html?at={ts[:8]}"><img src="shots/{f}" alt="" loading="lazy" width="640" height="480">'
                     f'<span class="pt p-{p}"></span><span class="lb"><b>{yrs}</b>{PERIODS[p]} · saved {short_date(ts)}'
                     f'{"; same look in " + until[:4] if until[:4] != ts[:4] else ""}</span></a></li>')
    rep = os.path.join(DATA, "report", "not-archived-not-live.csv")
    lost = list(csv.DictReader(open(rep))) if os.path.exists(rep) else []
    allrep = os.path.join(DATA, "report", "all-addresses.csv")
    alln = sum(1 for _ in open(allrep)) - 1 if os.path.exists(allrep) else 0
    pf = os.path.join(DATA, "report", "pending.txt")
    pending = int(open(pf).read()) if os.path.exists(pf) else 0
    newest = shots[-1]["ts"] if shots else None
    legend = "".join(f'<li><i class="p-{p}"></i>{PERIODS[p]}</li>' for p in ("hand", "cfm", "wp"))
    body = f"""<section class="hero"><div><h1>{esc(TITLE)}</h1>
<p class="lede">{SITE} as the Wayback Machine saved it from {fmt_date(stats['cap_first'])} to {fmt_date(stats['cap_last'])}:
{n(stats['pages'])} pages in {n(stats['versions'])} different versions, rebuilt so you can browse it and travel through time.</p>
<form class="qs" action="search.html" role="search"><label class="qsl" for="q">Search every version of every page</label>
<input id="q" name="q" type="search" placeholder="a word or phrase"><button type="submit">Search</button></form>
<div class="btns"><a class="btn" href="site/home/index.html">Open the newest copy</a>
<a class="btn alt" href="years.html">Pick a year</a><a class="btn alt" href="changes.html">See what changed</a></div></div>
{f'<div class="frame"><img src="shots/{newest}.jpg" alt="The home page as saved {short_date(newest)}" width="640" height="480"><p class="cap">The home page, {short_date(newest)}</p></div>' if newest else ''}</section>
<ul class="stats"><li><b>{n(stats['captures'])}</b>captures in the Wayback Machine</li>
<li><b>{n(stats['pages'])}</b>pages with a good copy</li><li><b>{n(stats['versions'])}</b>page versions</li>
<li><b>{n(stats['word_changes'])}</b>changes in the words</li>
<li><b>{n(len(lost))}</b><a href="missing.html">addresses neither archived nor live</a>{' (check under way)' if pending else ''}</li></ul>
<h2>The home page over the years</h2>
<p>Three kinds of site, told apart by the home page’s own code: hand-built pages, pages served by <code>index.cfm</code>,
then WordPress. Each picture below is a different look, from a copy whose stylesheets and images were all saved;
copies from 2007 to 2009 are left out because their stylesheet and images were never saved.</p>
{period_bar(stats)}<ul class="plegend">{legend}</ul>
<ul class="looks">{''.join(looks)}</ul>
<h2>Ways in</h2>
<ul class="ways">
<li><a href="search.html"><b>Search</b><span>Every word of every version, narrowed by year.</span></a></li>
<li><a href="years.html"><b>Year by year</b><span>Open the site as it was in any year from {stats['years'][0]} on, and stay in that year as you click.</span></a></li>
<li><a href="changes.html"><b>What changed</b><span>Month by month, and every change in the words, newest first.</span></a></li>
<li><a href="sitemap.html"><b>Site map by period</b><span>The pages of each kind of site, grouped by section.</span></a></li>
<li><a href="moved.html"><b>Moved addresses</b><span>Old addresses the Wayback Machine saw sending visitors somewhere else.</span></a></li>
<li><a href="missing.html"><b>Not archived</b><span>Linked addresses with no copy in the Wayback Machine that are gone from the live web.</span></a></li>
</ul>"""
    with open(os.path.join(PUB, "index.html"), "w") as f:
        f.write(shell(TITLE, body, 0, f"{SITE} rebuilt from the Wayback Machine, with every version of every page."))

    # ------------------------------------------------------------------ site map by period
    groups = defaultdict(lambda: defaultdict(list))
    for k, x in info.items():
        path = k.split("/", 1)[1] if "/" in k else ""
        if x["period"] == "cfm":
            m = re.search(r"event=([a-z]+)", k)
            sec = "index.cfm?event=" + (m.group(1) if m else "") + "…" if m else (path.split("/")[0] or "home")
        else:
            sec = path.split("/")[0] or "home"
        groups[x["period"]][sec].append((x["title"], k, x))
    parts = []
    for p in ("hand", "cfm", "wp"):
        if p not in groups:
            continue
        allx = [x for sec in groups[p].values() for _, _, x in sec]
        first, last = min(x["first"] for x in allx), max(x["last"] for x in allx)
        secs = []
        for sec, items in sorted(groups[p].items(), key=lambda kv: (-len(kv[1]), kv[0])):
            lis = "".join(f'<li><a href="site/{x["slug"]}/index.html">{esc(t)}</a> <span class="yrs">{x["first"][:4]}'
                          f'{"–" + x["last"][:4] if x["last"][:4] != x["first"][:4] else ""} · '
                          f'<a href="site/{x["slug"]}/history.html">{plural(x["versions"], "version")}</a></span></li>'
                          for t, k, x in sorted(items, key=lambda i: i[0].lower()))
            secs.append(f'<h3>{esc(sec)} <span class="muted small">({len(items)})</span></h3><ul>{lis}</ul>')
        parts.append(f'<section><h2><i class="p-{p}" aria-hidden="true"></i>{PERIODS[p]}</h2>'
                     f'<p class="muted">{plural(len(allx), "page")}, saved between {short_date(first)} and {short_date(last)}.</p>'
                     f'{"".join(secs)}</section>')
    body = (f'<div class="smap"><h1>Site map by period</h1><p>The pages of {SITE}, grouped by the kind of address they have: '
            f'hand-built pages (addresses ending in <code>.html</code>), pages served by <code>index.cfm</code>, and WordPress '
            f'addresses. Within each, pages are grouped by the first part of their address. Each page opens at its newest version.</p>'
            f'{"".join(parts)}</div>')
    with open(os.path.join(PUB, "sitemap.html"), "w") as f:
        f.write(shell("Site map by period", body, 0, current="sitemap.html"))

    # ------------------------------------------------------------------ moved addresses
    skip = re.compile(r"/(wp-content|wp-json|wp-admin|wp-includes|xmlrpc|feed)\b|robots\.txt|/feed$")
    rows = []
    for k, lst in site.redir.items():
        if skip.search(k) or re.search(r'["{}<>\s]|%22|%7b', k):  # garbled addresses from share buttons
            continue
        target = lst[-1][1]
        tk = key(target)
        old = info.get(site.page_key(k) or "")
        new = site.page_version(tk, lst[-1][0]) if tk and is_site(target) else None
        when = short_date(lst[0][0]) + (f" – {short_date(lst[-1][0])}" if lst[-1][0][:8] != lst[0][0][:8] else "")
        old_cell = (f'<a href="site/{old["slug"]}/history.html">{esc(k)}</a>' if old else esc(k))
        new_cell = (f'<a href="site/{site.slugs[new[0]]}/{new[1]}.html">{esc(target)}</a>' if new
                    else f'<a href="{WB}{lst[-1][0]}/{esc(target)}">{esc(target)}</a>')
        rows.append((k, f'<tr><td class="addr">{old_cell}</td><td class="addr">{new_cell}</td><td>{when}</td>'
                        f'<td class="n">{len(lst)}</td></tr>'))
    rows.sort()
    body = (f'<h1>Moved addresses</h1><p>{plural(len(rows), "address")} of {SITE} were saved by the Wayback Machine as '
            f'redirects: a visitor asking for the old address was sent to another one. This lists where each pointed in '
            f'the newest saved redirect. Redirects that only changed <code>http</code> to <code>https</code> or dropped '
            f'<code>www</code>, and those of WordPress system files, feeds and <code>robots.txt</code>, are left out. '
            f'We did not check that the new page holds the same material as the old one.</p>'
            f'<p>In the rebuild, links to these old addresses open the page they pointed to at the time.</p>'
            f'<div class="table-wrap"><table><thead><tr><th scope="col">Old address</th><th scope="col">Sent visitors to</th>'
            f'<th scope="col">Seen redirecting</th><th scope="col">Captures</th></tr></thead><tbody>'
            f'{"".join(r for _, r in rows)}</tbody></table></div>')
    with open(os.path.join(PUB, "moved.html"), "w") as f:
        f.write(shell("Moved addresses", body, 0, current="moved.html"))

    # ------------------------------------------------------------------ search
    body = (f'<h1>Search every version</h1><p>Every word of all {n(stats["versions"])} versions of every page. '
            f'Results show each version’s date; use Year to narrow them. The same words often appear in many versions '
            f'of a page.</p><label for="pf-q" class="qsl">Search every version of every page</label>'
            f'<p id="scount" class="sr" role="status"></p><div id="search"></div>'
            f'<noscript><p>Search needs JavaScript. You can still browse <a href="pages.html">all pages</a>.</p></noscript>'
            f'<script src="pagefind/pagefind-ui.js"></script><script>'
            f'window.addEventListener("DOMContentLoaded",()=>{{const ui=new PagefindUI({{element:"#search",showSubResults:false,'
            f'showImages:false,resetStyles:false,translations:{{placeholder:"Search every version"}}}});'
            f'const inp=document.querySelector(".pagefind-ui__search-input");if(inp)inp.id="pf-q";'
            f'const st=document.getElementById("scount");new MutationObserver(()=>{{const i=document.querySelector(".pagefind-ui__search-input");if(i&&!i.id)i.id="pf-q";const m=document.querySelector(".pagefind-ui__message");'
            f'if(m&&st.textContent!==m.textContent)st.textContent=m.textContent}}).observe(document.getElementById("search"),{{subtree:true,childList:true,characterData:true}});'
            f'const q=new URLSearchParams(location.search).get("q");if(q)ui.triggerSearch(q)}})</script>')
    with open(os.path.join(PUB, "search.html"), "w") as f:
        f.write(shell("Search every version", body, 0, head_extra='<link rel="stylesheet" href="pagefind/pagefind-ui.css">',
                      current="search.html"))

    # ------------------------------------------------------------------ not archived
    os.makedirs(os.path.join(PUB, "report"), exist_ok=True)
    for name in ("not-archived-not-live.csv", "all-addresses.csv"):
        p = os.path.join(DATA, "report", name)
        if os.path.exists(p):
            shutil.copyfile(p, os.path.join(PUB, "report", name))
    lost_int = [r for r in lost if r["internal"] == "1"]
    lost_ext = [r for r in lost if r["internal"] != "1"]

    def table(rows):
        out = []
        for r in rows:
            wb = "only error pages saved" if r["wb_err"] == "1" else "never saved"
            yrs = r["first_seen"][:4] if r["first_seen"][:4] == r["last_seen"][:4] else f'{r["first_seen"][:4]}–{r["last_seen"][:4]}'
            out.append(f'<tr><td class="addr">{esc(r["url"])}</td><td>{"linked" if r["kind"]=="link" else "shown on the page"}</td>'
                       f'<td class="n">{r["n_pages"]}</td><td>{yrs}</td><td>{wb}</td>'
                       f'<td>{esc(live_words(r["live_status"], r["live_final"], r["live_checked"]))}</td></tr>')
        return ('<div class="table-wrap"><table><thead><tr><th scope="col">Address</th><th scope="col">How used</th>'
                '<th scope="col">Pages</th><th scope="col">Years</th><th scope="col">Wayback Machine</th>'
                '<th scope="col">Live web</th></tr></thead><tbody>' + "".join(out) + "</tbody></table></div>")

    pending_note = (f'<p class="note"><b>Still being checked:</b> {n(pending)} more addresses with no good capture in the '
                    f'Wayback Machine have not yet been requested from the live web (one request every 10 seconds, as '
                    f'{SITE}’s robots.txt asks). They will be added here once checked.</p>') if pending else ""
    checked = sorted({r["live_checked"][:10] for r in lost if r["live_checked"]})
    when = (checked[0] if len(checked) == 1 else f"{checked[0]} to {checked[-1]}") if checked else ""
    body = f"""<h1>Addresses not archived and not on the live web</h1>
<p>Every saved version of every page and stylesheet of {SITE} was read for the addresses it linked to or
showed (images, scripts and the like): {n(alln)} different addresses in all. Each was looked up in the Wayback Machine.
Those with no good capture there were then requested from the live web ({esc(when)}).</p>
<p>The {n(len(lost))} below have no good capture in the Wayback Machine <em>and</em> did not answer with a page
on the live web. “Only error pages saved” means the Wayback Machine has a capture, but it is an error
(for example a “404 not found”). An answer such as HTTP 429 (too many requests) means the site refused
at that moment, not that the page is gone. Form addresses (where a form sent its data) are left out.</p>
{pending_note}<p><a href="report/not-archived-not-live.csv">Download this list (CSV)</a> ·
<a href="report/all-addresses.csv">Download all {n(alln)} addresses with their results (CSV)</a></p>
<h2>On {SITE} itself ({n(len(lost_int))})</h2>{table(lost_int)}
<h2>On other sites ({n(len(lost_ext))})</h2>{table(lost_ext)}"""
    with open(os.path.join(PUB, "missing.html"), "w") as f:
        f.write(shell("Not archived, not live", body, 0, current="missing.html"))

    # ------------------------------------------------------------------ about
    body = f"""<h1>About this rebuild</h1>
<p>A read-only rebuild of <b>{SITE}</b>, the site of The Happy Body program, made from web pages the
<a href="https://web.archive.org/">Wayback Machine</a> at the <a href="https://archive.org/">Internet Archive</a> saved.
It shows every saved version of every page, so you can see how the site looked and what it said at any time,
and it lists the addresses the site linked to that were never saved and are gone from the live web.</p>
<h2>Who made it, and why</h2>
<p>{esc(CLAUDE_NOTICE)} It was made to keep the whole history of a site browsable in one place, beyond its
newest version, and to find the material it pointed to that is at risk of being lost.</p>
<h2>Source of materials</h2>
<p>Everything shown comes from the Wayback Machine's saved copies of {SITE}
(<a href="https://web.archive.org/web/*/{SITE}*">every capture</a>). The live site was asked only whether
addresses still answer, for the <a href="missing.html">Not archived</a> list. Fonts and stylesheets from other
sites that the pages used were also taken from the Wayback Machine.</p>
<h2>Dates covered</h2>
<p>Captures from {fmt_date(stats['cap_first'])} to {fmt_date(stats['cap_last'])}. The first page with a good copy is from
{fmt_date(stats['first'])}. A date here is the day the Wayback Machine saved a copy: a page may have changed at any
time between two saved copies, and we only know it was different by the later date.</p>
<h2>What is covered</h2>
<p>All {n(stats['pages'])} pages of {SITE} with at least one good copy, in {n(stats['versions'])} versions, with their
images, stylesheets and scripts ({n(stats['files'])} files), across three kinds of site: hand-built pages,
pages served by <code>index.cfm</code>, and WordPress. The periods come from the home page's own code in each saved copy.</p>
<h2>When the numbers were taken</h2>
<p>The list of captures was read from the Wayback Machine on December 2, 2026; the live web was checked from
December 2, 2026 on, as the <a href="missing.html">Not archived</a> page says. Counts change as the Wayback Machine
saves more.</p>
<h2>What is left out</h2>
<ul><li>Pages and files the Wayback Machine never saved; links to them go to the Wayback Machine, which says so.
They are listed on <a href="missing.html">Not archived</a>.</li>
<li>Copies from 2007 to 2009 whose stylesheet and images were never saved show as plain text.</li>
<li>Anything that needed the original server: forms, the shop, sign-in, the forum.</li>
<li>Visitor-tracking scripts, which were removed. Embedded videos are shown as links to the video site.</li></ul>
<h2>How to move through time</h2>
<ul><li>The dark bar at the top of every saved copy says when it was saved and which version it is. Its dots are all
the versions of that page: gold where the words changed, hollow where only code or layout did, red for the one you are on.
You can step to the version before or after, or open the page as it was in a given year.</li>
<li>Links inside a page open the other page's copy saved closest to the date you are browsing at, so you stay in the
same period as you click. The bar says so when the closest copy is more than six weeks away.</li>
<li>Each page's “all versions &amp; changes” lists every version, with what changed in its words. “Compare” shows any
two versions side by side, or one over the other with a slider.</li>
<li><a href="search.html">Search</a> covers every version. <a href="years.html">By year</a>, <a href="changes.html">Changes</a>,
<a href="sitemap.html">Site map</a> and <a href="moved.html">Moved</a> are other ways in.</li></ul>
<h2>How it was built</h2>
<p>Python read the Wayback Machine's capture index (the CDX server), downloaded each distinct copy once, read every page
for the addresses it used, and wrote this site as static HTML, CSS and a little JavaScript. Search uses Pagefind;
the small pictures were taken with headless Chrome.</p>
<h2>Accessibility</h2>
<p>{A11Y_STATEMENT} This covers the rebuild's own pages and the bar on every saved copy. The saved copies themselves are
the original site's pages as they were, and are shown unchanged apart from the bar, so they may not meet it.</p>
<h2>Web archives</h2>
<p>Web archives are welcome to capture this site. If your crawler has trouble capturing it, contact info@archive.org.</p>"""
    with open(os.path.join(PUB, "about.html"), "w") as f:
        f.write(shell("About this rebuild", body, 0, current="about.html"))

    # ------------------------------------------------------------------ 404
    page = shell("Not here", '<h1>Not in this rebuild</h1><p>There is no page at this address in the rebuild. '
                 '<a href="pages.html">See all pages</a>, <a href="search.html">search</a> or <a href="index.html">go to the start</a>.</p>', 0)
    page = re.sub(r'(href|src|action)="(?!https?:|/|#)([^"]*)"', r'\1="/happybody/\2"', page)
    with open(os.path.join(PUB, "404.html"), "w") as f:
        f.write(page)
