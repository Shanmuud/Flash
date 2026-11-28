(function () {
  "use strict";
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // ------------------------------------------------------------ nav
  const nav = $("#nav");
  if (nav) {
    const onScroll = () => nav.classList.toggle("scrolled", window.scrollY > 8);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
  }
  const toggle = $("#nav-toggle"), links = $("#nav-links");
  if (toggle && links) {
    const set = (open) => { links.classList.toggle("open", open); toggle.setAttribute("aria-expanded", open ? "true" : "false"); };
    toggle.addEventListener("click", () => set(!links.classList.contains("open")));
    links.addEventListener("click", (e) => { if (e.target.closest("a")) set(false); });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") set(false); });
  }

  // ------------------------------------------------------------ copy
  async function copyText(text) {
    try { await navigator.clipboard.writeText(text); }
    catch (_) {
      const ta = document.createElement("textarea");
      ta.value = text; document.body.appendChild(ta); ta.select();
      document.execCommand("copy"); ta.remove();
    }
  }
  $$(".copy").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = btn.getAttribute("data-copy-target");
      const text = btn.getAttribute("data-copy") || (id && $("#" + id) ? $("#" + id).textContent : "");
      if (!text) return;
      await copyText(id ? text.trim() : text);
      const prev = btn.textContent;
      btn.textContent = "Copied";
      setTimeout(() => { btn.textContent = prev; }, 1200);
    });
  });

  // ------------------------------------------------------------ tabs (arrow keys move between them)
  $$('[role="tablist"]').forEach((list) => {
    const tabs = $$('[role="tab"]', list);
    const select = (tab, focus) => {
      tabs.forEach((t) => {
        const on = t === tab;
        t.setAttribute("aria-selected", on ? "true" : "false");
        t.tabIndex = on ? 0 : -1;
        const panel = document.getElementById(t.getAttribute("aria-controls"));
        if (panel) panel.hidden = !on;
      });
      if (focus) tab.focus();
    };
    tabs.forEach((t, i) => {
      t.addEventListener("click", () => select(t));
      t.addEventListener("keydown", (e) => {
        const d = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
        if (d) { e.preventDefault(); select(tabs[(i + d + tabs.length) % tabs.length], true); }
      });
    });
  });

  // ------------------------------------------------------------ the paper's deck preview
  const pv = $(".pv");
  if (pv) {
    $$(".pv-row", pv).forEach((row) => row.addEventListener("click", () => {
      const open = row.closest(".pv-card").classList.toggle("open");
      row.setAttribute("aria-expanded", open ? "true" : "false");
    }));
    const ra = $(".pv-ra", pv), reveal = $(".pv-reveal", pv), grade = $(".pv-grade", pv);
    if (reveal && ra && grade) {
      reveal.addEventListener("click", () => { ra.hidden = false; reveal.hidden = true; grade.hidden = false; });
      $$("button", grade).forEach((b) => b.addEventListener("click", () => { ra.hidden = true; grade.hidden = true; reveal.hidden = false; }));
    }
  }

  // ------------------------------------------------------------ the paper's workflow: ticks, then the arrow
  const tw = $(".term-win"), link = $(".flow-link");
  if (tw && link && !reduce && "IntersectionObserver" in window) {
    const ticks = $$(".tw-ticks li", tw);
    document.body.classList.add("flow-anim");
    const io = new IntersectionObserver((es) => {
      if (!es.some((e) => e.isIntersecting)) return;
      io.disconnect();
      ticks.forEach((li, i) => setTimeout(() => li.classList.add("on"), 300 + i * 450));
      setTimeout(() => link.classList.add("on"), 300 + ticks.length * 450);
    }, { threshold: 0.5 });
    io.observe(tw);
  }

  // ------------------------------------------------------------ hero card stack
  const stack = $("#stack");
  if (stack) {
    const cards = $$(".flip", stack);
    let top = 0;
    const layout = () => {
      cards.forEach((c, i) => {
        const depth = (i - top + cards.length) % cards.length;
        c.dataset.depth = String(depth);
        c.classList.toggle("is-top", depth === 0);
        c.setAttribute("aria-hidden", depth === 0 ? "false" : "true");
        $$("button, a", c).forEach((el) => { el.tabIndex = depth === 0 ? 0 : -1; });
      });
    };
    const reveal = (card) => {
      const a = $(".flip-a", card), b = $(".flip-reveal", card);
      const open = a.hidden;
      a.hidden = !open;
      b.innerHTML = open ? "Hide the back" : 'Show the back <kbd>Space</kbd>';
    };
    const next = () => {
      const card = cards[top];
      const go = () => {
        card.classList.remove("leaving");
        $(".flip-a", card).hidden = true;
        $(".flip-reveal", card).innerHTML = 'Show the back <kbd>Space</kbd>';
        top = (top + 1) % cards.length;
        layout();
        const btn = $(".flip-reveal", cards[top]);
        if (btn && stack.contains(document.activeElement)) btn.focus();
      };
      if (reduce) return go();
      card.classList.add("leaving");
      setTimeout(go, 260);
    };
    cards.forEach((c) => {
      $(".flip-reveal", c).addEventListener("click", () => reveal(c));
      $(".flip-next", c).addEventListener("click", next);
    });
    stack.addEventListener("keydown", (e) => {
      if (e.key === " " && e.target.tagName !== "A") { e.preventDefault(); reveal(cards[top]); }
      if (e.key === "ArrowRight") { e.preventDefault(); next(); }
    });
    layout();
  }

  // ------------------------------------------------------------ terminal: tick the steps once when seen
  const term = $(".term");
  if (term && !reduce && "IntersectionObserver" in window) {
    const items = $$(".term-ticks li", term);
    term.classList.add("playing");
    const io = new IntersectionObserver((entries) => {
      if (!entries.some((e) => e.isIntersecting)) return;
      io.disconnect();
      items.forEach((li, i) => setTimeout(() => li.classList.add("shown"), 350 + i * 420));
    }, { threshold: 0.4 });
    io.observe(term);
  }

  // ------------------------------------------------------------ deck filter
  const filter = $("#deck-filter"), grid = $("#deck-grid");
  if (filter && grid) {
    const tiles = $$(".deck", grid), none = $("#deck-none");
    filter.addEventListener("input", () => {
      const q = filter.value.trim().toLowerCase();
      let shown = 0;
      tiles.forEach((t) => {
        const hit = !q || t.textContent.toLowerCase().includes(q) || (t.title || "").toLowerCase().includes(q);
        t.hidden = !hit;
        if (hit) shown++;
      });
      if (none) none.hidden = shown > 0;
    });
  }

  // ------------------------------------------------------------ guide: highlight the section in view
  const toc = $(".toc");
  if (toc && "IntersectionObserver" in window) {
    const map = new Map($$("a", toc).map((a) => [a.getAttribute("href").slice(1), a]));
    const io = new IntersectionObserver((entries) => {
      entries.forEach((e) => {
        if (!e.isIntersecting) return;
        map.forEach((a) => a.classList.remove("on"));
        const a = map.get(e.target.id);
        if (a) a.classList.add("on");
      });
    }, { rootMargin: "-20% 0px -70% 0px" });
    map.forEach((_, id) => { const el = document.getElementById(id); if (el) io.observe(el); });
  }
})();
