(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const readJSON = (id, fallback) => {
    const el = $(id);
    try { return el ? JSON.parse(el.textContent) : fallback; } catch (_) { return fallback; }
  };
  const slug = readJSON("deck-slug", "");
  const cards = readJSON("deck-data", []);

  // ------------------------------------------------------------- math
  function typeset(el) {
    if (el && window.renderMathInElement) {
      window.renderMathInElement(el, {
        delimiters: [
          { left: "\\[", right: "\\]", display: true },
          { left: "$$", right: "$$", display: true },
          { left: "\\(", right: "\\)", display: false },
        ],
        throwOnError: false,
      });
    }
  }
  typeset(document.querySelector(".page"));

  // ------------------------------------------------------------ cards
  function setOpen(card, open) {
    card.classList.toggle("open", open);
    const row = card.querySelector(".row");
    if (row) row.setAttribute("aria-expanded", open ? "true" : "false");
  }
  function syncToggle(section) {
    const btn = section.querySelector(".toggle");
    if (!btn) return;
    const all = section.querySelectorAll(".card");
    const open = section.querySelectorAll(".card.open");
    const allOpen = all.length > 0 && open.length === all.length;
    btn.textContent = allOpen ? "Hide answers" : "Show answers";
    btn.setAttribute("aria-pressed", allOpen ? "true" : "false");
  }
  document.querySelectorAll(".card").forEach((card) => {
    const row = card.querySelector(".row");
    const flip = (ev) => {
      if (ev.target.closest("a")) return; // links inside a question still work
      setOpen(card, !card.classList.contains("open"));
      syncToggle(card.closest(".section"));
    };
    row.addEventListener("click", flip);
    row.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); flip(ev); }
    });
  });
  document.querySelectorAll(".toggle").forEach((btn) => {
    btn.addEventListener("click", () => {
      const section = btn.closest(".section");
      const on = btn.getAttribute("aria-pressed") !== "true";
      section.querySelectorAll(".card").forEach((c) => setOpen(c, on));
      syncToggle(section);
    });
  });

  // --------------------------------------------------- copy transcript
  const copy = $("copy-transcript");
  if (copy) {
    copy.addEventListener("click", async (ev) => {
      ev.preventDefault();
      const text = readJSON("transcript-data", "");
      try {
        await navigator.clipboard.writeText(text);
        copy.textContent = text ? "Copied" : "No transcript";
      } catch (_) {
        copy.textContent = "Copy failed";
      }
      setTimeout(() => { copy.textContent = "Copy transcript"; }, 1400);
    });
  }

  // ------------------------------------------- review: SM-2-lite schedule
  // Again: due now, ease -0.2 (min 1.3). Good: 1 day, then interval * ease days.
  const DAY = 86400000;
  const key = (id) => `pf:${slug}:${id}`;
  const store = {
    get(id) { try { return JSON.parse(localStorage.getItem(key(id)) || "null"); } catch (_) { return null; } },
    set(id, v) { try { localStorage.setItem(key(id), JSON.stringify(v)); } catch (_) { /* private mode */ } },
  };
  const fresh = () => ({ n: 0, ease: 2.5, interval: 0, due: 0 });
  const isDue = (item, now) => !item || (item.due || 0) <= now;
  const again = (it, now) => ({ n: 0, ease: Math.max(1.3, (it.ease || 2.5) - 0.2), interval: 0, due: now });
  function good(it, now) {
    const interval = it.n >= 1 ? Math.max(1, Math.round((it.interval || 1) * (it.ease || 2.5))) : 1;
    return { n: (it.n || 0) + 1, ease: (it.ease || 2.5) + 0.1, interval, due: now + interval * DAY };
  }
  const dueCards = () => { const now = Date.now(); return cards.filter((c) => isDue(store.get(c.id), now)); };

  const link = $("review-link");
  const review = $("review");
  function refreshLink() {
    if (link) link.textContent = cards.length ? `Review (${dueCards().length} due)` : "Review";
  }
  refreshLink();
  if (!link || !review || !cards.length) return;

  let queue = [];
  let current = null;
  let revealed = false;
  let done = 0;

  function show() {
    revealed = false;
    const q = $("review-q"), a = $("review-a");
    $("review-again").hidden = true;
    $("review-good").hidden = true;
    a.hidden = true;
    if (!current) {
      $("review-progress").textContent = `${done} reviewed · 0 due`;
      $("review-section").textContent = "";
      q.innerHTML = '<p class="done">Nothing is due. Come back tomorrow.</p>';
      $("review-reveal").hidden = true;
      return;
    }
    $("review-progress").textContent = `${done + 1} / ${done + queue.length + 1} · ${dueCards().length} due`;
    $("review-section").textContent = current.section || "";
    q.innerHTML = current.q_html;
    a.innerHTML = current.a_html;
    typeset(q); typeset(a);
    $("review-reveal").hidden = false;
  }
  function reveal() {
    if (!current || revealed) return;
    revealed = true;
    $("review-a").hidden = false;
    $("review-reveal").hidden = true;
    $("review-again").hidden = false;
    $("review-good").hidden = false;
  }
  function grade(fn) {
    if (!current || !revealed) return;
    store.set(current.id, fn(store.get(current.id) || fresh(), Date.now()));
    if (fn === again) queue.push(current); // see it again this session
    else done += 1;
    current = queue.shift() || null;
    show();
  }
  function open(ev) {
    if (ev) ev.preventDefault();
    queue = dueCards();
    done = 0;
    current = queue.shift() || null;
    review.hidden = false;
    document.body.style.overflow = "hidden";
    show();
  }
  function close() {
    review.hidden = true;
    document.body.style.overflow = "";
    refreshLink();
    if (location.hash === "#review") history.replaceState(null, "", location.pathname + location.search);
  }

  link.addEventListener("click", open);
  $("review-close").addEventListener("click", close);
  $("review-reveal").addEventListener("click", reveal);
  $("review-again").addEventListener("click", () => grade(again));
  $("review-good").addEventListener("click", () => grade(good));
  document.addEventListener("keydown", (ev) => {
    if (review.hidden) return;
    if (ev.key === "Escape") { close(); return; }
    if (ev.key === " " || ev.code === "Space") { ev.preventDefault(); reveal(); return; }
    if (ev.key === "1") grade(again);
    if (ev.key === "2") grade(good);
  });
  if (location.hash === "#review") open();
})();
