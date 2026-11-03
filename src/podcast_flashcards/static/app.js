(function () {
  const slugEl = document.getElementById("deck-slug");
  const dataEl = document.getElementById("deck-data");
  const slug = slugEl ? JSON.parse(slugEl.textContent) : "";
  const cards = dataEl ? JSON.parse(dataEl.textContent) : [];

  function renderMd(el) {
    if (!el) return;
    const src = el.textContent;
    if (window.marked) {
      el.innerHTML = window.marked.parse(src, { async: false });
    }
    if (window.renderMathInElement) {
      window.renderMathInElement(el, {
        delimiters: [
          { left: "$$", right: "$$", display: true },
          { left: "$", right: "$", display: false },
        ],
        throwOnError: false,
      });
    }
  }
  document.querySelectorAll(".md").forEach(renderMd);

  document.querySelectorAll(".card").forEach((card) => {
    const plus = card.querySelector(".plus");
    const answer = card.querySelector(".a");
    if (!plus || !answer) return;
    plus.addEventListener("click", () => {
      const open = answer.classList.toggle("hidden") === false;
      card.classList.toggle("open", open);
      plus.setAttribute("aria-expanded", open ? "true" : "false");
    });
  });

  document.querySelectorAll(".show-answers").forEach((btn) => {
    btn.addEventListener("click", () => {
      const section = btn.closest(".section");
      const on = btn.getAttribute("aria-pressed") !== "true";
      btn.setAttribute("aria-pressed", on ? "true" : "false");
      btn.textContent = on ? "Hide answers" : "Show answers";
      section.querySelectorAll(".card").forEach((card) => {
        const answer = card.querySelector(".a");
        const plus = card.querySelector(".plus");
        answer.classList.toggle("hidden", !on);
        card.classList.toggle("open", on);
        if (plus) plus.setAttribute("aria-expanded", on ? "true" : "false");
      });
    });
  });

  const copyBtn = document.getElementById("copy-transcript");
  if (copyBtn) {
    copyBtn.addEventListener("click", async () => {
      const raw = document.getElementById("transcript-data");
      const text = raw ? JSON.parse(raw.textContent || '""') : "";
      try {
        await navigator.clipboard.writeText(text);
        copyBtn.textContent = "Copied";
        setTimeout(() => { copyBtn.textContent = "Copy transcript"; }, 1200);
      } catch (_) {
        copyBtn.textContent = "Copy failed";
      }
    });
  }

  const themeBtn = document.getElementById("theme-btn");
  const dark = localStorage.getItem("pf-theme") === "dark"
    || (!localStorage.getItem("pf-theme") && window.matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.classList.toggle("dark", dark);
  if (themeBtn) {
    themeBtn.textContent = dark ? "Light" : "Dark";
    themeBtn.addEventListener("click", () => {
      const next = !document.documentElement.classList.contains("dark");
      document.documentElement.classList.toggle("dark", next);
      localStorage.setItem("pf-theme", next ? "dark" : "light");
      themeBtn.textContent = next ? "Light" : "Dark";
    });
  }

  // SM-2-lite: Again resets to due now; Good sets 1 day then ease-multiplied days.
  const DAY = 86400000;
  function storeKey(id) { return `pf:${slug}:${id}`; }
  function loadItem(id) {
    try { return JSON.parse(localStorage.getItem(storeKey(id)) || "null"); }
    catch (_) { return null; }
  }
  function saveItem(id, item) {
    localStorage.setItem(storeKey(id), JSON.stringify(item));
  }
  function defaultItem() {
    return { n: 0, ease: 2.5, interval: 0, due: 0 };
  }
  function isDue(item, now) {
    if (!item) return true;
    return (item.due || 0) <= now;
  }
  function again(item, now) {
    return {
      n: 0,
      ease: Math.max(1.3, (item.ease || 2.5) - 0.2),
      interval: 0,
      due: now,
    };
  }
  function good(item, now) {
    const n = (item.n || 0) + 1;
    let interval = 1;
    if (item.n >= 1) interval = Math.max(1, Math.round((item.interval || 1) * (item.ease || 2.5)));
    return {
      n,
      ease: (item.ease || 2.5) + 0.1,
      interval,
      due: now + interval * DAY,
    };
  }
  function dueCount(now) {
    return cards.filter((c) => isDue(loadItem(c.id) || defaultItem(), now)).length;
  }
  function refreshDue() {
    const el = document.getElementById("due-today");
    if (el) el.textContent = `due today: ${dueCount(Date.now())}`;
  }
  refreshDue();

  const review = document.getElementById("review");
  const reviewBtn = document.getElementById("review-btn");
  if (!review || !reviewBtn || !cards.length) return;

  let queue = [];
  let current = null;
  let revealed = false;

  function dueQueue() {
    const now = Date.now();
    return cards.filter((c) => isDue(loadItem(c.id) || defaultItem(), now));
  }
  function showCard() {
    revealed = false;
    const q = document.getElementById("review-q");
    const a = document.getElementById("review-a");
    const reveal = document.getElementById("review-reveal");
    const againBtn = document.getElementById("review-again");
    const goodBtn = document.getElementById("review-good");
    if (!current) {
      q.textContent = "Caught up — nothing due today.";
      a.classList.add("hidden");
      document.getElementById("review-progress").textContent = "";
      document.getElementById("review-section").textContent = "";
      reveal.hidden = true;
      againBtn.hidden = true;
      goodBtn.hidden = true;
      return;
    }
    q.textContent = current.q;
    a.textContent = current.a;
    a.classList.add("hidden");
    renderMd(q);
    renderMd(a);
    document.getElementById("review-progress").textContent =
      `${cards.length - queue.length}/${cards.length} · ${dueCount(Date.now())} due`;
    document.getElementById("review-section").textContent = current.section || "";
    reveal.hidden = false;
    againBtn.hidden = true;
    goodBtn.hidden = true;
  }
  function reveal() {
    if (!current) return;
    revealed = true;
    document.getElementById("review-a").classList.remove("hidden");
    document.getElementById("review-reveal").hidden = true;
    document.getElementById("review-again").hidden = false;
    document.getElementById("review-good").hidden = false;
  }
  function grade(fn) {
    if (!current || !revealed) return;
    const now = Date.now();
    const prev = loadItem(current.id) || defaultItem();
    saveItem(current.id, fn(prev, now));
    current = queue.shift() || null;
    refreshDue();
    showCard();
  }
  function openReview() {
    queue = dueQueue();
    current = queue.shift() || null;
    review.classList.remove("hidden");
    showCard();
  }
  function closeReview() {
    review.classList.add("hidden");
    refreshDue();
  }

  reviewBtn.addEventListener("click", openReview);
  document.getElementById("review-close").addEventListener("click", closeReview);
  document.getElementById("review-reveal").addEventListener("click", reveal);
  document.getElementById("review-again").addEventListener("click", () => grade(again));
  document.getElementById("review-good").addEventListener("click", () => grade(good));

  document.addEventListener("keydown", (ev) => {
    if (review.classList.contains("hidden")) return;
    if (ev.key === "Escape") { closeReview(); return; }
    if (ev.key === " " || ev.code === "Space") {
      ev.preventDefault();
      if (!revealed) reveal();
      return;
    }
    if (ev.key === "1") grade(again);
    if (ev.key === "2") grade(good);
  });
})();
