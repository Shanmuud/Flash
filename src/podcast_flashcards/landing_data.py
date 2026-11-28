"""Real content for the landing page: a demo run, one card of each style, a notes example.

Everything comes from decks in the library, so the page never shows invented numbers.
Each piece degrades gracefully when the library lacks it (e.g. no fact cards yet).
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Mapping

from .render import md, short_ts, split_title, youtube_at

FORMATS = ("question", "fact", "lesson")
LABELS = {"question": "Question", "fact": "Did you know?", "lesson": "Lesson"}


def _cards(data: Mapping[str, Any]) -> list[dict]:
    return [c for s in data.get("sections") or [] for c in s.get("cards") or [] if isinstance(c, dict)]


def _fmt(card: Mapping[str, Any]) -> str:
    f = str(card.get("format") or "question").lower()
    return f if f in FORMATS else "question"


def _card_view(card: Mapping[str, Any], slug: str, data: Mapping[str, Any]) -> dict:
    url = (data.get("video") or {}).get("url") or ""
    t = card.get("t_s")
    img = card.get("image") or {}
    title, _ = split_title(data.get("title") or slug)
    fmt = _fmt(card)
    return {
        "format": fmt,
        "label": LABELS[fmt],
        "q": str(card.get("q") or ""),
        "a_html": md(str(card.get("a") or "")),
        "quote": str(card.get("quote") or ""),
        "ts": short_ts(t) if isinstance(t, (int, float)) else "",
        "video_at": youtube_at(url, t) if url and isinstance(t, (int, float)) else "",
        "deck_title": title,
        "deck_href": f"{slug}/index.html",
        "img": f"{slug}/{img['local']}" if img.get("local") else "",
        "img_alt": str(img.get("alt") or ""),
        "credit": str(img.get("credit") or ""),
        "license": str(img.get("license") or ""),
        "source_page": str(img.get("source_page") or ""),
    }


def _short_card(c: Mapping[str, Any]) -> bool:
    return len(str(c.get("q") or "")) <= 140 and len(str(c.get("a") or "")) <= 420


def build_landing_data(decks: list[tuple[str, Mapping[str, Any]]]) -> dict:
    """decks: [(slug, deck_dict)]. Returns {demo, showcase, notes, stack}."""
    decks = [(s, d) for s, d in decks if _cards(d)]
    if not decks:
        return {"demo": None, "showcase": [], "notes": None, "stack": [], "preview": None}

    def variety(item):
        slug, d = item
        kinds = {_fmt(c) for c in _cards(d)}
        has_notes = any(s.get("notes") for s in d.get("sections") or [])
        return (len(kinds), has_notes, len(_cards(d)))

    demo_slug, demo_deck = max(decks, key=variety)
    counts = Counter(_fmt(c) for c in _cards(demo_deck))
    video = demo_deck.get("video") or {}
    vid = str(video.get("id") or "")
    dur = video.get("duration_s")
    title, subtitle = split_title(demo_deck.get("title") or demo_slug)
    demo = {
        "title": title,
        "subtitle": subtitle,
        "href": f"{demo_slug}/index.html",
        "link": f"youtu.be/{vid}" if vid else "a YouTube link",
        "minutes": round(dur / 60) if isinstance(dur, (int, float)) and dur else None,
        "category": str((demo_deck.get("fit") or {}).get("category") or ""),
        "channel": str(video.get("channel") or ""),
        "n_cards": len(_cards(demo_deck)),
        "n_topics": len(demo_deck.get("sections") or []),
        "counts": {f: counts.get(f, 0) for f in FORMATS},
        "thumb": str(video.get("thumbnail") or ""),
    }

    # One card per style; prefer the demo deck, then any deck; prefer short cards.
    showcase = []
    ordered = [(demo_slug, demo_deck)] + [x for x in decks if x[0] != demo_slug]
    for fmt in FORMATS:
        pick = None
        for slug, d in ordered:
            pool = [c for c in _cards(d) if _fmt(c) == fmt]
            pool.sort(key=lambda c: (not _short_card(c), not (c.get("image") or {}).get("local")))
            if pool:
                pick = _card_view(pool[0], slug, d)
                break
        if pick:
            showcase.append(pick)

    # Notes: first section with notes, demo deck first.
    notes = None
    for slug, d in ordered:
        sec = next((s for s in d.get("sections") or [] if s.get("notes")), None)
        if sec:
            t, _ = split_title(d.get("title") or slug)
            notes = {
                "deck_title": t,
                "deck_href": f"{slug}/index.html",
                "section": str(sec.get("title") or ""),
                "points": [md(str(n)) for n in sec["notes"] if isinstance(n, str) and n.strip()][:4],
                "cards": [str(c.get("q") or "") for c in (sec.get("cards") or [])[:3]],
            }
            break

    # Hero stack: the showcase cards, then image cards from other decks, max 4.
    stack = list(showcase)
    for slug, d in ordered:
        if len(stack) >= 4:
            break
        pick = next((c for c in _cards(d) if (c.get("image") or {}).get("local") and _short_card(c)), None)
        if pick and pick.get("q") not in {s["q"] for s in stack}:
            stack.append(_card_view(pick, slug, d))
    return {"demo": demo, "showcase": showcase, "notes": notes, "stack": stack[:4],
            "preview": _preview(demo_slug, demo_deck, title, subtitle)}


def _preview(slug: str, data: Mapping[str, Any], title: str, subtitle: str) -> dict | None:
    """One topic of the demo deck, as the reader's deck page shows it: the paper's interface preview."""
    def score(sec):
        cards = [c for c in sec.get("cards") or [] if isinstance(c, dict)][:3]
        return (len({_fmt(c) for c in cards}), sum(1 for c in cards if c.get("quote")), len(cards), bool(sec.get("notes")))
    sections = [s for s in data.get("sections") or [] if s.get("cards")]
    if not sections:
        return None
    sec = max(sections, key=score)
    start = sec.get("start_s")
    created = str(data.get("created") or "")
    from .render import month_label
    return {
        "title": title,
        "subtitle": subtitle,
        "href": f"{slug}/index.html",
        "slug": slug,
        "meta": " · ".join(x for x in (month_label(created), f"{len(_cards(data))} cards") if x),
        "n_cards": len(_cards(data)),
        "section": str(sec.get("title") or ""),
        "section_ts": short_ts(start) if isinstance(start, (int, float)) else "",
        "notes": [md(str(n)) for n in sec.get("notes") or [] if isinstance(n, str) and n.strip()][:3],
        "cards": [_card_view(c, slug, data) for c in (sec.get("cards") or [])[:3] if isinstance(c, dict)],
    }
