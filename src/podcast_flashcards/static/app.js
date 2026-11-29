(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));
  const readJSON = (id, fallback) => {
    const el = $(id);
    try { return el ? JSON.parse(el.textContent) : fallback; } catch (_) { return fallback; }
  };
  const slug = readJSON("deck-slug", "");
  const cards = readJSON("deck-data", []);
  const byId = new Map(cards.map((c) => [c.id, c]));
  const reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const local = {
    get(k) { try { return JSON.parse(localStorage.getItem(k) || "null"); } catch (_) { return null; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (_) { /* private mode */ } },
  };
  const K = (name) => `pf:${slug}:${name}`;
  // Count of open dialogs; while any is open the tour hides (it never competes with a dialog).
  let openDialogs = 0;
  const dialogs = (d) => { openDialogs = Math.max(0, openDialogs + d); document.body.classList.toggle("dialog-open", openDialogs > 0); };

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
  window.pfTypeset = typeset;
  typeset(document.querySelector(".page"));

  // ----------------------------------------- tiny Markdown for edited cards
  function esc(s) { return String(s).replace(/[&<>"]/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[ch])); }
  function inline(s) {
    return esc(s)
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/(^|[^*])\*(?!\s)(.+?)\*/g, "$1<em>$2</em>")
      .replace(/`([^`]+)`/g, "<code>$1</code>");
  }
  function miniMd(text) {
    const blocks = String(text || "").trim().split(/\n\s*\n/);
    return blocks.map((b) => {
      const lines = b.split("\n");
      if (lines.every((l) => /^\s*[-*]\s+/.test(l))) return "<ul>" + lines.map((l) => `<li>${inline(l.replace(/^\s*[-*]\s+/, ""))}</li>`).join("") + "</ul>";
      if (lines.every((l) => /^\s*\d+\.\s+/.test(l))) return "<ol>" + lines.map((l) => `<li>${inline(l.replace(/^\s*\d+\.\s+/, ""))}</li>`).join("") + "</ol>";
      return `<p>${lines.map(inline).join("<br>")}</p>`;
    }).join("");
  }

  // --------------------------------------------------------- onboarding
  // Three steps, shown once. "Start" brings card 1 into view with a pencilled nudge.
  const onboard = $("onboard");
  if (onboard) {
    const seen = () => { local.set("pf:onboarded", 1); onboard.hidden = true; };
    onboard.hidden = !!local.get("pf:onboarded");
    $("onboard-go").addEventListener("click", () => {
      seen();
      const first = document.querySelector(".card");
      if (first) {
        first.scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth", block: "center" });
        first.classList.add("focused", "first-try");
        const front = first.querySelector(".face.front");
        if (front) front.focus({ preventScroll: true });
        if (front && !front.querySelector(".try-note")) {
          const note = document.createElement("p");
          note.className = "try-note";
          note.textContent = "Guess the pencilled line first, then open this card.";
          front.prepend(note);
        }
      }
    });
    document.addEventListener("click", (ev) => {
      if (!ev.target.closest(".row")) return;
      seen();
      $$(".try-note").forEach((n) => n.remove());
      $$(".first-try").forEach((c) => c.classList.remove("first-try"));
    });
    const again = $("show-onboard");
    if (again) again.addEventListener("click", () => { onboard.hidden = false; onboard.scrollIntoView({ behavior: "smooth", block: "center" }); });
  }

  // Filter row stays folded away until asked for.
  const filterBtn = $("filter-btn"), filterRow = $("filters");
  if (filterBtn && filterRow) filterBtn.addEventListener("click", () => {
    filterRow.hidden = !filterRow.hidden;
    filterBtn.setAttribute("aria-expanded", String(!filterRow.hidden));
  });

  // --------------------------------------------- diagrams, one move at a time
  function stepFigures(root) {
    root.querySelectorAll("figure.fig").forEach((fig) => {
      const parts = Array.from(fig.querySelectorAll("[data-step]"));
      if (parts.length < 2 || fig.querySelector(".fig-nav")) return;
      let at = parts.length - 1;
      const nav = document.createElement("div");
      nav.className = "fig-nav";
      nav.innerHTML = '<button type="button">Step through</button><span aria-live="polite"></span>';
      const btn = nav.firstChild, count = nav.lastChild;
      const draw = () => {
        parts.forEach((p, i) => { p.style.visibility = i <= at ? "visible" : "hidden"; });
        const all = at === parts.length - 1;
        btn.textContent = all ? "Step through" : "Next";
        count.textContent = all ? "" : `${at + 1} of ${parts.length}`;
      };
      btn.addEventListener("click", () => { at = at === parts.length - 1 ? 0 : at + 1; draw(); });
      fig.append(nav);
    });
  }
  stepFigures(document);

  // ------------------------------------------------------------ cards
  const allCards = $$(".card");

  // ------------------------------------------- continue where you left off
  // The last card you opened is kept per deck (pf:<slug>:last) and across decks (pf:last, read by the library).
  const deckTitle = (document.querySelector(".masthead h1") || {}).textContent || "";
  function remember(card) {
    if (!card || !card.dataset.id) return;
    const n = allCards.indexOf(card) + 1, id = card.dataset.id;
    const qEl = (card.querySelector(".q") || card).cloneNode(true);
    qEl.querySelectorAll(".fmt").forEach((f) => f.remove());               // the "Did you know?" chip is not part of the question
    const q = qEl.textContent.replace(/\s+/g, " ").trim().slice(0, 90);
    const at = { id, n, total: allCards.length, q, t: Date.now() };
    local.set(K("last"), at);
    local.set("pf:last", Object.assign({ slug, title: deckTitle.trim() }, at));
  }
  function goToCard(id) {
    const card = document.getElementById("card-" + id);
    if (!card) return;
    if (typeof setView === "function") setView("cards", false);
    setOpen(card, true);
    syncToggle(card.closest(".section"));
    card.scrollIntoView({ block: "center", behavior: reduceMotion ? "auto" : "smooth" });
    const row = card.querySelector(".row"); if (row) row.focus({ preventScroll: true });
  }
  const resume = $("resume");
  if (resume) {
    const last = local.get(K("last"));
    const card = last && document.getElementById("card-" + last.id);
    if (card && last.n > 1 && !location.hash) {
      $("resume-what").textContent = `Card ${last.n} of ${allCards.length} · ${(last.q || "").replace(/^(Did you know\?|Lesson)\s*/, "")}`;
      resume.hidden = false;
      $("resume-go").addEventListener("click", (ev) => { ev.preventDefault(); resume.hidden = true; goToCard(last.id); });
      $("resume-x").addEventListener("click", () => { resume.hidden = true; });
    }
  }
  function setOpen(card, open) {
    card.classList.toggle("open", open);
    const row = card.querySelector(".row");
    if (row) row.setAttribute("aria-expanded", open ? "true" : "false");
  }
  function syncToggle(section) {
    const btn = section && section.querySelector(".toggle");
    if (!btn) return;
    const all = $$(".card:not(.hidden-by-filter)", section);
    const allOpen = all.length > 0 && all.every((c) => c.classList.contains("open"));
    btn.textContent = allOpen ? "Close all" : "Open all";
    btn.setAttribute("aria-pressed", allOpen ? "true" : "false");
  }
  allCards.forEach((card) => {
    const row = card.querySelector(".row");
    const flip = (ev) => {
      if (ev.target.closest("a, button")) return;
      setOpen(card, !card.classList.contains("open"));
      syncToggle(card.closest(".section"));
      if (card.classList.contains("open")) remember(card);
    };
    row.addEventListener("click", flip);
    row.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); flip(ev); }
    });
    row.addEventListener("focus", () => setFocus(card, false));
  });
  $$(".toggle").forEach((btn) => {
    btn.addEventListener("click", () => {
      const section = btn.closest(".section");
      const on = btn.getAttribute("aria-pressed") !== "true";
      $$(".card:not(.hidden-by-filter)", section).forEach((c) => setOpen(c, on));
      syncToggle(section);
    });
  });
  if (location.hash.startsWith("#card-")) {
    const target = document.getElementById(decodeURIComponent(location.hash.slice(1)));
    if (target && target.classList.contains("card")) {
      setOpen(target, true); syncToggle(target.closest(".section"));
      setTimeout(() => target.scrollIntoView({ block: "center" }), 60);   // library "Continue" lands on the card
    }
  }

  // ------------------------------------------------------------ stars
  const starred = new Set(local.get(K("starred")) || []);
  function paintStars() {
    allCards.forEach((c) => {
      const on = starred.has(c.dataset.id);
      c.classList.toggle("starred", on);
      const b = c.querySelector(".star");
      if (b) { b.setAttribute("aria-pressed", on ? "true" : "false"); b.firstElementChild.textContent = on ? "★" : "☆"; }
    });
    const n = $("starred-count");
    if (n) n.textContent = starred.size;
  }
  $$(".star").forEach((b) => b.addEventListener("click", () => {
    const id = b.closest(".card").dataset.id;
    if (starred.has(id)) starred.delete(id); else starred.add(id);
    local.set(K("starred"), Array.from(starred));
    paintStars();
  }));
  paintStars();

  // ------------------------------------------------------------ edits
  const edits = local.get(K("edits")) || {};
  const effective = (id) => Object.assign({}, byId.get(id) || {}, edits[id] || {});
  function paintCard(card) {
    const id = card.dataset.id;
    const e = edits[id];
    card.classList.toggle("edited", !!e);
    if (!e) return;
    const q = card.querySelector(".q"), a = card.querySelector(".a-body");
    if (e.q != null && q) {                              // keep the "Did you know?" / "Lesson" label when the text is edited
      const fmt = q.querySelector(".fmt");
      q.innerHTML = (fmt ? fmt.outerHTML : "") + miniMd(e.q);
    }
    if (e.a != null && a) a.innerHTML = miniMd(e.a);
    let cue = card.querySelector(".front .cue");
    if (e.cue != null) {
      if (!cue && e.cue) { cue = document.createElement("p"); cue.className = "cue"; card.querySelector(".front .turn").before(cue); }
      if (cue) { cue.textContent = e.cue; cue.hidden = !e.cue; }
    }
  }
  function paintEdits() {
    allCards.forEach(paintCard);
    const n = Object.keys(edits).length, bar = $("edits-bar"), note = $("edits-note");
    if (bar) { bar.hidden = n === 0; $("edits-count").textContent = n; }
    if (note) { note.hidden = n === 0; $("edits-note-count").textContent = n; }
  }
  paintEdits();

  const editor = $("editor");
  let editing = null;
  let lastField = null;
  ["ed-q", "ed-a"].forEach((id) => { const el = $(id); if (el) el.addEventListener("focus", () => { lastField = el; }); });
  const boldBtn = $("ed-bold");
  if (boldBtn) {
    boldBtn.addEventListener("mousedown", (ev) => ev.preventDefault());
    boldBtn.addEventListener("click", () => {
      const el = lastField || $("ed-a");
      const a = el.selectionStart, b = el.selectionEnd, v = el.value;
      if (a === b) { el.focus(); return; }
      const sel = v.slice(a, b);
      if (v.slice(a - 2, a) === "**" && v.slice(b, b + 2) === "**") {       // already bold: unbold
        el.value = v.slice(0, a - 2) + sel + v.slice(b + 2);
        el.focus(); el.setSelectionRange(a - 2, b - 2);
        return;
      }
      const plain = sel.replace(/\*\*/g, "");
      const wrapped = sel.includes("**") ? plain : `**${plain}**`;    // mixed: clear bold; plain: add it
      el.value = v.slice(0, a) + wrapped + v.slice(b);
      el.focus(); el.setSelectionRange(a, a + wrapped.length);
    });
  }
  function openEditor(card) {
    editing = card;
    const c = effective(card.dataset.id);
    const sec = card.closest(".section"), h = sec && sec.querySelector("h2");
    $("editor-no").textContent = h ? `· ${h.textContent.replace(/\s+/g, " ").trim()}` : "";
    $("ed-q").value = c.q || ""; $("ed-cue").value = c.cue || ""; $("ed-a").value = c.a || "";
    $("ed-revert").hidden = !edits[card.dataset.id];
    editor.hidden = false;
    dialogs(1);
    $("ed-q").focus();
    lastField = $("ed-q");
  }
  function closeEditor() { editor.hidden = true; dialogs(-1); if (editing) editing.querySelector(".row").focus({ preventScroll: true }); editing = null; }
  $$(".edit").forEach((b) => b.addEventListener("click", () => openEditor(b.closest(".card"))));
  if (editor) {
    $("editor-form").addEventListener("submit", (ev) => {
      ev.preventDefault();
      const id = editing.dataset.id, orig = byId.get(id) || {};
      const next = { q: $("ed-q").value.trim(), cue: $("ed-cue").value.trim(), a: $("ed-a").value.trim() };
      if (next.q === (orig.q || "").trim() && next.cue === (orig.cue || "").trim() && next.a === (orig.a || "").trim()) delete edits[id];
      else edits[id] = next;
      local.set(K("edits"), edits);
      paintEdits();
      setOpen(editing, true);
      closeEditor();
    });
    $("ed-cancel").addEventListener("click", closeEditor);
    $("ed-revert").addEventListener("click", () => {
      delete edits[editing.dataset.id];
      local.set(K("edits"), edits);
      location.hash = "card-" + editing.dataset.id;
      location.reload();
    });
    editor.addEventListener("click", (ev) => { if (ev.target === editor) closeEditor(); });
  }
  const dl = $("download-edits");
  if (dl) dl.addEventListener("click", () => {
    const deck = readJSON("deck-json", null);
    if (!deck) return;
    (deck.sections || []).forEach((s) => (s.cards || []).forEach((c) => {
      const e = edits[c.id];
      if (e) { c.q = e.q; c.a = e.a; if (e.cue) c.cue = e.cue; else delete c.cue; }
    }));
    const blob = new Blob([JSON.stringify(deck, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = "deck.json"; a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  });
  function download(name, text, type) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([text], { type }));
    a.download = name; a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  const dmd = $("download-md");
  if (dmd) dmd.addEventListener("click", () => {
    const deck = readJSON("deck-json", {});
    const lines = [`# ${deck.title || "Flashcards"}`, ""];
    (deck.sections || []).forEach((s) => {
      lines.push(`## ${s.title}`, "");
      const keyIdeas = (s.notes || []).filter((n) => typeof n === "string" && n.trim());
      keyIdeas.forEach((n) => lines.push(`- ${n.trim()}`));
      if (keyIdeas.length) lines.push("");
      (s.cards || []).forEach((c) => {
        const e = effective(c.id);
        const fmt = c.format === "fact" ? "Did you know? " : c.format === "lesson" ? "Lesson: " : "";
        lines.push(`### ${starred.has(c.id) ? "★ " : ""}${fmt}${(e.q || "").trim()}`, "");
        if (e.cue) lines.push(`→ _${e.cue.replace(/_/g, "")}_`);
        lines.push("", (e.a || "").trim().split("\n").map((l) => "> " + l).join("\n"), "");
        const mine = (myNotes[c.id] || "").trim();
        if (mine) lines.push("**My note:** " + mine.replace(/\n+/g, " "), "");
      });
    });
    download("my-flashcards.md", lines.join("\n"), "text/markdown");
  });
  const reset = $("reset-edits");
  if (reset) reset.addEventListener("click", () => { local.set(K("edits"), {}); location.reload(); });


  // ------------------------------------------------------- your notes
  const myNotes = local.get(K("mynotes")) || {};
  function paintNotes() {
    allCards.forEach((c) => {
      const t = (myNotes[c.dataset.id] || "").trim();
      const box = c.querySelector(".my-note"), btn = c.querySelector(".note-btn");
      if (box) { box.hidden = !t; box.querySelector(".my-note-text").innerHTML = t ? miniMd(t) : ""; }
      if (btn) btn.textContent = t ? "edit note" : "note";
      c.classList.toggle("has-note", !!t);
    });
  }
  paintNotes();
  const noteEd = $("note-editor");
  let noting = null;
  function openNote(card) {
    noting = card;
    const h = card.querySelector(".q");
    $("note-no").textContent = h ? "· " + h.textContent.replace(/\s+/g, " ").trim().slice(0, 80) : "";
    $("note-text").value = myNotes[card.dataset.id] || "";
    $("note-delete").hidden = !myNotes[card.dataset.id];
    noteEd.hidden = false;
    dialogs(1);
    $("note-text").focus();
  }
  function closeNote() { noteEd.hidden = true; dialogs(-1); if (noting) noting.querySelector(".row").focus({ preventScroll: true }); noting = null; }
  function saveNote(text) {
    const id = noting.dataset.id, t = (text || "").trim();
    if (t) myNotes[id] = t; else delete myNotes[id];
    local.set(K("mynotes"), myNotes);
    paintNotes();
    setOpen(noting, true);
    closeNote();
  }
  if (noteEd) {
    $$(".note-btn").forEach((b) => b.addEventListener("click", () => openNote(b.closest(".card"))));
    $("note-form").addEventListener("submit", (ev) => { ev.preventDefault(); saveNote($("note-text").value); });
    $("note-cancel").addEventListener("click", closeNote);
    $("note-delete").addEventListener("click", () => saveNote(""));
    noteEd.addEventListener("click", (ev) => { if (ev.target === noteEd) closeNote(); });
  }

  // ------------------------------------------------- cards / notes view
  const viewBtns = $$(".view-btn");
  function setView(v, remember) {
    const notes = v === "notes";
    document.body.classList.toggle("view-notes", notes);
    viewBtns.forEach((b) => { const on = b.dataset.view === v; b.classList.toggle("on", on); b.setAttribute("aria-pressed", on ? "true" : "false"); });
    allCards.forEach((c) => { const row = c.querySelector(".row"); if (row) { row.tabIndex = notes ? -1 : 0; row.setAttribute("aria-expanded", notes || c.classList.contains("open") ? "true" : "false"); } });
    if (remember) local.set(K("view"), v);
  }
  viewBtns.forEach((b) => b.addEventListener("click", () => setView(b.dataset.view, true)));
  setView(local.get(K("view")) === "notes" ? "notes" : "cards", false);

  // ------------------------------------------- keyboard focus (j / k)
  let focusIdx = -1;
  function visibleCards() { return allCards.filter((c) => !c.classList.contains("hidden-by-filter") && !c.closest(".hidden-by-filter")); }
  function setFocus(card, scroll) {
    allCards.forEach((c) => c.classList.remove("focused"));
    if (!card) return;
    card.classList.add("focused");
    focusIdx = visibleCards().indexOf(card);
    if (scroll) {
      card.querySelector(".row").focus({ preventScroll: true });
      card.scrollIntoView({ block: "center", behavior: reduceMotion ? "auto" : "smooth" });
    }
  }

  // -------------------------------------------------- jump to section
  const jump = $("jump");
  if (jump) jump.addEventListener("change", () => {
    const s = jump.value && $(jump.value);
    if (s) s.scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth" });
    jump.value = "";
  });

  // ------------------------------------------- search + kind filter
  const search = $("search");
  let kindFilter = "";
  function applyFilter() {
    const q = (search && search.value || "").trim().toLowerCase();
    let shown = 0;
    allCards.forEach((c) => {
      const text = c.textContent.toLowerCase().replace(/\s+/g, " ");
      const kindOk = !kindFilter || (kindFilter === "starred" ? starred.has(c.dataset.id) : c.dataset.kind === kindFilter);
      const ok = kindOk && (!q || text.includes(q));
      c.classList.toggle("hidden-by-filter", !ok);
      if (ok) shown++;
    });
    $$(".section").forEach((s) => {
      const vis = $$(".card:not(.hidden-by-filter)", s).length;
      s.classList.toggle("hidden-by-filter", !vis);
      const count = s.querySelector(".count");
      if (count) {
        const total = +count.dataset.total;
        count.textContent = vis === total ? `${total} card${total === 1 ? "" : "s"}` : `${vis} of ${total} cards`;
      }
      syncToggle(s);
    });
    const empty = $("empty-search");
    if (empty) {
      empty.hidden = shown > 0;
      const chip = document.querySelector(`.chip[data-kind="${kindFilter}"]`);
      const where = kindFilter && chip ? ` in “${chip.textContent.replace(/\d+$/, "").trim()}”` : "";
      $("empty-msg").textContent = q ? `No cards match “${search.value.trim()}”${where}.` : `No cards${where} yet.`;
    }
  }
  function setKind(kind) {
    kindFilter = kind;
    $$(".chip").forEach((c) => c.classList.toggle("on", (c.dataset.kind || "") === kind));
    const fb = $("filter-btn"), chip = document.querySelector(`.chip[data-kind="${kind}"]`);
    if (fb) { fb.textContent = kind && chip ? `Filter: ${chip.textContent.replace(/\d+\s*$/, "").replace("★", "").trim()}` : "Filter"; fb.classList.toggle("on", !!kind); }
    applyFilter();
    if (typeof refreshLink === "function") refreshLink();
  }
  if (search) search.addEventListener("input", applyFilter);
  $$(".chip").forEach((chip) => chip.addEventListener("click", () => {
    setKind(chip.dataset.kind || "");
    if (filterRow && filterBtn && window.matchMedia("(max-width: 700px)").matches) { filterRow.hidden = true; filterBtn.setAttribute("aria-expanded", "false"); }
    const first = document.querySelector(".section:not(.hidden-by-filter)");
    const bar = $("toolbar");
    if (first && bar && first.getBoundingClientRect().top < bar.offsetHeight) first.scrollIntoView({ behavior: "smooth" });
  }));
  const clear = $("clear-filters");
  if (clear) clear.addEventListener("click", () => { if (search) search.value = ""; setKind(""); });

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
  const store = { get: (id) => local.get(K(id)), set: (id, v) => local.set(K(id), v) };
  const fresh = () => ({ n: 0, ease: 2.5, interval: 0, due: 0 });
  const isDue = (item, now) => !item || (item.due || 0) <= now;
  const again = (it, now) => ({ n: 0, ease: Math.max(1.3, (it.ease || 2.5) - 0.2), interval: 0, due: now });
  function good(it, now) {
    const interval = it.n >= 1 ? Math.max(1, Math.round((it.interval || 1) * (it.ease || 2.5))) : 1;
    return { n: (it.n || 0) + 1, ease: (it.ease || 2.5) + 0.1, interval, due: now + interval * DAY };
  }
  const NEW_PER_DAY = 20;
  const today = () => new Date().toDateString();
  const newToday = () => { const v = local.get(K("newday")); return v && v.d === today() ? v.n : 0; };
  const bumpNew = (d) => local.set(K("newday"), { d: today(), n: Math.max(0, newToday() + d) });
  // Due today = cards you've seen that are due again, plus up to 20 brand-new ones.
  const inFilter = (c) => !kindFilter || (kindFilter === "starred" ? starred.has(c.id) : c.kind === kindFilter);
  const dueCards = () => {
    const now = Date.now(), seen = [], fresh_ = [];
    cards.filter(inFilter).forEach((c) => { const it = store.get(c.id); if (!it) fresh_.push(c); else if (isDue(it, now)) seen.push(c); });
    return seen.concat(fresh_.slice(0, Math.max(0, NEW_PER_DAY - newToday())));
  };
  const unseen = () => cards.filter((c) => !store.get(c.id)).length;
  function nextDueText() {
    const now = Date.now(), dues = cards.map((c) => store.get(c.id)).filter((it) => it && it.due > now).map((it) => it.due).sort((a, b) => a - b);
    if (!dues.length) return "";
    const days = (t) => Math.max(1, Math.round((t - now) / DAY));
    const first = days(dues[0]), sameDay = dues.filter((t) => days(t) === first).length;
    const when = first === 1 ? "tomorrow" : `in ${first} days`;
    return `Next up: ${sameDay} card${sameDay === 1 ? "" : "s"} ${when}.`;
  }

  const link = $("review-link");
  const review = $("review");
  function refreshLink() {
    const n = dueCards().length;
    if (link) { link.textContent = cards.length ? (n ? `Review ${n} today` : "All caught up") : "Review"; link.title = `${unseen()} cards you haven't met yet; up to ${NEW_PER_DAY} new ones a day`; }
  }
  refreshLink();

  let queue = [], current = null, revealed = false, done = 0, total = 0, last = null, practise = false;
  function show() {
    revealed = false;
    const q = $("review-q"), a = $("review-a"), cue = $("review-cue"), stamp = $("review-stamp"), card = $("review-card");
    $("review-again").hidden = true;
    $("review-good").hidden = true;
    a.hidden = true;
    $("review-links").hidden = true;
    $("review-said").hidden = true;
    if ($("review-fig")) $("review-fig").innerHTML = "";
    $("review-undo").hidden = !last;
    $("review-fill").style.width = total ? `${(100 * done) / total}%` : "100%";
    card.style.animation = "none"; void card.offsetWidth; card.style.animation = "";
    const finished = $("review-finished"), cardWrap = $("review-card");
    if (!current) {
      $("review-progress").textContent = `${done} reviewed`;
      $("review-section").textContent = "Done for today";
      $("review-note").textContent = "";
      stamp.hidden = true; cue.textContent = ""; a.hidden = true;
      const left = unseen(), nd = nextDueText();
      q.innerHTML = "";
      const msg = $("review-done-msg");
      if (msg) {
        msg.textContent = (nd ? nd + " " : "You're all caught up for now. ") +
          (left && !practise ? `${left} new cards will join the pile, ${NEW_PER_DAY} a day.` : "");
      }
      if (finished) finished.hidden = false;
      if (cardWrap) cardWrap.hidden = true;
      $("review-reveal").hidden = true;
      return;
    }
    if (finished) finished.hidden = true;
    if (cardWrap) cardWrap.hidden = false;
    const c = effective(current.id);
    $("review-progress").innerHTML = `Card ${done + 1} of ${done + queue.length + 1} <span class="review-today">· ${practise ? "extra practice" : "today's pile"}</span>`;
    $("review-section").textContent = (current.format_label ? current.format_label + " · " : "") + (current.section || "");
    $("review-reveal").firstChild.textContent = "Reveal ";
    stamp.hidden = !current.label; stamp.textContent = current.label || "";
    stamp.className = `stamp k-${current.kind}`;
    q.innerHTML = edits[current.id] ? miniMd(c.q) : current.q_html;
    cue.textContent = c.cue || "";
    a.innerHTML = edits[current.id] ? miniMd(c.a) : current.a_html;
    typeset(q); typeset(a);
    $("review-reveal").hidden = false;
    $("review-reveal").focus({ preventScroll: true });
  }
  function reveal() {
    if (!current || revealed) return;
    revealed = true;
    $("review-a").hidden = false;
    const links = $("review-links"), dom = document.getElementById("card-" + current.id);
    const ts = dom && dom.querySelector(".card-ts");
    links.innerHTML = (ts ? `<a href="${esc(ts.href)}" target="_blank" rel="noopener">${esc(ts.textContent)}</a> · ` : "") + `<a href="how.html#card=${encodeURIComponent(current.id)}">why this card?</a>`;
    links.hidden = false;
    const rf = $("review-fig");
    if (rf) { rf.innerHTML = current.fig_html || ""; stepFigures(rf); }
    const mine = (myNotes[current.id] || "").trim();
    if (mine) { $("review-a").insertAdjacentHTML("beforeend", `<p class="review-mine"><b>Your note:</b> ${esc(mine)}</p>`); }
    const said = $("review-said");
    if (current.quote) {
      said.innerHTML = `<span class="said-label">In the episode, ${esc(current.quote.ts)}</span>“${current.quote.text.replace(/[&<>]/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[ch]))}”`;
      said.hidden = false;
    }
    $("review-reveal").hidden = true;
    $("review-again").hidden = false;
    $("review-good").hidden = false;
    $("review-good").focus({ preventScroll: true });
  }
  function grade(fn) {
    if (!current || !revealed) return;
    const prev = store.get(current.id);
    const next = fn(prev || fresh(), Date.now());
    if (!prev && !practise) bumpNew(1);
    last = { card: current, prev, queue: queue.slice(), done, wasNew: !prev && !practise };
    store.set(current.id, next);
    const graded = document.getElementById("card-" + current.id); if (graded) remember(graded);
    $("review-note").textContent = fn === again ? "No problem. It goes back into today's pile, so you'll meet it again before you finish." : `Got it. That card comes back in ${next.interval} day${next.interval === 1 ? "" : "s"}.`;
    if (fn === again) queue.push(current); else done += 1;
    current = queue.shift() || null;
    show();
  }
  function undo() {
    if (!last) return;
    if (last.prev) store.set(last.card.id, last.prev); else { try { localStorage.removeItem(K(last.card.id)); } catch (_) { /* private mode */ } }
    if (last.wasNew) bumpNew(-1);
    queue = last.queue; done = last.done; current = last.card; last = null;
    $("review-note").textContent = "Undone. That card is back.";
    show();
  }
  function open(ev) {
    if (ev) ev.preventDefault();
    queue = dueCards(); practise = false; last = null;
    if (!queue.length) { queue = cards.filter(inFilter); practise = true; } // nothing due: practise everything
    const firstNew = practise ? queue.length : queue.filter((c) => store.get(c.id)).length;
    for (let i = firstNew - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [queue[i], queue[j]] = [queue[j], queue[i]]; }
    $("review-note").textContent = "";
    done = 0; total = queue.length;
    current = queue.shift() || null;
    review.hidden = false;
    dialogs(1);
    document.body.style.overflow = "hidden";
    show();
  }
  function close() {
    if (review.hidden) return;
    review.hidden = true;
    dialogs(-1);
    document.body.style.overflow = "";
    if (location.hash === "#review") history.replaceState(null, "", location.pathname + location.search);
    refreshLink();
  }
  const reviewing = () => review && !review.hidden;
  if (link && review && cards.length) {
    link.addEventListener("click", open);
    $("review-close").addEventListener("click", close);
    $("review-reveal").addEventListener("click", reveal);
    $("review-card").addEventListener("click", reveal);
    $("review-again").addEventListener("click", () => grade(again));
    $("review-good").addEventListener("click", () => grade(good));
    $("review-undo").addEventListener("click", undo);
    const doneDeck = $("review-done-deck"), doneNotes = $("review-done-notes");
    if (doneDeck) doneDeck.addEventListener("click", (e) => { e.preventDefault(); close(); });
    if (doneNotes) doneNotes.addEventListener("click", (e) => { e.preventDefault(); close(); setView("notes", true); });
    if (location.hash === "#review") open();
  }


  // ------------------------------------------------------ phone dock
  const dock = $("dock"), bar = document.querySelector(".masthead .bar");
  if (dock && bar && "IntersectionObserver" in window) {
    new IntersectionObserver((es) => document.body.classList.toggle("bar-away", !es[0].isIntersecting)).observe(bar);
    const dr = $("dock-review"), dv = $("dock-view");
    const sync = () => {
      if (dr && link) dr.textContent = link.textContent;
      if (dv) dv.textContent = document.body.classList.contains("view-notes") ? "Cards" : "Notes";
    };
    sync();
    if (dr) dr.addEventListener("click", () => { if (link && cards.length) { open(); } });
    if (dv) dv.addEventListener("click", () => { setView(document.body.classList.contains("view-notes") ? "cards" : "notes", true); sync(); window.scrollTo({ top: 0 }); });
    $("dock-top").addEventListener("click", () => window.scrollTo({ top: 0, behavior: reduceMotion ? "auto" : "smooth" }));
    new MutationObserver(sync).observe(link || dock, { childList: true, characterData: true, subtree: true });
    new MutationObserver(sync).observe(document.body, { attributes: true, attributeFilter: ["class"] });
  }

  // ------------------------------------------------------ first-run tour
  // Interactive: step 1 waits until you actually open a card. Shown once per browser.
  const tour = $("tour");
  const TOUR_KEY = "pf:tour:v1";
  let tourAt = -1, tourTarget = null;
  const firstOf = (sel) => document.querySelector(sel);
  const steps = [
    { title: "Tap a card to open it", body: "Each card is one idea from the talk. Think about it for a second, then tap to see the explanation, the speaker's own words and a link to that moment.", target: () => firstOf(".card .row"), waitFor: "open" },
    { title: "Not everything is a question", body: "“Did you know?” cards hold surprising facts. “Lesson” cards hold the big takeaways. Questions make you think about how and why.", target: () => firstOf(".card.f-fact .row, .card.f-lesson .row"), skipIfMissing: true },
    { title: "Add your own note", body: "Jot down a doubt, an example or where you'd use it. Notes stay in this browser and come with you in the Markdown download.", target: () => firstOf(".card.open .note-btn") || firstOf(".note-btn") },
    { title: "Read it as notes", body: "Switch to Notes to see every idea at once, with the key ideas for each topic. Press N to flip between views.", target: () => firstOf(".views") },
    { title: "Come back to review", body: "flash brings cards back right before you'd forget: tomorrow, then in longer gaps. Press R any time. That's it, enjoy the deck.", target: () => $("review-link"), last: true },
  ];
  const tourOpen = () => !!tour && !tour.hidden;
  function placeTour() {
    if (!tourOpen()) return;
    if (window.matchMedia("(max-width: 700px)").matches || !tourTarget) { tour.style.top = ""; tour.style.left = ""; tour.classList.add("docked"); return; }
    tour.classList.remove("docked");
    const r = tourTarget.getBoundingClientRect(), w = tour.offsetWidth, h = tour.offsetHeight;
    let top = r.bottom + 12;
    if (top + h > window.innerHeight - 12) top = Math.max(12, r.top - h - 12);
    const left = Math.min(window.innerWidth - w - 12, Math.max(12, r.left));
    tour.style.top = top + "px"; tour.style.left = left + "px";
  }
  const stepVisible = (x) => !x.skipIfMissing || !!x.target();
  function showStep(i) {
    if (tourTarget) tourTarget.classList.remove("tour-target");
    while (i < steps.length && !stepVisible(steps[i])) i++;
    if (i >= steps.length) { endTour(); return; }
    tourAt = i;
    const st = steps[i];
    tourTarget = st.target();
    $("tour-step").textContent = `${steps.slice(0, i + 1).filter(stepVisible).length} of ${steps.filter(stepVisible).length}`;
    $("tour-title").textContent = st.title;
    $("tour-body").textContent = st.body;
    const next = $("tour-next");
    const waiting = st.waitFor === "open" && !document.querySelector(".card.open");
    next.textContent = st.last ? "Done" : waiting ? "Open a card to continue" : "Next";
    next.disabled = waiting;
    tour.hidden = false;
    if (tourTarget) {
      tourTarget.classList.add("tour-target");
      tourTarget.scrollIntoView({ block: "center", behavior: reduceMotion ? "auto" : "smooth" });
    }
    placeTour();
    setTimeout(placeTour, reduceMotion ? 0 : 400);
  }
  function endTour() {
    if (!tour) return;
    if (tourTarget) tourTarget.classList.remove("tour-target");
    tour.hidden = true; tourAt = -1; tourTarget = null;
    local.set(TOUR_KEY, 1);
  }
  if (tour && allCards.length) {
    $("tour-next").addEventListener("click", () => { if (steps[tourAt] && steps[tourAt].last) endTour(); else showStep(tourAt + 1); });
    $("tour-skip").addEventListener("click", endTour);
    document.addEventListener("click", (ev) => {
      if (tourAt === 0 && ev.target.closest(".card .row")) setTimeout(() => { if (document.querySelector(".card.open")) showStep(1); }, 60);
    });
    window.addEventListener("resize", placeTour);
    window.addEventListener("scroll", placeTour, { passive: true });
    const againBtn = $("tour-again");
    if (againBtn) againBtn.addEventListener("click", () => { setView("cards", true); showStep(0); });
    // First visit, or any visit to ...index.html#tour (handy for showing someone around).
    const wantTour = location.hash === "#tour";
    if (wantTour) history.replaceState(null, "", location.pathname + location.search);
    if (wantTour || (!local.get(TOUR_KEY) && location.hash !== "#review")) setTimeout(() => { setView("cards", false); showStep(0); }, 500);
  } else if ($("tour-again")) { $("tour-again").hidden = true; }

  // ------------------------------------------------------ cheatsheet
  const keysDlg = $("keys");
  function toggleKeys() {
    if (!keysDlg) return;
    const show = keysDlg.hidden;
    keysDlg.hidden = !show;
    dialogs(show ? 1 : -1);
    if (show) $("keys-close").focus();
  }
  if (keysDlg) {
    $("keys-close").addEventListener("click", toggleKeys);
    keysDlg.addEventListener("click", (ev) => { if (ev.target === keysDlg) toggleKeys(); });
    const kb = $("keys-btn"); if (kb) kb.addEventListener("click", toggleKeys);
  }

  // ------------------------------------------------------ keyboard
  document.addEventListener("keydown", (ev) => {
    if (keysDlg && !keysDlg.hidden) { if (ev.key === "Escape" || ev.key === "?") toggleKeys(); return; }
    if (editor && !editor.hidden) { if (ev.key === "Escape") closeEditor(); return; }
    if (noteEd && !noteEd.hidden) { if (ev.key === "Escape") closeNote(); return; }
    if (tourOpen() && ev.key === "Escape") { endTour(); return; }
    if (reviewing()) {
      if (ev.key === "Escape") { close(); return; }
      if (ev.key === " " || ev.code === "Space") { ev.preventDefault(); reveal(); return; }
      if (ev.key === "1") grade(again);
      if (ev.key === "2") grade(good);
      if (ev.key === "u" || ev.key === "U") undo();
      return;
    }
    const typing = ev.target.closest && ev.target.closest("input, textarea, select");
    if (typing) { if (ev.key === "Escape") ev.target.blur(); return; }
    if (ev.metaKey || ev.ctrlKey || ev.altKey) return;
    if (ev.key === "/" && search) { ev.preventDefault(); search.focus(); search.select(); return; }
    if (ev.key === "?") { toggleKeys(); return; }
    if ((ev.key === "r" || ev.key === "R") && link && cards.length) { open(); return; }
    if ((ev.key === "n" || ev.key === "N") && viewBtns.length) { setView(document.body.classList.contains("view-notes") ? "cards" : "notes", true); return; }
    if (ev.key === "j" || ev.key === "k") {
      const list = visibleCards();
      if (!list.length) return;
      const i = Math.max(0, Math.min(list.length - 1, focusIdx + (ev.key === "j" ? 1 : -1)));
      setFocus(list[focusIdx < 0 ? 0 : i], true);
    }
  });
})();
