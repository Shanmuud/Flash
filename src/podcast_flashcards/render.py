"""Render deck.json to a static, book-like HTML page (works from file://).

Style: one narrow serif column on warm paper, after flashcards.dwarkesh.com
(see reference/DESIGN.md). Card Markdown is rendered here in Python, so the page
shows finished text immediately; KaTeX (CDN) typesets the \\( \\) / \\[ \\] math.
"""

from __future__ import annotations

import datetime as _dt
import json
import re
import shutil
from pathlib import Path
from typing import Any, Iterable, List, Mapping, Optional

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

from .deck import timestamp_url
from .export_anki import markdown_to_html

PKG = Path(__file__).resolve().parent
TEMPLATES = PKG / "templates"
STATIC = PKG / "static"

_MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()


def _env() -> Environment:
    return Environment(
        loader=FileSystemLoader(str(TEMPLATES)),
        autoescape=select_autoescape(["html", "xml"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )


# ------------------------------------------------------------------ helpers
def youtube_at(url: str, seconds: Optional[float]) -> str:
    """A link to the video at `seconds` (or the plain URL if None)."""
    if not url:
        return "#"
    if seconds is None:
        return url
    return timestamp_url(url, seconds)


def hms(seconds: float) -> str:
    """497 -> '00:08:17' (section timestamps, as in the reference)."""
    s = max(0, int(seconds or 0))
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def short_ts(seconds: float) -> str:
    """520 -> '8:40', 3725 -> '1:02:05' (per-card timestamps)."""
    s = max(0, int(seconds or 0))
    h, m, sec = s // 3600, s % 3600 // 60, s % 60
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def split_title(title: str) -> tuple[str, str]:
    """'A | B | C' -> ('A', 'B · C'); 'Guest - Topic' -> ('Guest', 'Topic');
    'Short: Long subtitle' -> ('Short', 'Long subtitle'). Otherwise (title, '')."""
    title = (title or "").strip()
    for sep in (" | ", " — ", " – ", " - "):
        if sep in title:
            parts = [p.strip() for p in title.split(sep) if p.strip()]
            if len(parts) > 1:
                return parts[0], " · ".join(parts[1:])
    m = re.match(r"^([^:]{2,40}):\s+(.{8,})$", title)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return title, ""


def month_label(created: str) -> str:
    try:
        d = _dt.date.fromisoformat(created)
    except (TypeError, ValueError):
        return ""
    return f"{_MONTHS[d.month - 1]} {d.year}"


def md(text: str) -> Markup:
    return Markup(markdown_to_html(text or ""))


def card_count(deck: Mapping[str, Any]) -> int:
    return sum(len(s.get("cards") or []) for s in deck.get("sections") or [])


def flatten_cards(deck: Mapping[str, Any]) -> List[dict]:
    """Stable list of {id, q, a, q_html, a_html, kind, t_s, section, n} for review mode."""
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
                "q_html": markdown_to_html(card.get("q") or ""),
                "a_html": markdown_to_html(card.get("a") or ""),
                "kind": card.get("kind") or "",
                "t_s": card.get("t_s"),
                "section": title,
                "n": n,
            })
    return out


def _copy_static(dest_dir: Path) -> None:
    """Copy static/ (including fonts/) next to the output so file:// works."""
    if STATIC.is_dir():
        shutil.copytree(STATIC, dest_dir, dirs_exist_ok=True)


def _read_transcript(out_dir: Path) -> str:
    path = Path(out_dir) / "transcript.md"
    return path.read_text(encoding="utf-8") if path.is_file() else ""


# ------------------------------------------------------------------- pages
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
                "id": card.get("id") or f"card-{i}",
                "n": i,
                "q_html": md(card.get("q")),
                "a_html": md(card.get("a")),
                "watch_url": youtube_at(url, t_s) if (t_s is not None and url) else None,
                "ts": short_ts(t_s) if t_s is not None else "",
            })
        sections.append({"title": section.get("title") or "", "cards": cards,
                         "watch_url": youtube_at(url, start) if url else None, "ts": hms(start)})

    title, subtitle = split_title(deck_dict.get("title") or "")
    n_cards = card_count(deck_dict)
    meta = ["FLASHCARDS", month_label(deck_dict.get("created") or ""),
            f"{n_cards} CARD{'' if n_cards == 1 else 'S'}"]
    in_library = out.parent.name == "decks"

    html = _env().get_template("deck.html").render(
        deck=deck_dict,
        video=video,
        title=title,
        subtitle=subtitle,
        meta=" · ".join(m for m in meta if m),
        sections=sections,
        n_cards=n_cards,
        library_href="../../index.html" if in_library else None,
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
        title, subtitle = split_title(data.get("title") or slug)
        n = card_count(data)
        yield {
            "slug": slug,
            "title": title,
            "subtitle": subtitle,
            "full_title": data.get("title") or slug,
            "channel": (data.get("video") or {}).get("channel") or "",
            "created": data.get("created") or "",
            "cards": n,
            "meta": " · ".join(x for x in (month_label(data.get("created") or ""),
                                           f"{n} CARD{'' if n == 1 else 'S'}") if x),
            "href": f"decks/{folder.name}/index.html",
        }


def render_index(library_dir) -> Path:
    """Write `<library>/index.html` listing every `decks/*/deck.json`, newest first."""
    lib = Path(library_dir)
    lib.mkdir(parents=True, exist_ok=True)
    _copy_static(lib / "static")
    decks = sorted(_iter_library_decks(lib), key=lambda d: (d["created"], d["slug"]), reverse=True)
    html = _env().get_template("library.html").render(
        decks=decks,
        n_decks=len(decks),
        static_prefix="static",
    )
    dest = lib / "index.html"
    dest.write_text(html, encoding="utf-8")
    return dest
