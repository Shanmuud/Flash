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
# Card categories: why a moment is worth keeping (v0.3). The front of a card is a
# hook (a statement that makes you curious), not a quiz question.
KINDS = ("surprise", "aha", "unique", "model", "number", "debate", "term")
KIND_LABELS = {"surprise": "Wait, what?", "aha": "Aha", "unique": "Only here",
               "model": "How it works", "number": "Number to keep", "debate": "Opinion",
               "term": "Word to know"}
# Older decks used question types; they stay valid and map onto the new categories.
LEGACY_KINDS = {"concept": "term", "why": "aha", "how": "model", "formula": "model",
                "compare": "aha", "example": "unique"}
ALL_KINDS = KINDS + tuple(LEGACY_KINDS)
CARD_FORMATS = ("question", "fact", "lesson")
FORMAT_LABELS = {"question": "", "fact": "Did you know?", "lesson": "Lesson"}
FIT_VERDICTS = frozenset({"good", "doubtful", "skip"})
SECTION_NOTES_MAX = 4
SECTION_NOTE_WORD_MAX = 40

_BANNED_FRONT_ANSWER = re.compile(r"\banswer\b", re.I)


def lens(kind: str) -> str:
    """The v0.3 category for any kind (legacy kinds are mapped)."""
    return LEGACY_KINDS.get(kind, kind)
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
CARD_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]*$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
YOUTUBE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


SUMMARY_OVERVIEW_MAX = 1200
SUMMARY_PART_MAX = 1200
SUMMARY_PARTS_MAX = 12


def is_web_url(url) -> bool:
    """True for http(s) links only: deck links are clickable, so javascript:, data: and file: never pass."""
    return isinstance(url, str) and url.strip().lower().startswith(("http://", "https://"))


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
    fit = deck.get("fit")
    if fit is not None:
        if not isinstance(fit, dict):
            err("fit: must be an object with verdict, reasons, category")
        else:
            v = fit.get("verdict")
            if v not in FIT_VERDICTS:
                err(f"fit.verdict: must be one of {' | '.join(sorted(FIT_VERDICTS))} (got {v!r})")
            rs = fit.get("reasons")
            if rs is not None and not isinstance(rs, list):
                err("fit.reasons: must be a list of strings")
            cat = fit.get("category")
            if cat is not None and not isinstance(cat, str):
                err("fit.category: must be a string")
            if "override" in fit and not isinstance(fit.get("override"), bool):
                err("fit.override: must be true or false")
    if "summary" in deck and deck["summary"] is not None:
        sm = deck["summary"]
        if not isinstance(sm, dict):
            err("summary: must be an object {overview, parts: [{title, t_s, text}]}")
        else:
            ov = sm.get("overview")
            if not _nonempty_str(ov) or len(str(ov)) > SUMMARY_OVERVIEW_MAX:
                err(f"summary.overview: required, 1-{SUMMARY_OVERVIEW_MAX} characters")
            parts = sm.get("parts", [])
            if not isinstance(parts, list) or len(parts) > SUMMARY_PARTS_MAX:
                err(f"summary.parts: a list of at most {SUMMARY_PARTS_MAX} parts")
            else:
                for i, part in enumerate(parts):
                    if not isinstance(part, dict):
                        err(f"summary.parts[{i}]: must be an object {{title, t_s, text}}")
                        continue
                    if not _nonempty_str(part.get("title")) or len(str(part["title"])) > 120:
                        err(f"summary.parts[{i}].title: required, at most 120 characters")
                    if not _nonempty_str(part.get("text")) or len(str(part["text"])) > SUMMARY_PART_MAX:
                        err(f"summary.parts[{i}].text: required, 1-{SUMMARY_PART_MAX} characters")
                    if "t_s" in part and part["t_s"] is not None and (not _is_num(part["t_s"]) or part["t_s"] < 0):
                        err(f"summary.parts[{i}].t_s: must be seconds >= 0")
            extra = set(sm) - {"overview", "parts"}
            if extra:
                err(f"summary: unknown fields {', '.join(sorted(extra))}")
    if "further_reading" in deck and deck["further_reading"] is not None:
        fr = deck["further_reading"]
        if not isinstance(fr, list):
            err("further_reading: must be a list of {title, url}")
        else:
            for i, item in enumerate(fr):
                if not isinstance(item, dict):
                    err(f"further_reading[{i}]: must be an object")
                    continue
                if not _nonempty_str(item.get("title")):
                    err(f"further_reading[{i}].title: required")
                url = item.get("url")
                if not _nonempty_str(url) or not str(url).strip().lower().startswith(("http://", "https://")):
                    err(f"further_reading[{i}].url: required https URL")

    video = deck.get("video")
    if not isinstance(video, dict):
        err("video: required, an object with at least url and id")
    else:
        if not _nonempty_str(video.get("url")):
            err("video.url: required, a non-empty string")
        elif not is_web_url(video["url"]):
            err("video.url: must start with http:// or https://")
        if _nonempty_str(video.get("thumbnail")) and not is_web_url(video["thumbnail"]):
            err("video.thumbnail: must start with http:// or https://")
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
        notes = sec.get("notes")
        if notes is not None:
            if not isinstance(notes, list):
                err(f"{sp}.notes: must be a list of markdown strings")
            elif len(notes) > SECTION_NOTES_MAX:
                err(f"{sp}.notes: at most {SECTION_NOTES_MAX} items (got {len(notes)})")
            else:
                for ni, note in enumerate(notes):
                    if not _nonempty_str(note):
                        err(f"{sp}.notes[{ni}]: must be a non-empty string")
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
            if kind not in ALL_KINDS:
                err(f"{cp}.kind: must be one of {' | '.join(KINDS)} (got {kind!r})")
            fmt = card.get("format", "question")
            if fmt not in CARD_FORMATS:
                err(f"{cp}.format: must be one of {' | '.join(CARD_FORMATS)} (got {fmt!r})")
            if "t_s" in card and card["t_s"] is not None:
                if not _is_num(card["t_s"]) or card["t_s"] < 0:
                    err(f"{cp}.t_s: must be a number of seconds >= 0")
            if "cue" in card and card["cue"] is not None and not isinstance(card["cue"], str):
                err(f"{cp}.cue: must be a short string")
            if card.get("figure") is not None:
                from .figures import validate_figure
                for problem in validate_figure(card["figure"]):
                    err(f"{cp}.figure.{problem}")
            if card.get("image") is not None:
                from .images import validate_image
                for problem in validate_image(card["image"]):
                    err(f"{cp}.image.{problem}")
            if "who" in card and card["who"] is not None and not _nonempty_str(card["who"]):
                err(f"{cp}.who: must be the name of whoever holds the view")
            if "quote" in card and card["quote"] is not None:
                if not _nonempty_str(card["quote"]) or len(card["quote"]) > 400:
                    err(f"{cp}.quote: must be a verbatim transcript line, at most 400 characters")
            if "tags" in card and card["tags"] is not None:
                tags = card["tags"]
                if not isinstance(tags, list) or not all(_nonempty_str(t) for t in tags):
                    err(f"{cp}.tags: must be a list of non-empty strings")
    return errors


_PERSONAL = re.compile(
    r"\b(grew up|childhood|born in|his journey|her journey|their journey|co-?founder|life story|"
    r"career advice|his wife|her husband|his father|his mother|her father|her mother)\b", re.I)
_MECHANISM_MARKERS = re.compile(
    r"\b(because|so that|which means|therefore|thus|incentive|mechanism|trade-?off|"
    r"breaks|collapses|reward|punish|argues?|contrast|weakens|when\b)\b",
    re.I,
)
# Narrative "so 22 troops" is not causal; "so that" / "so the group" is.
_CAUSAL_SO = re.compile(r"\bso\b(?!\s*\*{0,2}\d)", re.I)
_PAST_NARRATIVE = re.compile(
    r"\b(returned|flew|dove|storm|valley|pilot|troops|rounded|counting|killed|landed|spilled)\b",
    re.I,
)


def card_format(card: dict) -> str:
    fmt = card.get("format") or "question"
    return fmt if fmt in CARD_FORMATS else "question"


def resolve_slug_collision(deck: dict, home=None) -> str:
    """If slug is taken by another video, return slug-2, slug-3, …"""
    video_id = str((deck.get("video") or {}).get("id") or "")
    base = deck.get("slug") or ""
    if not base or not SLUG_RE.match(base):
        return base
    slug = base
    for n in range(2, 100):
        path = deck_dir(slug, home) / "deck.json"
        if not path.is_file():
            return slug
        try:
            other = json.loads(path.read_text(encoding="utf-8"))
            other_id = str((other.get("video") or {}).get("id") or "")
            if not video_id or other_id == video_id:
                return slug
        except (OSError, json.JSONDecodeError):
            return slug
        slug = f"{base}-{n}"
        if not SLUG_RE.match(slug):
            slug = f"{base}-{n}"
    return slug


def back_looks_like_pure_narrative(answer: str) -> bool:
    """True when the back reads like story time without stating a mechanism."""
    a = (answer or "").strip()
    if not a or _MECHANISM_MARKERS.search(a) or _CAUSAL_SO.search(a):
        return False
    if not _PAST_NARRATIVE.search(a):
        return False
    return bool(re.search(r"\b\d+\b", a)) or len(a.split()) > 28
_PROMPT = re.compile(
    r"^\W*(why|how|what|when|where|which|who|trace|explain|name|sketch|describe|give|compare|derive|"
    r"walk|list|predict|draw|show|state|define)\b", re.I)
_COMPOUND_Q = re.compile(
    r",\s*(?:and|or)\s+(?:why|how|what|when|where|who|which)\b", re.I)
_STOP = set("""a an and are as at be but by for from has have in into is it its of on or
that the their them they this to was were what which who why will with you your how does
did do not no so than then there these those about after before can could would should""".split())
_QUOTE_OVERLAP_MIN = 0.2
_BACK_WORD_WARN = 70
DECK_CARD_CAP = 40
# Upper bound before warning: ~12 cards per 30 minutes of idea-dense talk (range 8–12).
_CARDS_PER_30MIN_BUDGET = 12
_BAD_SECTION_TITLE = re.compile(
    r"(?i)(<untitled\s+chapter|untitled\s+chapter|"
    r"part\s+\d+\s*\(\s*\d{1,2}:\d{2}"
    r"|\(\s*0:\d{1,2}:\d{2}\s*[-–]\s*0:\d{1,2}:\d{2}\s*\)|"
    r"^\s*part\s+\d+\s*[-–]\s*\d|sponsor|advertisement|promo\b)"
)
_MD_NOISE = re.compile(r"[*_`#\[\]()>|]")
_SKIP_LESSON = re.compile(
    r"\b(why|because|failed|failure|delay|delayed|yield|trade-?off|tradeoff|cost|costs|"
    r"mechanism|leak|leakage|integrat(?:e|ion)|lesson|maturity|cobalt|copper)\b",
    re.I,
)
_SKIP_OK_REASON = re.compile(r"no mechanism/cause/trade-off", re.I)


def _word_count(text: str) -> int:
    cleaned = _MD_NOISE.sub(" ", text or "")
    return len(cleaned.split())


def deck_card_budget(duration_s: int) -> int:
    """Soft card budget from video length (8–12 per 30 min, hard cap 40)."""
    d = max(0, int(duration_s or 0))
    if d == 0:
        return DECK_CARD_CAP
    # Short dense explainers (8+ min) still deserve a real deck; very short clips stay small.
    floor = 8 if d >= 480 else 5
    return min(DECK_CARD_CAP, max(floor, round((d / 1800) * _CARDS_PER_30MIN_BUDGET)))


def section_title_looks_like_raw_chapter(title: str) -> bool:
    t = (title or "").strip()
    if not t:
        return True
    return bool(_BAD_SECTION_TITLE.search(t))


def _multi_question(q: str) -> bool:
    if q.count("?") >= 2:
        return True
    return bool("?" in q and _COMPOUND_Q.search(q))


def _content_words(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9₹]+", (s or "").lower())
            if len(w) > 2 and w not in _STOP}


def _quote_answer_overlap_low(quote: str, answer: str) -> bool:
    q_words = _content_words(quote)
    if len(q_words) < 3:
        return False
    a_words = _content_words(answer)
    if not a_words:
        return True
    return len(q_words & a_words) / len(q_words) < _QUOTE_OVERLAP_MIN


def quality_warnings(deck: dict) -> list[str]:
    """Checks on the card-writing rules that a program can make. They never block a save.

    They catch form (no prompt, a person's story, a host's name), not whether a card is good."""
    sections = deck.get("sections") or []
    cards = [c for s in sections for c in s.get("cards") or []]
    n_cards = len(cards)
    n_sec = len(sections)
    host = str((deck.get("video") or {}).get("channel") or "").strip()
    out = []

    def flag(text: str, ids: list[str]) -> None:
        if ids:
            out.append(f"{text}: {', '.join(ids)}")

    def cid(c: dict) -> str:
        return str(c.get("id") or "?")

    def words(c: dict) -> str:
        return f"{c.get('q') or ''} {c.get('a') or ''}"

    # Fact and lesson cards are statements by design; only question cards must ask something.
    flag("front is a statement, not a why/how prompt",
         [cid(c) for c in cards
          if str(c.get("format") or "question") == "question"
          and "?" not in (c.get("q") or "") and not _PROMPT.match(c.get("q") or "")])
    flag("front is long (over 160 characters)", [cid(c) for c in cards if len(c.get("q") or "") > 160])
    if not deck.get("summary"):
        out.append("no summary: add a top-level \"summary\" (overview + parts) so the deck opens with the talk in brief")
    flag("front ends in broken punctuation (like \", ?\"): words were dropped",
         [cid(c) for c in cards if re.search(r"[,;:]\s*[?.!]\s*$", str(c.get("q") or ""))])
    flag("front asks more than one question",
         [cid(c) for c in cards if _multi_question(c.get("q") or "")])
    flag("quote shares little overlap with the answer; it may not support the back",
         [cid(c) for c in cards
          if _nonempty_str(c.get("quote")) and _quote_answer_overlap_low(c["quote"], c.get("a") or "")])
    flag("answer is long (over 70 words); aim for two short sentences or three bullets",
         [cid(c) for c in cards if _word_count(c.get("a") or "") > _BACK_WORD_WARN])
    from .images import image_credit_generic, image_credit_missing, image_looks_like_brand_mark
    flag("image is missing credit or license",
         [cid(c) for c in cards if isinstance(c.get("image"), dict) and image_credit_missing(c["image"])])
    flag("image credit is generic; use the author from the Commons file page",
         [cid(c) for c in cards if isinstance(c.get("image"), dict) and image_credit_generic(c["image"])])
    flag("image looks like a logo or brand mark; use a mechanism diagram or a `figure` instead",
         [cid(c) for c in cards if isinstance(c.get("image"), dict) and image_looks_like_brand_mark(c["image"])])
    flag("reads like someone's personal history; keep the idea, drop the person",
         [cid(c) for c in cards if _PERSONAL.search(words(c))])
    flag("back looks like narrative only; state the mechanism the story illustrates",
         [cid(c) for c in cards if back_looks_like_pure_narrative(c.get("a") or "")])
    flag("front uses the word 'answer'; rephrase for curious readers",
         [cid(c) for c in cards if _BANNED_FRONT_ANSWER.search(c.get("q") or "")])
    flag("question format: front must end with ?",
         [cid(c) for c in cards if card_format(c) == "question" and "?" not in (c.get("q") or "")])
    flag("fact/lesson format: front must be a statement without ?",
         [cid(c) for c in cards
          if card_format(c) in ("fact", "lesson") and "?" in (c.get("q") or "").rstrip()])
    for si, sec in enumerate(sections):
        notes = sec.get("notes")
        if isinstance(notes, list):
            bad = [f"sections[{si}].notes[{i}]"
                   for i, n in enumerate(notes)
                   if isinstance(n, str) and len(n.split()) > SECTION_NOTE_WORD_MAX]
            if bad:
                flag(f"section note over {SECTION_NOTE_WORD_MAX} words", bad)
            if len(notes) > SECTION_NOTES_MAX:
                out.append(f"sections[{si}].notes: more than {SECTION_NOTES_MAX} notes")
    fit = deck.get("fit") or {}
    if fit.get("verdict") == "skip" and n_cards > 0 and not fit.get("override"):
        out.append("fit.verdict is skip but the deck has cards; remove cards or set fit.override true if the user insisted")
    if len(host) > 3:
        flag(f"names the host or channel ({host})", [cid(c) for c in cards if host.lower() in words(c).lower()])
    if n_sec > 9:
        out.append(f"{n_sec} topics: merge into 4–9 idea topics, not one per chapter")
    elif 0 < n_sec < 4 and n_cards >= 8:
        out.append(f"{n_sec} topics: group related ideas into 4–9 named topics")
    bad_titles = [str(s.get("title") or "?")[:50] for s in sections if section_title_looks_like_raw_chapter(s.get("title") or "")]
    if bad_titles:
        out.append(
            "section title looks like a raw chapter or placeholder; name the idea instead: "
            + ", ".join(bad_titles)
        )
    duration = int((deck.get("video") or {}).get("duration_s") or 0)
    budget = deck_card_budget(duration)
    if n_cards > DECK_CARD_CAP:
        out.append(f"{n_cards} cards: hard cap is {DECK_CARD_CAP}; cut the weakest")
    elif duration > 0 and n_cards > budget:
        out.append(
            f"{n_cards} cards: budget for a {duration // 60}-minute talk is about {budget} "
            f"(~8–12 per 30 min, cap {DECK_CARD_CAP}); cut the weakest"
        )
    elif duration == 0 and n_cards > DECK_CARD_CAP:
        out.append(f"{n_cards} cards: hard cap is {DECK_CARD_CAP}; cut the weakest")
    suspect = []
    for item in deck.get("skipped") or []:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "")
        reason = str(item.get("reason") or "")
        if _SKIP_OK_REASON.search(reason):
            continue
        blob = f"{title} {reason}"
        if _SKIP_LESSON.search(blob):
            suspect.append(title[:60] or "?")
    if suspect:
        out.append(
            "skipped entry may teach a mechanism, failure, or trade-off; make a card or set "
            f"reason to 'no mechanism/cause/trade-off': {', '.join(suspect)}")
    return out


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
    d["slug"] = resolve_slug_collision(d)
    d.setdefault("created", today or _dt.date.today().isoformat())
    if profile_name and not d.get("profile_used"):
        d["profile_used"] = profile_name
    video = d.get("video")
    if isinstance(video, dict):
        if isinstance(video.get("url"), str) and YOUTUBE_ID_RE.match(video["url"].strip()):
            video["url"] = f"https://www.youtube.com/watch?v={video['url'].strip()}"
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
            if isinstance(card, dict):
                if not card.get("id"):
                    card["id"] = f"{prefix}-{n}"
                card.setdefault("format", "question")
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
