"""CLI subcommands (same behaviour as MCP tools; JSON on stdout)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import server as S
from . import transcript as tmod


def _print_json(data: object) -> None:
    # Agents read this as UTF-8. The Windows console default (cp1252) can't encode
    # characters like "♪" or "Д", which crashed mid-output and left broken JSON.
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    buf = getattr(sys.stdout, "buffer", None)
    if buf is not None:
        sys.stdout.flush()
        buf.write(text.encode("utf-8"))
        buf.flush()
    else:
        sys.stdout.write(text)


def cmd_fetch(args: argparse.Namespace) -> int:
    transcript_text = None
    subtitle_path = None
    if args.transcript_file:
        tp = Path(args.transcript_file)
        if not tp.is_file():
            _print_json({"ok": False, "error": f"transcript file not found: {tp}"})
            return 1
        try:
            transcript_text = tp.read_text(encoding="utf-8")
        except OSError as e:
            _print_json({"ok": False, "error": f"cannot read transcript file: {e}"})
            return 1
    if args.subtitle:
        sp = Path(args.subtitle)
        if not sp.is_file():
            _print_json({"ok": False, "error": f"subtitle file not found: {sp}"})
            return 1
        subtitle_path = str(sp)
    try:
        result = S.fetch_video(
            args.url,
            transcript_text=transcript_text,
            subtitle_path=subtitle_path,
        )
    except tmod.TranscriptError as e:
        _print_json({"ok": False, "error": str(e)})
        return 1
    _print_json({"ok": True, **result})
    return 0


def cmd_guidelines(_args: argparse.Namespace) -> int:
    _print_json({"ok": True, "guidelines": S.get_card_guidelines()})
    return 0


def cmd_save(args: argparse.Namespace) -> int:
    raw = args.deck
    path = Path(raw)
    if not path.is_file():
        _print_json({"ok": False, "errors": [f"deck file not found: {raw}"]})
        return 1
    result = S.save_deck(str(path))
    _print_json(result)
    return 0 if result.get("ok") else 1


def cmd_decks(_args: argparse.Namespace) -> int:
    _print_json(S.list_decks())
    return 0


def cmd_open(args: argparse.Namespace) -> int:
    result = S.open_deck(args.slug)
    _print_json(result)
    return 0 if result.get("ok") else 1


def cmd_refresh(args: argparse.Namespace) -> int:
    from .refresh import refresh_decks

    result = refresh_decks(args.slug)
    _print_json(result)
    return 0 if result.get("ok") else 1


def cmd_phone(args: argparse.Namespace) -> int:
    from .phone import run

    return run(port=args.port, new_link=args.new_link)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="podcast-flashcards", add_help=False)
    sub = p.add_subparsers(dest="command", required=True)

    fetch = sub.add_parser("fetch", help="Fetch YouTube metadata and transcript (JSON)")
    fetch.add_argument("url")
    fetch.add_argument("--transcript-file", metavar="F", help="Pasted transcript text file")
    fetch.add_argument("--subtitle", metavar="F", help=".vtt or .srt captions file")

    sub.add_parser("guidelines", help="Card-writing rules and profile (JSON)")

    save = sub.add_parser("save", help="Validate and save a deck.json (JSON)")
    save.add_argument("deck", help="Path to deck.json")

    sub.add_parser("decks", help="List saved decks (JSON)")
    opn = sub.add_parser("open", help="Open library index or a deck in the browser")
    opn.add_argument("slug", nargs="?", default=None, help="Deck slug (omit for library index)")
    ref = sub.add_parser("refresh", help="Re-render HTML from deck.json (library or one slug)")
    ref.add_argument("slug", nargs="?", default=None, help="Deck slug (omit for all decks)")
    ph = sub.add_parser("phone", help="Read your decks on your phone over home Wi-Fi (QR code)")
    ph.add_argument("--port", type=int, default=8765, help="Port to use (default 8765)")
    ph.add_argument("--new-link", action="store_true", help="Make a fresh private link")
    return p


def main(argv: list[str]) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "fetch":
        return cmd_fetch(args)
    if args.command == "guidelines":
        return cmd_guidelines(args)
    if args.command == "save":
        return cmd_save(args)
    if args.command == "decks":
        return cmd_decks(args)
    if args.command == "open":
        return cmd_open(args)
    if args.command == "refresh":
        return cmd_refresh(args)
    if args.command == "phone":
        return cmd_phone(args)
    parser.error(f"unknown command {args.command!r}")
    return 2