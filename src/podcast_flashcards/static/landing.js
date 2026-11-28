(function () {
  "use strict";
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // ------------------------------------------------ nav border on scroll
  const nav = $("#nav");
  if (nav) {
    const onScroll = () => nav.classList.toggle("scrolled", window.scrollY > 8);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
  }

  // ------------------------------------------------------- hero demo
  // Plays once when it scrolls into view: type the request, tick the steps,
  // then switch to the deck. Clicking a tab stops the animation and shows that step.
  const demo = $("#demo");
  if (demo) {
    const acts = $$(".act", demo);
    const tabs = $$(".win-tab", demo);
    const typed = $(".typed", demo);
    const ticks = $$(".ticks li", demo);
    const full = typed ? typed.dataset.text || typed.textContent : "";
    let timers = [];
    let played = false;
    const later = (fn, ms) => timers.push(setTimeout(fn, ms));
    const stop = () => { timers.forEach(clearTimeout); timers = []; };

    function showAct(i) {
      acts.forEach((a) => {
        const on = +a.dataset.act === i;
        a.hidden = !on;
        a.classList.toggle("on", on);
      });
      tabs.forEach((t) => {
        const on = +t.dataset.act === i;
        t.classList.toggle("on", on);
        t.setAttribute("aria-selected", on ? "true" : "false");
        t.tabIndex = on ? 0 : -1;
      });
    }
    function finishChat() {
      demo.classList.remove("demo-pending");
      if (typed) { typed.textContent = full; typed.classList.remove("typing"); }
      ticks.forEach((li) => { li.classList.remove("working"); li.classList.add("shown"); });
    }
    function play() {
      stop();
      played = true;
      showAct(0);
      if (reduce) { finishChat(); return; }
      demo.classList.add("demo-pending");
      ticks.forEach((li) => li.classList.remove("shown", "working"));
      if (typed) { typed.textContent = ""; typed.classList.add("typing"); }
      let t = 250;
      for (let i = 1; i <= full.length; i++) later(() => { typed.textContent = full.slice(0, i); }, (t += 28));
      later(() => typed && typed.classList.remove("typing"), (t += 250));
      ticks.forEach((li) => {
        later(() => li.classList.add("working"), (t += 220));
        later(() => { li.classList.remove("working"); li.classList.add("shown"); }, (t += 520));
      });
      later(() => { demo.classList.remove("demo-pending"); showAct(1); }, (t += 1500));
    }
    tabs.forEach((tab, k) => {
      tab.addEventListener("click", () => { stop(); finishChat(); showAct(+tab.dataset.act); });
      tab.addEventListener("keydown", (e) => {
        if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
        const next = tabs[(k + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length];
        next.click(); next.focus();
      });
    });
    const replay = $("#replay");
    if (replay) replay.addEventListener("click", play);
    if ("IntersectionObserver" in window) {
      const io = new IntersectionObserver((entries) => {
        if (entries.some((e) => e.isIntersecting) && !played) { play(); io.disconnect(); }
      }, { threshold: 0.35 });
      io.observe(demo);
    } else {
      play();
    }

    // Mini deck rows inside the demo.
    $$(".mini-row", demo).forEach((row) => row.addEventListener("click", () => {
      const li = row.closest(".mini");
      const open = !li.classList.contains("open");
      li.classList.toggle("open", open);
      row.setAttribute("aria-expanded", open ? "true" : "false");
    }));
  }

  // ------------------------------------------------- three kinds of cards
  $$(".tcard").forEach((card) => {
    const front = $(".tcard-front", card), back = $(".tcard-back", card), more = $(".tcard-more", card);
    front.addEventListener("click", () => {
      const open = back.hidden;
      back.hidden = !open;
      card.classList.toggle("open", open);
      front.setAttribute("aria-expanded", open ? "true" : "false");
      more.innerHTML = open ? 'Show less <span aria-hidden="true">↑</span>' : 'Tell me more <span aria-hidden="true">↓</span>';
    });
  });

  // ------------------------------------------------------- install tabs
  const tabs = $$('.tabs [role="tab"]');
  function select(tab) {
    tabs.forEach((t) => {
      const on = t === tab;
      t.setAttribute("aria-selected", on ? "true" : "false");
      t.tabIndex = on ? 0 : -1;
      const panel = document.getElementById(t.getAttribute("aria-controls"));
      if (panel) panel.hidden = !on;
    });
  }
  tabs.forEach((t, k) => {
    t.addEventListener("click", () => select(t));
    t.addEventListener("keydown", (e) => {
      if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
      const n = tabs[(k + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length];
      select(n); n.focus();
    });
  });
  // Open the tab for the visitor's likely agent from the URL: #install-codex, #install-cursor, #install-any.
  const m = location.hash.match(/^#install-(claude|codex|cursor|any)$/);
  if (m) { const t = document.getElementById("t-" + m[1]); if (t) { select(t); document.getElementById("install").scrollIntoView(); } }

  // --------------------------------------------------------- copy buttons
  $$(".copy").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const el = document.getElementById(btn.dataset.copyTarget);
      if (!el) return;
      let ok = false;
      try { await navigator.clipboard.writeText(el.textContent); ok = true; } catch (_) {
        const r = document.createRange(); r.selectNodeContents(el);
        const s = window.getSelection(); s.removeAllRanges(); s.addRange(r);
      }
      btn.textContent = ok ? "Copied" : "Press Ctrl+C";
      btn.classList.toggle("done", ok);
      setTimeout(() => { btn.textContent = "Copy"; btn.classList.remove("done"); }, 1600);
    });
  });
})();

// Today's date in the folio, the way a newspaper prints it.
(function () {
  const el = document.getElementById("folio-date");
  if (!el) return;
  try {
    el.textContent = new Date().toLocaleDateString("en-US", { weekday: "long", year: "numeric", month: "long", day: "numeric" });
  } catch (_) { /* keep the fallback text */ }
})();

// ------------------------------------------------ into the site: fold the paper, remember it was read
(function () {
  "use strict";
  const reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const paper = document.querySelector(".paper");
  document.querySelectorAll("[data-enter]").forEach((a) => {
    a.addEventListener("click", (e) => {
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.button > 0) return;
      try { localStorage.setItem("flash:read-paper", "1"); sessionStorage.setItem("flash:from-paper", "1"); } catch (_) { /* blocked */ }
      if (reduce || !paper) return;
      e.preventDefault();
      paper.classList.add("folding");
      setTimeout(() => { location.href = a.href; }, 420);
    });
  });
  // The floating "Enter" pill steps aside once the paper's own last page is on screen.
  const pill = document.querySelector(".enter-pill"), turn = document.getElementById("enter");
  if (pill && turn && "IntersectionObserver" in window) {
    new IntersectionObserver((es) => pill.classList.toggle("hide", es[0].isIntersecting)).observe(turn);
  }
  // Coming back with the browser's back button must not leave a folded paper on screen.
  window.addEventListener("pageshow", () => paper && paper.classList.remove("folding"));
})();
