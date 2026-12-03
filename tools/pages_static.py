"""Front page, About and Not-archived pages."""
import csv, html, json, os, shutil
from datetime import datetime
from build import PUB, ROOT, DATA, SITE, TITLE, WB, esc, short_date, fmt_date

SHOTS = os.path.join(ROOT, "templates", "shots")


def n(x):
    return f"{x:,}"


def live_words(st, final, checked):
    if not st:
        return "not checked"
    day = checked[:10] if checked else ""
    if st[:1] in "45":
        return f"answered HTTP {st} on {day}"
    if st[:1] == "3":
        return f"answered a redirect (HTTP {st}) on {day}"
    return f"{st} on {day}"


def write(site, info, stats, ycards, shell):
    # screenshots of the home page through the years (made by tools/shots.py, kept in the repo)
    shots, files = [], []
    sj = os.path.join(SHOTS, "shots.json")
    if os.path.exists(sj):
        os.makedirs(os.path.join(PUB, "shots"), exist_ok=True)
        for s in json.load(open(sj)):
            ts, until = s["ts"], s["until"]
            f = ts + ".jpg"
            shutil.copyfile(os.path.join(SHOTS, f), os.path.join(PUB, "shots", f))
            files.append(f)
            when = short_date(ts) if until[:4] == ts[:4] else f"{short_date(ts)}; same look in {until[:4]}"
            shots.append(f'<li><a href="site/home/{ts}.html"><img src="shots/{f}" alt="The home page as saved {short_date(ts)}" loading="lazy" width="640" height="480">'
                         f'<span>{when}</span></a></li>')
    rep = os.path.join(DATA, "report", "not-archived-not-live.csv")
    lost = list(csv.DictReader(open(rep))) if os.path.exists(rep) else []
    allrep = os.path.join(DATA, "report", "all-addresses.csv")
    alln = sum(1 for _ in open(allrep)) - 1 if os.path.exists(allrep) else 0
    lost_int = [r for r in lost if r["internal"] == "1"]
    lost_ext = [r for r in lost if r["internal"] != "1"]

    hero_img = f'<img src="shots/{files[-1]}" alt="" width="640" height="480">' if files else ""
    body = f"""<section class="hero"><div><h1>{esc(TITLE)}</h1>
<p class="lede">{SITE} as the Wayback Machine saved it from {fmt_date(stats['first'])} to {fmt_date(stats['last'])}:
{n(stats['pages'])} pages in {n(stats['versions'])} different versions, rebuilt as a static site you can browse.</p>
<p>Open any page and step back and forward through its versions with the bar at the top, see what changed in
its words from one version to the next, or pick a year and walk the whole site as it looked then.</p>
<div class="btns"><a class="btn" href="site/home/index.html">Open the newest copy of the site</a>
<a class="btn alt" href="years.html">Pick a year</a><a class="btn alt" href="changes.html">See how it changed</a></div></div>
<div>{hero_img}</div></section>
<ul class="stats"><li><b>{n(stats['captures'])}</b>captures in the Wayback Machine</li>
<li><b>{n(stats['pages'])}</b>pages with a good copy</li><li><b>{n(stats['versions'])}</b>page versions</li>
<li><b>{n(stats['files'])}</b>images, stylesheets and other files</li>
<li><b>{n(len(lost))}</b><a href="missing.html">addresses neither archived nor live</a></li></ul>
{('<h2>The home page over the years</h2><p>Each picture is a different look of the home page, from a copy whose stylesheets and images were all saved. Copies from 2007 to 2009 are left out: their stylesheet and images were never saved, so they show as plain text.</p><ul class="shots">' + ''.join(shots) + '</ul>') if shots else ''}
<h2>Walk the site in a given year</h2><ul class="years">{''.join(ycards)}</ul>"""
    with open(os.path.join(PUB, "index.html"), "w") as f:
        f.write(shell(TITLE, body, 0, f"{SITE} rebuilt from the Wayback Machine, with every version of every page."))

    # Not archived
    os.makedirs(os.path.join(PUB, "report"), exist_ok=True)
    for name in ("not-archived-not-live.csv", "all-addresses.csv"):
        p = os.path.join(DATA, "report", name)
        if os.path.exists(p):
            shutil.copyfile(p, os.path.join(PUB, "report", name))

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

    pf = os.path.join(DATA, "report", "pending.txt")
    pending = int(open(pf).read()) if os.path.exists(pf) else 0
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
(for example a “404 not found”). Form addresses (where a form sent its data) are left out.</p>
{pending_note}<p><a href="report/not-archived-not-live.csv">Download this list (CSV)</a> ·
<a href="report/all-addresses.csv">Download all {n(alln)} addresses with their results (CSV)</a></p>
<h2>On {SITE} itself ({n(len(lost_int))})</h2>{table(lost_int)}
<h2>On other sites ({n(len(lost_ext))})</h2>{table(lost_ext)}"""
    with open(os.path.join(PUB, "missing.html"), "w") as f:
        f.write(shell("Not archived, not live", body, 0))

    body = f"""<h1>About this rebuild</h1>
<p>This is a read-only rebuild of <b>{SITE}</b> made from copies saved by the
<a href="https://web.archive.org/">Wayback Machine</a> at the Internet Archive. Nothing here comes from anywhere else.</p>
<h2>What is here</h2>
<ul><li>The Wayback Machine holds {n(stats['captures'])} captures of {SITE} addresses, from {fmt_date(stats['cap_first'])} to {fmt_date(stats['cap_last'])}.</li>
<li>Every distinct copy was downloaded once, exactly as it was saved. {n(stats['pages'])} pages have at least one good copy.</li>
<li>Each different copy of a page is a <b>version</b>. All {n(stats['versions'])} versions are kept and can be opened.</li>
<li>Images, stylesheets and scripts were also taken from the Wayback Machine; each page uses the copy saved
closest to its own date. Files from other sites (for example fonts or video players) are shown from the
Wayback Machine directly.</li></ul>
<h2>How to move through time</h2>
<ul><li>The dark bar at the top of every page says which version you are looking at and when it was saved,
and has links to the version before and after.</li>
<li>“All versions &amp; changes” lists every version of that page and shows, for each, the lines of text that
were added or removed since the version before. Versions whose words did not change are marked as code or layout changes.</li>
<li>Links between pages go to the version of the other page saved closest in time, so you stay in the same period as you click around.</li>
<li><a href="years.html">By year</a> opens the home page as it was in a given year.
<a href="changes.html">Changes</a> shows when pages changed, month by month.</li></ul>
<h2>What does not work</h2>
<ul><li>Forms, search, the shop, sign-in and anything else that needed the original server.</li>
<li>Links to pages or files the Wayback Machine never saved go to the Wayback Machine, which will say so.
The full list is on <a href="missing.html">Not archived</a>.</li>
<li>Visitor-tracking scripts were removed.</li></ul>
<h2>A note on dates</h2>
<p>A date here is the day the Wayback Machine saved a copy. A page may have changed at any time between two
saved copies; we only know it was different by the later date.</p>
<p>The code is at <a href="https://github.com/internetarchivecanada/happybody">github.com/internetarchivecanada/happybody</a>.</p>"""
    with open(os.path.join(PUB, "about.html"), "w") as f:
        f.write(shell("About this rebuild", body, 0))
