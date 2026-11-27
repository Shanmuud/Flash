"""Re-render deck HTML from existing deck.json (no JSON writes)."""

from __future__ import annotations

import json
from pathlib import Path

from . import deck as deckmod
from .profile import home_dir


def refresh_decks(slug: str | None = None, home=None) -> dict:
    """Rebuild index.html/how.html/static per deck and the library index."""
    from . import render

    lib = home_dir(home)
    decks_root = deckmod.decks_dir(home)
    refreshed: list[str] = []
    skipped: list[dict] = []

    if slug:
        candidates = [decks_root / slug]
        if not (candidates[0] / "deck.json").is_file():
            skipped.append({"slug": slug, "reason": "no deck.json for that slug"})
            return {"ok": False, "refreshed": [], "skipped": skipped}
    elif decks_root.is_dir():
        candidates = sorted(p for p in decks_root.iterdir() if p.is_dir())
    else:
        candidates = []

    for folder in candidates:
        path = folder / "deck.json"
        if not path.is_file() or path.name.startswith("deck.backup"):
            if slug:
                skipped.append({"slug": folder.name, "reason": "missing deck.json"})
            continue
        slug_name = folder.name
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            skipped.append({"slug": slug_name, "reason": f"invalid deck.json ({e})"})
            continue
        if deckmod.validate(data):
            skipped.append({"slug": slug_name, "reason": "deck.json failed validation"})
            continue
        try:
            tx_path = folder / "transcript.md"
            tx = tx_path.read_text(encoding="utf-8") if tx_path.is_file() else ""
            render.render_deck(data, folder, transcript_text=tx)
            refreshed.append(slug_name)
        except Exception as e:
            skipped.append({"slug": slug_name, "reason": str(e)})

    try:
        render.render_index(lib)
    except Exception as e:
        return {
            "ok": False,
            "error": f"library index failed: {e}",
            "refreshed": refreshed,
            "skipped": skipped,
        }

    return {"ok": True, "refreshed": refreshed, "skipped": skipped}