"""The podcast-flashcards MCP server (stdio).

The server never calls an LLM. The host agent (Claude Code, Codex, Cursor, ...)
writes the cards; this server fetches the transcript, hands over the rules and the
user's profile, then validates, saves and renders the deck.

Workflow the host agent follows (also in the make_flashcards prompt):
    fetch_video(url) -> get_card_guidelines() -> write cards per section -> save_deck(deck)
"""

from __future__ import annotations

import json
import shutil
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
from . import images as imgmod
from .browser_open import try_open_uri
from .fit import assess_fit, words_per_minute_from_sections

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


def _attach_fit(result: dict) -> dict:
    """Add `fit` to a fetch_video payload (also copy into deck.fit when saving)."""
    duration = int((result.get("video") or {}).get("duration_s") or 0)
    wpm = words_per_minute_from_sections(result.get("sections") or [], duration)
    lang = str((result.get("captions") or {}).get("lang") or "en")
    info = {
        "title": result.get("title"),
        "categories": result.get("youtube_categories") or [],
        "tags": result.get("youtube_tags") or [],
        "description": result.get("youtube_description") or "",
    }
    result["fit"] = assess_fit(info, wpm=wpm, caption_lang=lang)
    return result


def _coerce_deck_input(deck: dict[str, Any] | str) -> tuple[dict[str, Any] | None, list[str] | None]:
    """Accept a deck object, a JSON string, or a path to a .json file."""
    if isinstance(deck, dict):
        return deck, None
    if not isinstance(deck, str):
        return None, ["deck: expected the deck JSON object (schema 1), not a filesystem path"]
    text = deck.strip()
    path = Path(text)
    if path.suffix.lower() == ".json" and path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            return None, [f"deck: JSON file {path} is invalid ({e})"]
        if not isinstance(loaded, dict):
            return None, [f"deck: JSON file {path} must contain one deck object"]
        return loaded, None
    try:
        loaded = json.loads(text)
    except json.JSONDecodeError:
        return None, ["deck: expected the deck JSON object (schema 1), not a filesystem path"]
    if not isinstance(loaded, dict):
        return None, ["deck: expected the deck JSON object (schema 1), not a filesystem path"]
    return loaded, None


# ------------------------------------------------------------------ tools
@mcp.tool()
def fetch_video(
    url: str,
    max_chars_per_section: int = 12000,
    transcript_text: str | None = None,
    subtitle_path: str | None = None,
) -> dict:
    """STEP 1. Fetch a YouTube video's title, metadata, chapters and English transcript.

    Returns {slug, title, video, sections: [{title, start_s, end_s, transcript}],
    transcript_path}. Sections follow the video's chapters (or ~10-minute parts if it
    has none); each transcript has [mm:ss] markers you can use for card timestamps.
    Long chapters are split into "(part k/n)" sections of at most
    max_chars_per_section characters. Results are cached per video.

    If YouTube rate-limits or blocks the fetch, pass `transcript_text` (pasted captions)
    or `subtitle_path` (.vtt/.srt), or set PODCAST_FLASHCARDS_COOKIES_BROWSER / profile
    `cookies_from_browser` and retry.

    Next: call get_card_guidelines(), read all sections, then write the deck.
    """
    max_chars = max(2000, int(max_chars_per_section))
    if not transcript_text and not subtitle_path:
        cached = _cached_fetch(url, max_chars)
        if cached:
            cached["slug"] = deckmod.slugify(cached.get("slug") or cached.get("title") or "")
            return cached
    if subtitle_path:
        result = tmod.fetch_from_subtitle(url, subtitle_path, max_chars=max_chars)
    elif transcript_text:
        result = tmod.fetch_from_transcript_text(url, transcript_text, max_chars=max_chars)
    else:
        try:
            result = tmod.fetch(url, max_chars=max_chars)
        except tmod.TranscriptError as e:
            msg = str(e)
            # transcript.fetch already appends the hint for yt-dlp failures; add it only once.
            if tmod.FETCH_FALLBACK_HINT not in msg:
                msg = f"{msg} {tmod.FETCH_FALLBACK_HINT}"
            raise tmod.TranscriptError(msg) from e
    # Always hand the agent a slug that save_deck accepts (lowercase [a-z0-9-]).
    result["slug"] = deckmod.slugify(result.get("slug") or result.get("title") or "")
    _attach_fit(result)
    out_dir = deckmod.deck_dir(result["slug"])
    out_dir.mkdir(parents=True, exist_ok=True)
    tpath = out_dir / "transcript.md"
    tpath.write_text(tmod.transcript_markdown(result), encoding="utf-8")
    result["transcript_path"] = str(tpath)
    result["max_chars_per_section"] = max_chars
    _source_cache(result["slug"]).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    result["next_step"] = ("Call get_card_guidelines(), read every section, then "
                           "write the best ideas as cards and call save_deck(deck).")
    return result


@mcp.tool()
def get_card_guidelines() -> str:
    """STEP 2. The rules for writing good flashcards, the user's profile (who the cards
    are for: level, background, interests, cards per section, style, language) and the
    exact deck JSON format that save_deck expects. Read it fully before writing cards."""
    return render_guidelines(profmod.load_profile())


def save_deck_impl(deck: dict[str, Any] | str, *, open_browser: bool | None = None) -> dict:
    """STEP 3. Validate and save the deck you wrote, then build all outputs: deck.json,
    the web page (index.html, with review mode), flashcards.apkg (Anki) and
    flashcards.md, plus the library index of all decks.

    `deck` is the deck.json object described in get_card_guidelines (schema 1): use the
    slug, title and video from fetch_video, and a list of sections with cards.
    Missing schema/created/profile_used/card ids are filled in for you.

    Returns {ok: true, slug, cards, paths, open} on success. On failure it returns
    {ok: false, errors: [...]} and saves nothing: fix exactly those errors and call
    save_deck again with the whole deck. Quality `warnings` don't block saving; fix them
    and save again.
    """
    data_in, parse_errors = _coerce_deck_input(deck)
    if parse_errors:
        return {"ok": False, "errors": parse_errors}
    deck = data_in
    prof = profmod.load_profile()
    data = deckmod.normalize(deck, profile_name=prof.get("name"))
    if deckmod.count_cards(data) == 0:
        return {
            "ok": False,
            "errors": ["nothing worth keeping — add at least one card, or skip saving when the video has no ideas."],
        }
    errors = deckmod.validate(data)
    if errors:
        return {"ok": False, "errors": errors,
                "hint": "Fix these and call save_deck again with the complete deck."}

    out_dir = deckmod.deck_dir(data["slug"])
    out_dir.mkdir(parents=True, exist_ok=True)
    deck_path = out_dir / "deck.json"
    replaced = False
    previous_title: str | None = None
    if deck_path.is_file():
        shutil.copy2(deck_path, out_dir / "deck.backup.json")
        try:
            previous_title = json.loads(deck_path.read_text(encoding="utf-8")).get("title")
            if previous_title is not None:
                previous_title = str(previous_title)
        except (OSError, json.JSONDecodeError):
            previous_title = None
        replaced = True
    warnings = list(imgmod.materialize_images(data, out_dir))
    deck_json = deckmod.save_deck(data)
    paths: dict[str, str] = {"deck_json": str(deck_json)}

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
            tx = transcript.read_text(encoding="utf-8") if transcript.exists() else ""
            bad = render.unverified_quotes(data, tx)
            if bad:
                warnings.append("quote not found word for word in the transcript, so it is hidden: "
                                + ", ".join(bad))
        except Exception as e:
            warnings.append(f"quote check failed: {e}")
        try:
            paths["html"] = str(render.render_deck(data, out_dir))
        except Exception as e:
            warnings.append(f"web page failed: {e}")
        try:
            paths["library_index"] = str(render.render_index(profmod.home_dir()))
        except Exception as e:
            warnings.append(f"library index failed: {e}")

    warnings += deckmod.quality_warnings(data)
    result: dict[str, Any] = {"ok": True, "slug": data["slug"], "title": data["title"],
                              "cards": deckmod.count_cards(data),
                              "sections": len(data["sections"]), "paths": paths}
    opened = False
    if "html" in paths:
        result["open"] = _file_uri(Path(paths["html"]))
        want = prof.get("auto_open", True) if open_browser is None else bool(open_browser)
        if want:
            opened = try_open_uri(result["open"])
    result["opened"] = opened
    if replaced:
        result["replaced"] = True
        if previous_title:
            result["previous_title"] = previous_title
    if warnings:
        result["warnings"] = warnings
    return result


@mcp.tool()
def save_deck(deck: dict[str, Any] | str, open: bool | None = None) -> dict:
    """STEP 3. Validate and save the deck (see save_deck_impl). `open` overrides profile auto_open."""
    return save_deck_impl(deck, open_browser=open)


@mcp.tool()
def list_decks() -> dict:
    """All saved decks, newest first: {ok, decks: [{slug, title, cards, created, path}], hint?}."""
    decks = deckmod.list_decks()
    out: dict[str, Any] = {"ok": True, "decks": decks}
    if not decks:
        out["hint"] = "No decks yet. Say: make flashcards from <youtube link>."
    return out


@mcp.tool()
def refresh(slug: str | None = None) -> dict:
    """Re-render index.html, how.html, and static for each deck from deck.json (no JSON edits)."""
    from .refresh import refresh_decks

    return refresh_decks(slug)


def open_deck(slug: str | None = None) -> dict[str, Any]:
    """Open library index or one deck in the browser; returns {ok, path, opened}."""
    from . import render

    home = profmod.home_dir()
    if slug:
        path = deckmod.deck_dir(slug) / "index.html"
        if not path.is_file():
            slugs = [d["slug"] for d in deckmod.list_decks()]
            return {"ok": False, "error": f"unknown slug {slug!r}", "slugs": slugs}
    else:
        path = render.ensure_library_index(home)
    uri = _file_uri(path)
    opened = try_open_uri(uri)
    return {"ok": True, "path": str(path), "opened": opened}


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
3. Read every section's transcript before writing. Decide what this video teaches, drop
   what isn't an idea (life stories, banter, advice), and regroup the rest into topics of
   your own. Write why/how cards; set each card's t_s from the [mm:ss] markers.
4. Call `save_deck` with the complete deck (schema 1, the slug, title and video from
   fetch_video). If it returns errors or quality warnings, fix those and call it again.
5. Tell the user how many cards you made and give them the `open` link to the page
   (it has a review mode) and the Anki/Markdown paths.
"""


def main(argv: list[str] | None = None) -> None:
    """Console entry point: MCP server on stdio, or CLI subcommands."""
    args = sys.argv[1:] if argv is None else argv
    if args and args[0] in ("--version", "-V"):
        print(f"podcast-flashcards {__version__}")
        return
    if args and args[0] == "site":
        from .site import build_site_cli

        raise SystemExit(build_site_cli(args[1:]))
    cli_cmds = frozenset({"fetch", "guidelines", "save", "decks", "open", "refresh", "phone"})
    if args and args[0] in cli_cmds:
        from . import cli

        raise SystemExit(cli.main(args))
    if args and args[0] in ("--help", "-h"):
        _print_cli_help()
        return
    if args and args[0] != "mcp":
        # A typo must not silently start a stdio server that waits forever.
        print(f"podcast-flashcards: unknown command {args[0]!r}", file=sys.stderr)
        _print_cli_help(file=sys.stderr)
        raise SystemExit(2)
    mcp.run()


def _print_cli_help(file=None) -> None:
    import builtins
    import functools

    print = functools.partial(builtins.print, file=file or sys.stdout)
    print("podcast-flashcards - MCP server (stdio) or CLI for agents without MCP.")
    print(f"Library: {profmod.home_dir()} (set {profmod.ENV_HOME} to change).")
    print()
    print("Subcommands (JSON on stdout):")
    print("  fetch <url> [--transcript-file F] [--subtitle F]")
    print("  guidelines")
    print("  save <deck.json>")
    print("  decks")
    print("  open [slug]          open your library, or one deck, in the browser")
    print("  refresh [slug]       re-render HTML from deck.json")
    print("  phone [--new-link]   read your decks on your phone over home Wi-Fi (shows a QR code)")
    print("  site <out_dir> [--library PATH] [--only SLUG]")
    print()
    print("With no args, starts the MCP server (same as `mcp`).")


if __name__ == "__main__":
    main()
