"""Render a deck.json library to static HTML that works from file://."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any, Iterable, List, Mapping, Optional

from jinja2 import Environment, FileSystemLoader, select_autoescape

PKG = Path(__file__).resolve().parent
TEMPLATES = PKG / "templates"
STATIC = PKG / "static"


def _env() -> Environment:
    return Environment(
        loader=FileSystemLoader(str(TEMPLATES)),
        autoescape=select_autoescape(["html", "xml"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )


def youtube_at(url: str, seconds: Optional[int]) -> str:
    """Return a YouTube URL that jumps to `seconds` (`&t=start_s`)."""
    if not url:
        return "#"
    if seconds is None:
        return url
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}t={int(seconds)}s"


def card_count(deck: Mapping[str, Any]) -> int:
    n = 0
    for section in deck.get("sections") or []:
        n += len(section.get("cards") or [])
    return n


def flatten_cards(deck: Mapping[str, Any]) -> List[dict]:
    """Stable list of {id, q, a, kind, t_s, section, n} for review mode."""
    out: List[dict] = []
    n = 0
    for section in deck.get("sections") or []:
        title = section.get("title") or ""
        for card in section.get("cards") or []:
            n += 1
            out.append({
                "id": card.get("id") or f"card-{n}",
                "q": card.get("q") or "",
                "a": card.get("a") or "",
                "kind": card.get("kind") or "",
                "t_s": card.get("t_s"),
                "section": title,
                "n": n,
            })
    return out


def _copy_static(dest_dir: Path) -> None:
    dest_dir.mkdir(parents=True, exist_ok=True)
    if not STATIC.is_dir():
        return
    for src in STATIC.iterdir():
        if src.is_file():
            shutil.copy2(src, dest_dir / src.name)


def _read_transcript(out_dir: Path) -> str:
    path = Path(out_dir) / "transcript.md"
    if path.is_file():
        return path.read_text(encoding="utf-8")
    return ""


def render_deck(deck_dict: dict, out_dir) -> Path:
    """Write `<out_dir>/index.html` plus a copy of static assets. Return that path."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    _copy_static(out / "static")

    video = deck_dict.get("video") or {}
    url = video.get("url") or ""
    sections = []
    for section in deck_dict.get("sections") or []:
        start = section.get("start_s") or 0
        cards = []
        for i, card in enumerate(section.get("cards") or [], start=1):
            t_s = card.get("t_s")
            cards.append({
                **card,
                "n": i,
                "watch_url": youtube_at(url, t_s) if t_s is not None else None,
            })
        sections.append({
            **section,
            "cards": cards,
            "watch_url": youtube_at(url, start),
        })

    html = _env().get_template("deck.html").render(
        deck=deck_dict,
        video=video,
        sections=sections,
        n_cards=card_count(deck_dict),
        review_cards=flatten_cards(deck_dict),
        transcript=_read_transcript(out),
        static_prefix="static",
    )
    dest = out / "index.html"
    dest.write_text(html, encoding="utf-8")
    return dest


def _iter_library_decks(library_dir: Path) -> Iterable[dict]:
    root = library_dir / "decks"
    if not root.is_dir():
        return
    for folder in sorted(p for p in root.iterdir() if p.is_dir()):
        path = folder / "deck.json"
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        slug = data.get("slug") or folder.name
        yield {
            "slug": slug,
            "title": data.get("title") or slug,
            "created": data.get("created") or "",
            "cards": card_count(data),
            "thumbnail": (data.get("video") or {}).get("thumbnail") or "",
            "href": f"decks/{folder.name}/index.html",
        }


def render_index(library_dir) -> Path:
    """Write `<library>/index.html` listing every `decks/*/deck.json`."""
    lib = Path(library_dir)
    lib.mkdir(parents=True, exist_ok=True)
    _copy_static(lib / "static")
    decks = list(_iter_library_decks(lib))
    html = _env().get_template("library.html").render(
        decks=decks,
        n_decks=len(decks),
        static_prefix="static",
    )
    dest = lib / "index.html"
    dest.write_text(html, encoding="utf-8")
    return dest
