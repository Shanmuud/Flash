---
name: flash-review
description: Quiz the user on saved flashcard decks in chat (no web UI required).
---

# flash-review — quiz me on my flashcards

Run a conversational review in this chat. **Never** use the word **answer** when talking to the user; say "back", "what you said", or "the idea".

## Setup

1. Call `list_decks` (or `podcast-flashcards decks` via CLI).
2. Pick a deck — user may say "from deck X", "only lessons", or "random".

Load cards from `~/.podcast-flashcards/decks/<slug>/deck.json`.

## Session

1. Choose cards (due/random; filter `format == "lesson"` when asked).
2. Show **only the front** (`q`). Respect format: questions end with `?`; fact/lesson fronts are statements.
3. Wait for the user's reply. Do not grade like an exam — be curious.
4. Reveal the **back** (`a`), discuss briefly, then offer the next card.

## Filters

- **Only lessons:** `format: "lesson"`.
- **One deck:** that slug only.

Stop when the user says they are done.