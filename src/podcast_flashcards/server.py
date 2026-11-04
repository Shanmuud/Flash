"""The podcast-flashcards MCP server (stdio).

The server never calls an LLM. The host agent (Claude Code, Codex, Cursor, ...)
writes the cards; this server fetches the transcript, hands over the rules and the
user's profile, then validates, saves and renders the deck.

Workflow the host agent follows (also in the make_flashcards prompt):
    fetch_video(url) -> get_card_guidelines() -> write cards per section -> save_deck(deck)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from . import __version__
from . import deck as deckmod
from . import profile as profmod
from . import transcript as tmod
from .export_anki import export_anki
from .export_md import export_md
from .guidelines import render_guidelines

INSTRUCTIONS = """\
podcast-flashcards turns a YouTube video (podcast, lecture, talk) into a spaced-repetition
flashcard deck: a web page with a review mode, an Anki deck and a Markdown file.
YOU write the cards; this server has no model of its own.

Workflow: 1) fetch_video(url)  2) get_card_guidelines()  3) write the cards section by
section, following the guidelines and the user's profile  4) save_deck(deck); if it
returns errors, fix them and call save_deck again  5) give the user the page path.
Use get_profile / update_profile to personalize (level, background, interests, ...).
"""

mcp = FastMCP("podcast-flashcards", instructions=INSTRUCTIONS)


# ---------------------------------------------------------------- helpers
def _source_cache(slug: str) -> Path:
    return deckmod.deck_dir(slug) / "source.json"


def _cached_fetch(url: str, max_chars: int) -> dict | None:
    """A previous fetch_video result for the same video and section size, if any."""
    vid = deckmod.youtube_id(url)
    root = deckmod.decks_dir()
    if not vid or not root.is_dir():
        return None
    for path in root.glob("*/source.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if data.get("video", {}).get("id") == vid and data.get("max_chars_per_section") == max_chars:
            transcript = path.parent / "transcript.md"
            if transcript.exists():
                data["transcript_path"] = str(transcript)
                data["cached"] = True
                return data
    return None


def _file_uri(path: Path) -> str:
    return path.resolve().as_uri()


# ------------------------------------------------------------------ tools
@mcp.tool()
def fetch_video(url: str, max_chars_per_section: int = 12000) -> dict:
    """STEP 1. Fetch a YouTube video's title, metadata, chapters and English transcript.

    Returns {slug, title, video, sections: [{title, start_s, end_s, transcript}],
    transcript_path}. Sections follow the video's chapters (or ~10-minute parts if it
    has none); each transcript has [mm:ss] markers you can use for card timestamps.
    Long chapters are split into "(part k/n)" sections of at most
    max_chars_per_section characters. Results are cached per video.

    Next: call get_card_guidelines(), then write cards for each section.
    """
    max_chars = max(2000, int(max_chars_per_section))
    cached = _cached_fetch(url, max_chars)
    if cached:
        cached["slug"] = deckmod.slugify(cached.get("slug") or cached.get("title") or "")
        return cached
    result = tmod.fetch(url, max_chars=max_chars)  # raises TranscriptError (shown to the agent)
    # Always hand the agent a slug that save_deck accepts (lowercase [a-z0-9-]).
    result["slug"] = deckmod.slugify(result.get("slug") or result.get("title") or "")
    out_dir = deckmod.deck_dir(result["slug"])
    out_dir.mkdir(parents=True, exist_ok=True)
    tpath = out_dir / "transcript.md"
    tpath.write_text(tmod.transcript_markdown(result), encoding="utf-8")
    result["transcript_path"] = str(tpath)
    result["max_chars_per_section"] = max_chars
    _source_cache(result["slug"]).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    result["next_step"] = ("Call get_card_guidelines(), then write "
                           "cards for each section and call save_deck(deck).")
    return result


@mcp.tool()
def get_card_guidelines() -> str:
    """STEP 2. The rules for writing good flashcards, the user's profile (who the cards
    are for: level, background, interests, cards per section, style, language) and the
    exact deck JSON format that save_deck expects. Read it fully before writing cards."""
    return render_guidelines(profmod.load_profile())


@mcp.tool()
def save_deck(deck: dict[str, Any] | str) -> dict:
    """STEP 3. Validate and save the deck you wrote, then build all outputs: deck.json,
    the web page (index.html, with review mode), flashcards.apkg (Anki) and
    flashcards.md, plus the library index of all decks.

    `deck` is the deck.json object described in get_card_guidelines (schema 1): use the
    slug, title and video from fetch_video, and a list of sections with cards.
    Missing schema/created/profile_used/card ids are filled in for you.

    Returns {ok: true, slug, cards, paths, open} on success. On failure it returns
    {ok: false, errors: [...]} and saves nothing: fix exactly those errors and call
    save_deck again with the whole deck.
    """
    if isinstance(deck, str):
        try:
            deck = json.loads(deck)
        except json.JSONDecodeError as e:
            return {"ok": False, "errors": [f"deck: not valid JSON ({e})"]}
    prof = profmod.load_profile()
    data = deckmod.normalize(deck, profile_name=prof.get("name"))
    errors = deckmod.validate(data)
    if errors:
        return {"ok": False, "errors": errors,
                "hint": "Fix these and call save_deck again with the complete deck."}

    deck_json = deckmod.save_deck(data)
    out_dir = deck_json.parent
    paths: dict[str, str] = {"deck_json": str(deck_json)}
    warnings: list[str] = []

    transcript = out_dir / "transcript.md"
    if transcript.exists():
        paths["transcript"] = str(transcript)
    else:
        warnings.append("no transcript.md for this slug (was fetch_video called with this slug?); "
                        "the page's transcript download will be empty")

    for key, fn, name in (("anki", export_anki, "flashcards.apkg"), ("markdown", export_md, "flashcards.md")):
        try:
            paths[key] = str(fn(data, out_dir / name))
        except Exception as e:  # keep going: the other outputs are still useful
            warnings.append(f"{name} export failed: {e}")

    try:
        from . import render  # Cursor's module; imported lazily so the core works without it
    except Exception as e:
        render = None
        warnings.append(f"web page skipped: render module unavailable ({e})")
    if render is not None:
        try:
            paths["html"] = str(render.render_deck(data, out_dir))
        except Exception as e:
            warnings.append(f"web page failed: {e}")
        try:
            paths["library_index"] = str(render.render_index(profmod.home_dir()))
        except Exception as e:
            warnings.append(f"library index failed: {e}")

    result: dict[str, Any] = {"ok": True, "slug": data["slug"], "title": data["title"],
                              "cards": deckmod.count_cards(data),
                              "sections": len(data["sections"]), "paths": paths}
    if "html" in paths:
        result["open"] = _file_uri(Path(paths["html"]))
    if warnings:
        result["warnings"] = warnings
    return result


@mcp.tool()
def list_decks() -> list[dict]:
    """All saved decks, newest first: [{slug, title, cards, created, path}]."""
    return deckmod.list_decks()


@mcp.tool()
def get_profile() -> dict:
    """The user's flashcard profile: name, level, background, interests,
    cards_per_section [min, max], style {analogies, include_numbers, math}, avoid,
    language. Defaults apply until the user changes them."""
    return profmod.load_profile()


@mcp.tool()
def update_profile(patch: dict[str, Any]) -> dict:
    """Merge `patch` into the user's profile and return the full updated profile.
    Only include the keys to change, e.g. {"level": "advanced", "style": {"math": "full"}}.
    Nested objects merge; lists are replaced; null resets a key to its default.
    Valid values: cards_per_section = [min, max] with 1 <= min <= max <= 20;
    style.analogies / style.include_numbers = true|false;
    style.math = "none" | "when essential" | "full"; language is a code like "en".
    Use this when the user tells you about themselves or asks to personalize the cards."""
    return profmod.update_profile(patch)


# ----------------------------------------------------------------- prompt
@mcp.prompt()
def make_flashcards(url: str) -> str:
    """Make a flashcard deck from a YouTube video (the full workflow)."""
    return f"""Make a spaced-repetition flashcard deck from this video: {url}

Use the podcast-flashcards tools:

1. Call `fetch_video` with the URL. It returns the title, the video metadata, and the
   transcript split into sections (chapters), each with [mm:ss] markers.
2. Call `get_card_guidelines` and read it fully: the card-writing rules, the user's
   profile (who the cards are for and how many cards per section), and the deck JSON format.
3. Go through the sections in order. For each one, read its transcript and write the
   cards it deserves (skip sponsor reads and sections with nothing worth remembering).
   Keep the section's title and start_s; set each card's t_s from the [mm:ss] markers
   when you can tell where the idea comes up.
4. Call `save_deck` with the complete deck (schema 1, the slug, title and video from
   fetch_video). If it returns errors, fix exactly those and call it again.
5. Tell the user how many cards you made and give them the `open` link to the page
   (it has a review mode) and the Anki/Markdown paths.
"""


def main(argv: list[str] | None = None) -> None:
    """Console entry point: `podcast-flashcards` runs the MCP server on stdio."""
    args = sys.argv[1:] if argv is None else argv
    if args and args[0] in ("--version", "-V"):
        print(f"podcast-flashcards {__version__}")
        return
    if args and args[0] in ("--help", "-h"):
        print("podcast-flashcards: MCP server (stdio). Add it to your MCP client; "
              f"library: {profmod.home_dir()} (set {profmod.ENV_HOME} to change).")
        return
    mcp.run()


if __name__ == "__main__":
    main()
