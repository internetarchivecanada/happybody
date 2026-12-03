// Compare two versions: side by side or as a swipe; scrolling one copy scrolls the other.
(() => {
  const V = JSON.parse(document.getElementById("vers").textContent), T = V.map(x => x[0]);
  const q = new URLSearchParams(location.search);
  const fmt = t => new Date(Date.UTC(+t.slice(0, 4), +t.slice(4, 6) - 1, +t.slice(6, 8)))
    .toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric", timeZone: "UTC" });
  const sa = document.getElementById("sa"), sb = document.getElementById("sb");
  const fa = document.getElementById("fa"), fb = document.getElementById("fb");
  const cmp = document.getElementById("cmp"), sw = document.getElementById("sw");
  const swl = document.querySelector(".sw"), line = document.querySelector(".cmp-line");
  for (const [el, s] of [[sa, "a"], [sb, "b"]]) {
    V.forEach(([t, w], i) => el.append(new Option(fmt(t) + " · version " + (i + 1) + (w ? "" : " (code only)"), t)));
    el.value = T.includes(q.get(s)) ? q.get(s) : s === "a" ? T[Math.max(0, T.length - 2)] : T[T.length - 1];
    el.addEventListener("change", show);
  }
  let mode = q.get("mode") === "swipe" ? "swipe" : "side";
  document.querySelectorAll("input[name=mode]").forEach(r => {
    r.checked = r.value === mode;
    r.addEventListener("change", () => { mode = r.value; layout(); url(); });
  });
  function clip() { fb.style.clipPath = mode === "swipe" ? `inset(0 0 0 ${sw.value}%)` : ""; line.style.left = sw.value + "%"; }
  function layout() { cmp.classList.toggle("swipe", mode === "swipe"); swl.hidden = line.hidden = mode !== "swipe"; clip(); }
  function url() { history.replaceState(null, "", "?a=" + sa.value + "&b=" + sb.value + (mode === "swipe" ? "&mode=swipe" : "")); }
  function show() { fa.src = sa.value + ".html#hbx-shot"; fb.src = sb.value + ".html#hbx-shot"; url(); }
  sw.addEventListener("input", clip);
  let lock = false;
  const sync = (src, dst) => {
    try {
      src.contentWindow.addEventListener("scroll", () => {
        if (lock) return;
        lock = true;
        dst.contentWindow.scrollTo(src.contentWindow.scrollX, src.contentWindow.scrollY);
        requestAnimationFrame(() => (lock = false));
      });
    } catch (e) { /* not reachable */ }
  };
  fa.addEventListener("load", () => sync(fa, fb));
  fb.addEventListener("load", () => sync(fb, fa));
  layout();
  show();
})();
