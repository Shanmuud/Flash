"""The Deck model (deck.json, schema v1): validation, normalization, load/save.

See CONTRACT.md for the schema. `validate()` returns human-readable errors with a
path prefix (e.g. "sections[0].cards[2].kind: ...") so the host agent can fix
its JSON and retry.
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import re
import unicodedata
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from .profile import home_dir

SCHEMA_VERSION = 1
KINDS = ("concept", "why", "how", "number", "formula", "compare", "example")
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
CARD_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]*$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
YOUTUBE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


# ------------------------------------------------------------------ helpers
def slugify(text: str, max_len: int = 60) -> str:
    """'Eric Jang: Building AlphaGo!' -> 'eric-jang-building-alphago'."""
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    if len(text) > max_len:
        text = text[:max_len].rsplit("-", 1)[0] if "-" in text[:max_len] else text[:max_len]
    return text.strip("-") or "deck"


def youtube_id(url: str) -> str | None:
    """Video id from watch?v=, youtu.be/, /shorts/, /embed/, /live/ URLs (or a bare id)."""
    if not url:
        return None
    url = url.strip()
    if YOUTUBE_ID_RE.match(url):
        return url
    p = urlparse(url if "://" in url else "https://" + url)
    host = (p.hostname or "").lower()
    if host.endswith("youtu.be"):
        cand = p.path.strip("/").split("/")[0]
        return cand if YOUTUBE_ID_RE.match(cand) else None
    if "youtube" in host:
        v = parse_qs(p.query).get("v", [None])[0]
        if v and YOUTUBE_ID_RE.match(v):
            return v
        parts = [x for x in p.path.split("/") if x]
        if len(parts) >= 2 and parts[0] in ("shorts", "embed", "live", "v"):
            return parts[1] if YOUTUBE_ID_RE.match(parts[1]) else None
    return None


def fmt_ts(seconds: float) -> str:
    """497 -> '8:17', 3725 -> '1:02:05'."""
    s = max(0, int(seconds))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def timestamp_url(video_url: str, seconds: float) -> str:
    """A YouTube link that starts at `seconds`."""
    vid = youtube_id(video_url)
    t = max(0, int(seconds))
    if vid:
        return f"https://www.youtube.com/watch?v={vid}&t={t}s"
    sep = "&" if "?" in video_url else "?"
    return f"{video_url}{sep}t={t}"


def count_cards(deck: dict) -> int:
    return sum(len(s.get("cards") or []) for s in deck.get("sections") or [])


def _is_num(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _nonempty_str(x: Any) -> bool:
    return isinstance(x, str) and x.strip() != ""


# --------------------------------------------------------------- validation
def validate(deck: Any) -> list[str]:
    """All schema-v1 problems in `deck`, as readable strings. [] means valid."""
    if not isinstance(deck, dict):
        return ["deck: must be a JSON object"]
    errors: list[str] = []
    err = errors.append

    if deck.get("schema") != SCHEMA_VERSION:
        err(f"schema: must be {SCHEMA_VERSION} (got {deck.get('schema')!r})")
    slug = deck.get("slug")
    if not isinstance(slug, str) or not SLUG_RE.match(slug):
        err(f"slug: must match [a-z0-9-]+ with no leading/trailing/double dashes (got {slug!r})")
    if not _nonempty_str(deck.get("title")):
        err("title: required, a non-empty string")
    created = deck.get("created")
    if created is not None:
        ok = isinstance(created, str) and DATE_RE.match(created)
        if ok:
            try:
                _dt.date.fromisoformat(created)
            except ValueError:
                ok = False
        if not ok:
            err(f"created: must be a YYYY-MM-DD date (got {created!r})")
    if "profile_used" in deck and not isinstance(deck["profile_used"], str):
        err("profile_used: must be a string")

    video = deck.get("video")
    if not isinstance(video, dict):
        err("video: required, an object with at least url and id")
    else:
        if not _nonempty_str(video.get("url")):
            err("video.url: required, a non-empty string")
        if not _nonempty_str(video.get("id")):
            err("video.id: required, a non-empty string")
        for key in ("channel", "thumbnail"):
            if key in video and video[key] is not None and not isinstance(video[key], str):
                err(f"video.{key}: must be a string")
        if "duration_s" in video and video["duration_s"] is not None:
            if not _is_num(video["duration_s"]) or video["duration_s"] < 0:
                err("video.duration_s: must be a number of seconds >= 0")

    sections = deck.get("sections")
    if not isinstance(sections, list) or not sections:
        err("sections: required, a non-empty list")
        return errors

    seen_ids: dict[str, str] = {}
    for i, sec in enumerate(sections):
        sp = f"sections[{i}]"
        if not isinstance(sec, dict):
            err(f"{sp}: must be an object")
            continue
        if _nonempty_str(sec.get("title")):
            sp = f"{sp} ({sec['title'][:40]!r})"
        else:
            err(f"{sp}.title: required, a non-empty string")
        if not _is_num(sec.get("start_s")) or sec.get("start_s", 0) < 0:
            err(f"{sp}.start_s: required, a number of seconds >= 0 (use 0 if unknown)")
        cards = sec.get("cards")
        if not isinstance(cards, list) or not cards:
            err(f"{sp}.cards: required, a non-empty list (drop sections with no cards)")
            continue
        for j, card in enumerate(cards):
            cp = f"sections[{i}].cards[{j}]"
            if not isinstance(card, dict):
                err(f"{cp}: must be an object")
                continue
            cid = card.get("id")
            if not isinstance(cid, str) or not CARD_ID_RE.match(cid):
                err(f"{cp}.id: required, letters/digits/-/_ only, e.g. 'mcts-1' (got {cid!r})")
            elif cid in seen_ids:
                err(f"{cp}.id: duplicate id {cid!r} (also used at {seen_ids[cid]})")
            else:
                seen_ids[cid] = cp
            for key in ("q", "a"):
                if not _nonempty_str(card.get(key)):
                    err(f"{cp}.{key}: required, a non-empty Markdown string")
            kind = card.get("kind")
            if kind not in KINDS:
                err(f"{cp}.kind: must be one of {' | '.join(KINDS)} (got {kind!r})")
            if "t_s" in card and card["t_s"] is not None:
                if not _is_num(card["t_s"]) or card["t_s"] < 0:
                    err(f"{cp}.t_s: must be a number of seconds >= 0")
            if "tags" in card and card["tags"] is not None:
                tags = card["tags"]
                if not isinstance(tags, list) or not all(_nonempty_str(t) for t in tags):
                    err(f"{cp}.tags: must be a list of non-empty strings")
    return errors


def normalize(deck: dict, profile_name: str | None = None, today: str | None = None) -> dict:
    """Fill in what the agent may reasonably omit, without overriding what it set:
    schema, slug (from title), created (today), profile_used, video.id (from url),
    video.thumbnail, section start_s (0), and card ids (<section-slug>-<n>).
    Returns a new dict; call validate() afterwards."""
    if not isinstance(deck, dict):
        return deck
    d = json.loads(json.dumps(deck))  # deep copy, JSON-only
    d.setdefault("schema", SCHEMA_VERSION)
    slug = d.get("slug")
    if isinstance(slug, str) and slug.strip() and not SLUG_RE.match(slug):
        d["slug"] = slugify(slug)  # e.g. "If-UPI-Is-Free" -> "if-upi-is-free"
    elif not slug and _nonempty_str(d.get("title")):
        d["slug"] = slugify(d["title"])
    d.setdefault("created", today or _dt.date.today().isoformat())
    if profile_name and not d.get("profile_used"):
        d["profile_used"] = profile_name
    video = d.get("video")
    if isinstance(video, dict):
        if not video.get("id") and isinstance(video.get("url"), str):
            vid = youtube_id(video["url"])
            if vid:
                video["id"] = vid
        if not video.get("thumbnail") and video.get("id") and YOUTUBE_ID_RE.match(str(video["id"])):
            video["thumbnail"] = f"https://i.ytimg.com/vi/{video['id']}/hqdefault.jpg"
    for sec in d.get("sections") or []:
        if not isinstance(sec, dict):
            continue
        if sec.get("start_s") is None:
            sec["start_s"] = 0
        prefix = slugify(sec.get("title") or "section", max_len=24)
        for n, card in enumerate(sec.get("cards") or [], start=1):
            if isinstance(card, dict) and not card.get("id"):
                card["id"] = f"{prefix}-{n}"
    return d


# ---------------------------------------------------------------- storage
def decks_dir(home=None) -> Path:
    return home_dir(home) / "decks"


def deck_dir(slug: str, home=None) -> Path:
    if not SLUG_RE.match(slug or ""):
        raise ValueError(f"invalid slug {slug!r}")
    return decks_dir(home) / slug


def save_deck(deck: dict, home=None) -> Path:
    """Validate and write <home>/decks/<slug>/deck.json. Raises ValueError with
    all errors joined if the deck is invalid. Returns the deck.json path."""
    errors = validate(deck)
    if errors:
        raise ValueError("invalid deck:\n- " + "\n- ".join(errors))
    path = deck_dir(deck["slug"], home) / "deck.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(deck, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return path


def load_deck(slug_or_path: str | os.PathLike, home=None) -> dict:
    """Load by slug (from the library) or by a path to a deck.json / deck folder."""
    p = Path(slug_or_path)
    if p.is_dir():
        p = p / "deck.json"
    elif not p.suffix and SLUG_RE.match(str(slug_or_path)):
        p = deck_dir(str(slug_or_path), home) / "deck.json"
    return json.loads(p.read_text(encoding="utf-8"))


def list_decks(home=None) -> list[dict]:
    """[{slug, title, cards, created, path}] for every readable deck, newest first."""
    out = []
    root = decks_dir(home)
    if not root.is_dir():
        return out
    for path in root.glob("*/deck.json"):
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(d, dict):
            continue
        out.append({
            "slug": d.get("slug", path.parent.name),
            "title": d.get("title", path.parent.name),
            "cards": count_cards(d),
            "created": d.get("created", ""),
            "path": str(path.parent),
        })
    out.sort(key=lambda r: (r["created"] or "", r["slug"]), reverse=True)
    return out
