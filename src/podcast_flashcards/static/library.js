(function () {
  "use strict";
  // Due counts from the review progress each deck page keeps in this browser
  // (keys pf:<slug>:<card id>). Mirrors the deck page: cards seen and due again,
  // plus up to 20 new cards a day per deck.
  const NEW_PER_DAY = 20;
  let data = [];
  try { data = JSON.parse(document.getElementById("lib-data").textContent) || []; } catch (_) { return; }
  const get = (k) => { try { return JSON.parse(localStorage.getItem(k) || "null"); } catch (_) { return null; } };
  const today = new Date().toDateString();
  const now = Date.now();
  let total = 0, best = null, started = 0;
  data.forEach((d) => {
    let due = 0, fresh = 0;
    (d.ids || []).forEach((id) => {
      const it = get(`pf:${d.slug}:${id}`);
      if (!it) fresh++; else if ((it.due || 0) <= now) due++;
    });
    if ((d.ids || []).length - fresh > 0) started++;
    const nd = get(`pf:${d.slug}:newday`);
    const usedNew = nd && nd.d === today ? nd.n : 0;
    const count = due + Math.min(fresh, Math.max(0, NEW_PER_DAY - usedNew));
    d.count = count; d.seenDue = due;
    total += count;
    if (count && (!best || d.seenDue > best.seenDue || (d.seenDue === best.seenDue && count > best.count))) best = d;
    const btn = document.querySelector(`.lib-review[data-slug="${CSS.escape(d.slug)}"]`);
    if (btn) btn.textContent = count ? `Review ${count}` : "All caught up";
  });
  // Continue reading: the last card opened in any deck (written by the deck page as pf:last).
  const last = get("pf:last"), cont = document.getElementById("continue");
  const lastDeck = last && data.find((d) => d.slug === last.slug);
  if (cont && lastDeck && last.id) {
    cont.href = `${lastDeck.href}#card-${encodeURIComponent(last.id)}`;
    document.getElementById("continue-t").textContent = lastDeck.title || last.title || last.slug;
    document.getElementById("continue-n").textContent = last.n && last.total ? `card ${last.n} of ${last.total}` : "";
    cont.hidden = false;
  }
  const bar = document.getElementById("due-bar");
  if (!bar || !data.length) return;
  const text = document.getElementById("due-text"), start = document.getElementById("due-start");
  if (total && best) {
    const decks = data.filter((d) => d.count).length;
  const crossDeck = decks > 1
      ? " Each deck reviews in its own page (this browser can't queue cards across folders); we open the deck with the most due cards first."
      : "";
    text.innerHTML = `<b>${total} card${total === 1 ? "" : "s"} due today</b> across ${decks} deck${decks === 1 ? "" : "s"}.${crossDeck}` +
      (started ? "" : " You haven't started any yet; a review takes a few minutes.");
    start.href = best.href + "#review";
    start.textContent = decks > 1 ? `Review next · ${best.title}` : "Review all due";
  } else {
    text.innerHTML = "<b>All caught up.</b> Nothing to review today.";
    start.hidden = true;
  }
  bar.hidden = false;
})();
