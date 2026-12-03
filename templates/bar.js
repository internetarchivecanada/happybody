// The bar on every archived copy: keeps you in one period as you click, year jump, phone menu.
(() => {
  const bar = document.getElementById("hbx-bar");
  if (!bar) return;
  if (location.hash === "#hbx-shot") { bar.style.display = "none"; return; }
  const ts = bar.dataset.ts, slug = bar.dataset.slug;
  const q = new URLSearchParams(location.search);
  let at = (q.get("at") || "").replace(/\D/g, "").slice(0, 8);
  if (at.length !== 8) at = "";
  const d8 = t => Date.UTC(+t.slice(0, 4), +t.slice(4, 6) - 1, +t.slice(6, 8));
  const fmt = t => new Date(d8(t)).toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric", timeZone: "UTC" });
  const days = (a, b) => Math.abs(d8(a) - d8(b)) / 864e5;
  const near = (list, t) => list.reduce((best, x) => (days(x, t) < days(best, t) ? x : best), list[0]);
  let V = null;
  const load = fetch("../../versions.json").then(r => r.json()).then(j => (V = j)).catch(() => {});
  const when = f => (V ? f() : load.then(f));

  // the date you are browsing at: from the link that brought you here, or this copy's own date
  const AT = at || ts.slice(0, 8);
  if (at && days(at, ts) > 45) {
    const p = bar.querySelector(".hbx-at");
    p.hidden = false;
    p.textContent = "You are browsing the site as of " + fmt(at) + ". The copy of this page saved closest to that date is from " + fmt(ts) + ".";
  }

  // links inside the page open the other page's copy closest to the browsing date
  document.addEventListener("click", e => {
    const a = e.target.closest && e.target.closest("a[href]");
    if (!a || e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || bar.contains(a)) return;
    const m = (a.getAttribute("href") || "").match(/^\.\.\/([^/]+)\/(\d{14})\.html(#.*)?$/);
    if (!m) return;
    e.preventDefault();
    when(() => {
      const list = V && V[m[1]];
      const t = list ? near(list, AT) : m[2];
      location.href = "../" + m[1] + "/" + t + ".html?at=" + AT + (m[3] || "");
    });
  });

  // go to this page as it was in a year
  const yl = bar.querySelector(".hbx-year");
  yl.hidden = false;
  yl.querySelector(".hbx-go").addEventListener("click", () => {
    const y = yl.querySelector("select").value + "0701";
    when(() => { location.href = near((V && V[slug]) || [ts], y) + ".html?at=" + y; });
  });

  // phones: the extra links fold behind a button
  const mb = bar.querySelector(".hbx-more");
  mb.hidden = false;
  mb.addEventListener("click", () => {
    const open = bar.classList.toggle("hbx-open");
    mb.setAttribute("aria-expanded", String(open));
    mb.textContent = open ? "Less" : "More";
  });
})();
