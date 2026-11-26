(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));
  let cards = [];
  try { cards = JSON.parse($("deck-data").textContent); } catch (_) { cards = []; }
  const tree = $("tree"), svg = $("edges"), wrap = document.querySelector(".tree-wrap");
  if (!tree || !svg) return;

  const KIND_TEXT = {};
  $$(".leaf").forEach((el) => {
    KIND_TEXT[el.dataset.kind] = el.querySelector(".leaf-trigger").textContent.trim();
  });
  const ATTR = /\b(according to|in (?:his|her|their) (?:view|words)|predicts?|predicted|argues?|argued|(?:guest|speaker|host|founder|he|she|they)\s+(?:says|said|thinks|believes|expects|suggests|claims))\b/i;
  const kinds = $$(".leaf").map((el) => el.dataset.kind);

  // [from, to, label, style]
  const EDGES = [
    ["start", "year"],
    ["year", "skip1", "no", "dashed"],
    ["year", "src", "yes"],
    ["src", "skip2", "no", "dashed"],
    ["src", "opin", "yes"],
    ["opin", "attr", "yes"],
    ["opin", "kind", "no"],
    ["attr", "kind"],
    ...kinds.map((k) => ["kind", "k-" + k]),
    ...kinds.map((k) => ["k-" + k, "and"]),
    ["and", "split", "no"],
    ["split", "kind", "", "dashed"],
    ["and", "gates", "yes"],
    ["gates", "save"],
  ];

  const NS = "http://www.w3.org/2000/svg";
  let paths = {};

  function box(id) {
    const el = $("n-" + id);
    if (!el) return null;
    const r = el.getBoundingClientRect(), o = wrap.getBoundingClientRect();
    return { l: r.left - o.left, t: r.top - o.top, r: r.right - o.left, b: r.bottom - o.top,
             cx: (r.left + r.right) / 2 - o.left, cy: (r.top + r.bottom) / 2 - o.top };
  }

  function route(a, b) {
    // side branch: target sits beside the source
    if (b.l >= a.r - 4 && b.t < a.b && b.b > a.t) {
      const y1 = a.cy, y2 = b.cy, mx = (a.r + b.l) / 2;
      return { d: `M${a.r},${y1} C${mx},${y1} ${mx},${y2} ${b.l},${y2}`, lx: mx, ly: Math.min(y1, y2) - 8 };
    }
    // loop back up (split -> kind)
    if (b.b <= a.t) {
      const x1 = a.cx, y1 = a.t, x2 = b.r, y2 = b.cy;
      return { d: `M${x1},${y1} C${x1},${y2} ${x1},${y2} ${x2},${y2}`, lx: x1, ly: y2 };
    }
    // downward
    const x1 = a.cx, y1 = a.b, x2 = b.cx, y2 = b.t, my = (y1 + y2) / 2;
    return { d: `M${x1},${y1} C${x1},${my} ${x2},${my} ${x2},${y2}`, lx: (x1 + x2) / 2 + 8, ly: my + 3 };
  }

  function draw() {
    svg.innerHTML = "";
    paths = {};
    svg.setAttribute("viewBox", `0 0 ${wrap.clientWidth} ${wrap.clientHeight}`);
    EDGES.forEach(([from, to, label, style]) => {
      const a = box(from), b = box(to);
      if (!a || !b) return;
      const r = route(a, b);
      const p = document.createElementNS(NS, "path");
      p.setAttribute("d", r.d);
      if (style) p.classList.add(style);
      svg.appendChild(p);
      let t = null;
      if (label) {
        t = document.createElementNS(NS, "text");
        t.setAttribute("x", r.lx);
        t.setAttribute("y", r.ly);
        t.setAttribute("text-anchor", "middle");
        t.textContent = label;
        svg.appendChild(t);
      }
      paths[from + ">" + to] = { p, t };
    });
    if (currentId) light(currentId);
  }

  // ------------------------------------------------------------ trace
  let currentId = null;
  const select = $("card-select");

  function light(id) {
    const c = cards.find((x) => x.id === id);
    if (!c) return;
    const attributed = !!c.attributed;
    const nodePath = ["start", "year", "src", "opin", ...(attributed ? ["attr"] : []), "kind", "k-" + c.kind, "and", "gates", "save"];
    const edgePath = [];
    for (let i = 0; i < nodePath.length - 1; i++) edgePath.push(nodePath[i] + ">" + nodePath[i + 1]);
    $$(".node").forEach((n) => n.classList.remove("lit"));
    nodePath.forEach((n) => { const el = $("n-" + n); if (el) el.classList.add("lit"); });
    Object.entries(paths).forEach(([k, v]) => {
      const on = edgePath.includes(k);
      v.p.classList.toggle("lit", on);
      if (v.t) v.t.classList.toggle("lit", on);
    });
    tree.classList.add("tracing");
  }

  function esc(s) { return String(s).replace(/[&<>"]/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[ch])); }
  function fmt(s) { s = Math.max(0, Math.floor(s)); const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), x = s % 60; return (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(x).padStart(2, "0"); }

  function trace(id, push) {
    const c = cards.find((x) => x.id === id) || cards[0];
    if (!c) return;
    currentId = c.id;
    if (select) select.value = c.id;
    const phrase = c.attribution || "";
    $("trace-meta").innerHTML = `<span class="stamp k-${esc(c.kind)}">${esc(c.label || c.kind)}</span><span>${esc(c.section)}</span>`;
    $("trace-q").innerHTML = c.q_html;
    $("trace-cue").textContent = c.cue || "";
    $("trace-a").innerHTML = c.a_html;
    // Only facts about THIS card get a tick. The rules every card follows are in the tree.
    const why = [
      ["", `Filed as <b>${esc(c.label || c.kind)}</b> (${esc((KIND_TEXT[c.kind] || "").toLowerCase())}). The agent recorded this on the card.`],
      c.who ? ["inferred", `A view the agent attributes to <b>${esc(c.who)}</b>. The transcript rarely tags speakers, so this is its reading.`]
        : phrase ? ["inferred", `Probably someone's view: the card says <em>“${esc(phrase)}”</em>.`]
        : c.kind === "debate" ? ["inferred", "An Opinion card, but it doesn't record whose view it is."]
        : ["plain", "Whose view it is: not recorded on this card."],
      c.quote ? ["", `These words are in the transcript, in the passage starting <b>${esc(c.quote.ts)}</b>: <q class="trace-quote">${esc(c.quote.text)}</q>`]
        : ["plain", "No quote is recorded for this card. Use the timestamp to hear it."],
    ];
    if (c.t_s != null) why.push(c.in_section
      ? ["", `Timestamp <b>${fmt(c.t_s)}</b> falls inside its chapter, “${esc(c.section)}”.`]
      : ["inferred", `Timestamp <b>${fmt(c.t_s)}</b> is outside its chapter, “${esc(c.section)}”. Worth a check.`]);
    $("trace-why").innerHTML = why.map(([cls, html]) => `<li class="${cls}"><span>${html}</span></li>`).join("");
    $("open-in-deck").href = `index.html#card-${encodeURIComponent(c.id)}`;
    if (window.pfTypeset) { window.pfTypeset($("trace-q")); window.pfTypeset($("trace-a")); }
    light(c.id);
    if (push) history.replaceState(null, "", "#card=" + encodeURIComponent(c.id));
  }

  if (select) select.addEventListener("change", () => trace(select.value, true));
  function step(d) {
    const i = cards.findIndex((x) => x.id === currentId);
    const next = cards[(i + d + cards.length) % cards.length];
    if (next) trace(next.id, true);
  }
  $("prev-card").addEventListener("click", () => step(-1));
  $("next-card").addEventListener("click", () => step(1));
  document.addEventListener("keydown", (ev) => {
    if (ev.target.closest && ev.target.closest("input, select, textarea")) return;
    if (ev.key === "ArrowLeft") step(-1);
    if (ev.key === "ArrowRight") step(1);
  });

  // --------------------------------------------------- leaf -> card list
  const list = $("kind-list");
  $$(".leaf").forEach((leaf) => {
    leaf.addEventListener("click", () => {
      const k = leaf.dataset.kind;
      const items = cards.filter((c) => c.kind === k);
      $("kind-list-title").innerHTML = `${items.length} <span class="stamp k-${esc(k)}">${esc(leaf.dataset.label || k)}</span> card${items.length === 1 ? "" : "s"}`;
      $("kind-list-items").innerHTML = items.length
        ? items.map((c) => `<li data-id="${esc(c.id)}"><span>${c.n}</span>${c.q_html}</li>`).join("")
        : `<li><span></span><p>No cards of this kind in this deck.</p></li>`;
      list.hidden = false;
      if (window.pfTypeset) window.pfTypeset(list);
      list.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  });
  $("kind-list-items").addEventListener("click", (ev) => {
    const li = ev.target.closest("li[data-id]");
    if (!li) return;
    trace(li.dataset.id, true);
    $("trace").scrollIntoView({ behavior: "smooth", block: "start" });
  });
  $("kind-list-close").addEventListener("click", () => { list.hidden = true; });

  // ---------------------------------------------------------- start
  const fromHash = decodeURIComponent((location.hash.match(/card=([^&]+)/) || [])[1] || "");
  draw();
  trace(fromHash || (cards[0] && cards[0].id), false);
  if (fromHash) setTimeout(() => $("trace").scrollIntoView({ block: "start" }), 50);
  window.addEventListener("hashchange", () => {
    const id = decodeURIComponent((location.hash.match(/card=([^&]+)/) || [])[1] || "");
    if (id && id !== currentId) { trace(id, false); $("trace").scrollIntoView({ block: "start" }); }
  });
  let raf = 0;
  const redraw = () => { cancelAnimationFrame(raf); raf = requestAnimationFrame(draw); };
  window.addEventListener("resize", redraw);
  if ("ResizeObserver" in window) new ResizeObserver(redraw).observe(tree);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(redraw);
})();
