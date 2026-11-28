# podcast-flashcards: the build contract

This is the source of truth that both builders work from. **Do not change it without posting in #build and getting an OK from the orchestrator.**

## Product

An MCP server, `podcast-flashcards`, that turns a YouTube video (a podcast or lecture) into a Dwarkesh-style flashcard deck. It works in any MCP harness: Claude Code, Codex, Cursor and others.

**The key design choice: the server never calls an LLM.** The host agent (the user's own Claude, Codex or Cursor) writes the cards. The server:
1. fetches the transcript and chapters,
2. hands the agent the card-writing rules and the user's profile,
3. validates and saves the deck the agent writes,
4. renders the web page, the Anki deck and the Markdown.

So no API key is needed, and it works with any model.

## Stack

- Python ≥ 3.11, packaged with `pyproject.toml` (hatchling), and run with `uvx --from <path> podcast-flashcards` or `pip install -e .`.
- `mcp` (official Python SDK, FastMCP), `yt-dlp`, `genanki`, `jinja2`.
- Web output: static HTML + vanilla JS + KaTeX (CDN) + Mermaid (optional). No build step.
- Tests: `pytest`.

## Layout and ownership

| Path | Owner |
|---|---|
| `src/podcast_flashcards/server.py`: MCP tools and prompts | **opus** (Claude builder) |
| `src/podcast_flashcards/transcript.py`: yt-dlp fetch, VTT parse, chapters | **opus** |
| `src/podcast_flashcards/deck.py`: the Deck model, validation, load/save | **opus** |
| `src/podcast_flashcards/guidelines.py`: card-writing rules (Matuschak) | **opus** |
| `src/podcast_flashcards/profile.py`: user profile load/merge | **opus** |
| `src/podcast_flashcards/export_anki.py`, `export_md.py` | **opus** |
| `pyproject.toml`, `tests/test_core_*.py` | **opus** |
| `src/podcast_flashcards/render.py`: deck.json → HTML site | **opus** (v0.2 redesign; was cursor) |
| `src/podcast_flashcards/templates/`, `src/podcast_flashcards/static/` | **opus** (v0.2 redesign; was cursor) |
| `integrations/claude-code/`, `integrations/codex/`, `integrations/cursor/` | **cursor** |
| `tests/test_render_*.py` | **cursor** |
| `research/` (read-only for builders) | **codex** (researcher) |
| `README.md`, `CONTRACT.md`, `fixtures/` | **orchestrator** |

Shared seam: `server.py` imports `render.render_deck(deck_dict, out_dir) -> Path` (the path of index.html) and `render.render_index(library_dir) -> Path`. Cursor implements those two functions with exactly these signatures.

## Data: `deck.json` (schema v1)

```json
{
  "schema": 1,
  "slug": "eric-jang-alphago",
  "title": "Eric Jang: Building AlphaGo from scratch",
  "video": {"url": "https://www.youtube.com/watch?v=ID", "id": "ID", "channel": "Dwarkesh Patel",
            "duration_s": 7200, "thumbnail": "https://i.ytimg.com/vi/ID/hqdefault.jpg"},
  "created": "2026-11-04",
  "profile_used": "default",
  "sections": [
    {
      "title": "Monte Carlo Tree Search",
      "start_s": 497,
      "cards": [
        {
          "id": "mcts-1",
          "q": "In AlphaZero's PUCT rule, which quantity comes from the network?",
          "a": "The prior $P(s,a)$. $Q$, $N(s)$ and $N(s,a)$ are tree statistics.",
          "kind": "concept",
          "t_s": 530,
          "tags": ["mcts"]
        }
      ]
    }
  ]
}
```

- `kind` is one of `concept | why | how | number | formula | compare | example`.
- `q` and `a` are Markdown strings; `$...$` and `$$...$$` are LaTeX.
- `t_s` (an optional per-card timestamp in seconds) and `tags` are optional. `start_s` is required (use 0 if unknown).
- Card ids are unique within the deck; slugs match `[a-z0-9-]+`.
- `fixtures/sample_deck.json` is the canonical example. Both builders test against it.

## Library on disk

There's a library directory (default `~/.podcast-flashcards/`, overridable with env `PODCAST_FLASHCARDS_HOME`):

```
<home>/profile.json
<home>/decks/<slug>/deck.json
<home>/decks/<slug>/transcript.md
<home>/decks/<slug>/index.html        (render.py)
<home>/decks/<slug>/flashcards.apkg   (export_anki.py)
<home>/decks/<slug>/flashcards.md     (export_md.py)
<home>/index.html                     (render_index: a list of all decks)
```

## MCP surface (server.py)

Tools:
1. `fetch_video(url: str, max_chars_per_section: int = 12000)` returns `{slug, title, video, sections: [{title, start_s, end_s, transcript}], transcript_path}`. It uses YouTube chapters if they exist and otherwise splits into ~10-minute chunks. It caches the transcript at `decks/<slug>/transcript.md`.
2. `get_card_guidelines()` returns the Markdown rules plus the active profile, filled into a short instruction block.
3. `save_deck(deck: dict)` validates against schema v1, writes deck.json and renders all outputs. It returns paths and, if invalid, a list of errors.
4. `list_decks()` returns `{ok, decks: [{slug, title, cards, created, path}]}`, plus a `hint` when the library is empty.
5. `get_profile()` and `update_profile(patch: dict)` read and merge `profile.json`.

Prompt: `make_flashcards(url)` is the full workflow instruction (fetch, then read the guidelines, then write cards section by section, then save_deck, then report the path).

## Profile (`profile.json`)

```json
{
  "name": "default",
  "level": "beginner-intermediate",
  "background": "CS undergrad; knows data structures, some ML",
  "interests": ["AI", "RL", "systems"],
  "cards_per_section": [3, 6],
  "style": {"analogies": true, "include_numbers": true, "math": "when essential"},
  "avoid": ["trivia about guests", "sponsor reads"],
  "language": "en"
}
```

## Definition of done

- `pytest` passes.
- An end-to-end run in Claude Code on a real video produces a page that looks and works like flashcards.dwarkesh.com: sections with timestamp links, "+" to reveal, "Show answers" per section, and Anki/Markdown/transcript downloads. It also has a **Review mode** (one card at a time, Again/Good, local spaced repetition in localStorage).
- Install snippets work for Claude Code, Codex and Cursor.
