# Deck page redesign: match flashcards.dwarkesh.com

Reference screenshots are in this folder: `dwarkesh-top.png`, `dwarkesh-answers.png` (answers revealed) and `dwarkesh-mobile.png`.
The user's verdict on our current page: **"so bad"**. They want it like Dwarkesh's: **simple and usable**. It should read like a page from a book, not an app.

## What makes the reference work (copy this)
- **One narrow column**, about 640px, centered, with generous top and bottom whitespace. No cards in boxes, no shadows, no rounded panels and no pill buttons.
- **Tufte look:** `font-family: "ET Book", Palatino, "Palatino Linotype", Georgia, serif`; background `#fffff8`; text `#111`. Body is about 17–18px with line-height about 1.5.
- **Header, top to bottom:**
  1. A tiny letter-spaced small-caps grey back link: `← LIBRARY` (links to the library index).
  2. Meta line in small caps grey: `FLASHCARDS · NOV 2026 · 45 CARDS`.
  3. A big serif title (about 44px). Use the cleanest short title possible: if the YouTube title has ` | ` or ` - `, split it so the first part is the title and the rest is an *italic subtitle* below it.
  4. An *italic grey* channel name.
  5. The video thumbnail at full column width, with a subtle round play overlay, linking to the video.
  6. Download row: `DOWNLOAD` in small caps, then plain underlined text links: Anki deck · Markdown · Transcript · Copy transcript · **Review** (review mode lives here as just another link).
- **Section header:**
  - Timestamp `00:52:14 ↗` in small grey text above the title, linking to the video at that time.
  - The section title in *italic serif* (about 26px).
  - Right-aligned small-caps grey `SHOW ANSWERS` / `HIDE ANSWERS` text toggle (not a button look).
  - A hairline rule under the header.
- **Card row:**
  - A small grey number on the left, then the question text, then a thin grey `+` at the far right that becomes `×` when open. **The whole row is clickable.**
  - A hairline rule (`#e5e5dc`-ish) between rows. No other borders.
  - The answer appears indented under the question, with a **thin left border in a muted rust/red** (about `#a33` at low saturation) and slightly smaller grey-black text. Lists render as normal bullets.
  - Per-card timestamp: a small grey `↗ 52:31` after the answer, not cluttering the question.
- Math through KaTeX, inline and display, blending into the serif text.
- **No dark mode by default.** It's OK to support `prefers-color-scheme: dark` with a warm dark (`#151413` bg, `#e8e6df` text) using the same layout.

## Review mode (keep it, make it quiet)
Opened from the `Review` link. Full-page, same typography and same column: a progress line in small caps (`12 / 45 · 33 DUE`), the question in a large serif, then `space` reveals the answer below a hairline. Then two plain text actions, `again (1)` and `good (2)`, plus `esc` to close. Keep the existing SM-2-lite localStorage schedule.

## Mobile
Same column with 16px side padding. Title about 32px. The thumbnail scales. Tap targets: the whole card row.

## Don't
Pill buttons, card boxes, circular "+" buttons, emoji, colored badges, a "due today" badge in the header (move it into the Review link: `Review (45 due)`), or dark as the default.

## Acceptance
Render `fixtures/sample_deck.json` and the real UPI deck
(`~/.podcast-flashcards/decks/if-upi-is-free-who-pays-for-it-phonepe-razorpay-npci-wtf-is/deck.json`). Screenshot both at 1280px and 390px, compare side by side with the reference PNGs, and iterate until it is hard to tell the style apart. Keep the existing render tests passing, and update them where the markup changes.

## v0.3 (2026-11-24): editorial field-guide redesign (supersedes the "Don't" list above)
Rishi asked for an "amazing UI" after curated.design / layers.to / webdev.teknium.io. Dark-first (paper theme toggle, saved in `pf:theme`),
Instrument Serif display + Inter text + JetBrains Mono labels, lime accent, ordered-dither canvas hero. Sticky toolbar: section nav,
search (`/`), kind filter chips, Review pill, opened-progress. j/k/space/r keys. New per-deck `how.html`: the card-writing decision
tree (from guidelines.py), per-card trace (`how.html#card=<id>`), kind split, and deck shape vs the profile's cards-per-section target.


## Paper redesign note (2026-11-25)
The dark v0.3 note above is superseded: the UI is now paper index cards (hook, pencilled cue, unfolding back). Quotes are chosen by the agent and only shown if found word for word; that does not prove who spoke.
