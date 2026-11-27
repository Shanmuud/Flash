(function () {
  "use strict";

  // Demo cards: click flips, "Next card" cycles.
  const cards = Array.from(document.querySelectorAll(".flip"));
  function setOpen(card, open) {
    const a = card.querySelector(".card-a");
    const b = card.querySelector(".reveal");
    a.hidden = !open;
    b.setAttribute("aria-expanded", open ? "true" : "false");
    b.innerHTML = open ? 'Hide answer <span aria-hidden="true">↑</span>' : 'Show answer <span aria-hidden="true">↓</span>';
  }
  cards.forEach((card) => {
    card.addEventListener("click", (e) => {
      if (e.target.closest("a")) return;
      setOpen(card, card.querySelector(".card-a").hidden);
    });
  });
  let i = 0;
  const next = document.getElementById("stack-next");
  const pos = document.getElementById("stack-pos");
  if (next) {
    next.addEventListener("click", () => {
      setOpen(cards[i], false);
      cards[i].hidden = true;
      i = (i + 1) % cards.length;
      cards[i].hidden = false;
      if (pos) pos.textContent = (i + 1) + " / " + cards.length;
    });
  }

  // Install tabs.
  const tabs = Array.from(document.querySelectorAll('[role="tab"]'));
  function select(tab) {
    tabs.forEach((t) => {
      const on = t === tab;
      t.setAttribute("aria-selected", on ? "true" : "false");
      t.tabIndex = on ? 0 : -1;
      document.getElementById(t.getAttribute("aria-controls")).hidden = !on;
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

  // Copy buttons.
  document.querySelectorAll(".copy").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const el = document.getElementById(btn.dataset.copyTarget);
      try {
        await navigator.clipboard.writeText(el.textContent);
        btn.textContent = "Copied";
      } catch (_) {
        btn.textContent = "Select + copy";
      }
      setTimeout(() => { btn.textContent = "Copy"; }, 1600);
    });
  });
})();
