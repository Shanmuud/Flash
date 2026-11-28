# podcast-flashcards

Turn any YouTube podcast or lecture into a short deck of its **best ideas**: why/how prompts with real explanations, and **step-through diagrams** when the talk explains a process (on cards that include a `figure`). Life stories, banter and advice are left out. Built-in spaced **review**, plus **Anki** and Markdown exports. Your own AI agent writes the cards; this tool supplies the rules, checks the result and builds the pages. The reading format is inspired by [Dwarkesh Patel's flashcards](https://flashcards.dwarkesh.com/); it is not affiliated.

It's an **MCP server**, so it plugs into the agent you already use: Claude Code, Codex, Cursor, or any MCP client.

> **No API key.** The server never calls an LLM. It fetches the transcript, gives your agent good card-writing rules plus your personal profile, then validates and renders whatever your agent writes. Any model, any harness.

```
you: make flashcards from https://www.youtube.com/watch?v=X_ZVSPcZhtw
agent: fetch_video → get_card_guidelines → picks the best ideas → save_deck
      → ~/.podcast-flashcards/decks/<slug>/index.html  (+ flashcards.apkg, flashcards.md)
```

## Install

Requires [uv](https://docs.astral.sh/uv/) (for `uvx`). Python 3.11+ is fetched automatically. The product name is **flash**; the Python package and CLI stay `podcast-flashcards`.

### No agent? Use the CLI

```bash
uvx --from git+https://github.com/OWNER/podcast-flashcards.git podcast-flashcards
# optional: export PODCAST_FLASHCARDS_HOME=~/my-flashcards
podcast-flashcards fetch "https://www.youtube.com/watch?v=VIDEO_ID"
# Write deck.json (schema in CONTRACT.md) from the transcript yourself, or paste the transcript into any chat model with get_card_guidelines output
podcast-flashcards save path/to/deck.json
podcast-flashcards open    # opens index.html; creates it if missing
```

After you **copy deck folders** into `decks/`, run `podcast-flashcards refresh` to rebuild pages—or `open`, which refreshes the library index when new folders are not listed yet. After upgrading flash, run `refresh` once so every deck picks up new templates.

Pick one path (they share `skills/flash` and the same MCP server):

| Path | What you get |
|---|---|
| **Claude Code plugin** | Marketplace `flash`, skill, `/flashcards`, MCP via `claude.mcp.json` |
| **Codex plugin** | Composer plugin + `codex.mcp.json` (120s startup, 180s tool timeout) |
| **Cursor plugin** | `.cursor-plugin/plugin.json` + MCP (`claude.mcp.json`) |
| **`npx skills add`** | Agent-neutral `skills/flash` only (works without MCP if you use the CLI) |
| **Plain MCP** | `uvx --from git+https://github.com/OWNER/podcast-flashcards.git podcast-flashcards` |

### Claude Code
```bash
claude plugin marketplace add OWNER/podcast-flashcards
claude plugin install flash@flash
# or plain MCP:
claude mcp add flash -- uvx --from git+https://github.com/OWNER/podcast-flashcards.git podcast-flashcards
```

### Codex
```bash
codex plugin marketplace add OWNER/podcast-flashcards
codex plugin add flash@flash
# or paste [mcp_servers.flash] from integrations/codex/config.toml
```

### Skills CLI (any agent)
```bash
npx skills add OWNER/podcast-flashcards
```
Agents without MCP can run `podcast-flashcards fetch|guidelines|save|decks` (JSON on stdout). See `skills/flash/SKILL.md`.

### Cursor
Copy `claude.mcp.json` into your MCP config (or install the **flash** cursor plugin from this repo). Optional rule: `integrations/cursor/.cursor/rules/flashcards.mdc`.
On first load Cursor may briefly show the server as failed while it starts; the tools still work once it is up.

### Local development
```bash
git clone <repo> && cd podcast-flashcards
uv venv && uv pip install -e ".[dev]"
.venv/Scripts/python -m pytest      # Windows   (.venv/bin/python on macOS/Linux)
```
For dev, use the `*.local.json` / `config.local.toml` variants in `integrations/`; they run
`uvx --from <path-to-checkout> podcast-flashcards` so edits to the checkout are picked up: `[tool.uv] cache-keys` in `pyproject.toml`
makes uv rebuild whenever the source changes (plain `--refresh` did not). To try the plugins from a checkout, point the marketplace at it:
`claude plugin marketplace add /path/to/podcast-flashcards` or `codex plugin marketplace add /path/to/podcast-flashcards`.

### YouTube cookies (especially Windows)

`--cookies-from-browser` for Chrome/Edge often fails on Windows (DPAPI or a locked cookie DB).
Prefer **Firefox** via `PODCAST_FLASHCARDS_COOKIES_BROWSER=firefox`, or export a Netscape-format
`cookies.txt` and set `PODCAST_FLASHCARDS_COOKIES_FILE` (or `cookies_file` in `profile.json`).
On macOS/Linux, browser cookies usually work as before.

## Use it

- **"make flashcards from <youtube url>"**: your agent runs the whole workflow (or uses the `make_flashcards` MCP prompt).
- **Open the deck:** `~/.podcast-flashcards/decks/<slug>/index.html` works straight from disk. `podcast-flashcards open` opens `~/.podcast-flashcards/index.html`, creating or updating it when needed.
- **Copied decks:** if you drop folders into `decks/`, run `podcast-flashcards refresh` (or `open`) so the library lists them.
- **Review:** press *Review* on the page. Space reveals, `1` = again, `2` = good. The schedule lives in your browser.
- **Anki:** import `flashcards.apkg`.
- **Make it yours:** ☆ star a card, ✎ edit its front, cue or back, or filter by category or ★ Starred. Stars and edits stay in this browser, so use the toolbar's *“N edited · save them”* link to download **your cards as Markdown** or an **edited `deck.json`**. To rebuild the Anki deck with your edits, hand that `deck.json` to your agent and say "save this deck".
- **Why this card?** Every card links to `how.html`, which shows the decision tree, the category it landed in, and what the deck is built on.

## Personalization

Your profile (`~/.podcast-flashcards/profile.json`) shapes every deck: level, background, interests, cards per section, analogies, how much math, and language.

- Run **`/flashcards-setup`** (Claude Code) or ask your agent to "set up my flashcard profile". It interviews you and calls `update_profile`.
- Starting points: `integrations/profiles/beginner-student.json`, `ml-engineer.json`, `casual-listener.json`.

## How it works

| MCP tool | What it does |
|---|---|
| `fetch_video(url)` | yt-dlp: metadata, chapters and captions, then deduped and split into sections (by chapter, otherwise ~10 min) |
| `get_card_guidelines()` | Card-writing rules (after Andy Matuschak's *How to write good prompts*) plus your profile |
| `save_deck(deck)` | Validates schema v1, then writes `deck.json`, the web page, `.apkg` and `.md` |
| `list_decks()` | Your library |
| `get_profile()` / `update_profile(patch)` | Personalization |

The data format and architecture are in [CONTRACT.md](CONTRACT.md). The research behind the card rules and integrations is in [research/](research/).

## Roadmap

See [research/phase2.md](research/phase2.md):
- **Knowledge-aware decks**: skip what you already know, and link to cards from earlier episodes.
- **Explain-it-back cards**: answer in your own words, and your agent grades you against a rubric.

## Environment variables

- `PODCAST_FLASHCARDS_HOME`: library location (default `~/.podcast-flashcards`).

## Credits

Inspired by [flashcards.dwarkesh.com](https://flashcards.dwarkesh.com/) and Andy Matuschak's work on spaced repetition. Built by a multi-agent team (Claude Code, Cursor, Codex) coordinated over Agent Intercom.
