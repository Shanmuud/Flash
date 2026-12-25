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
import urllib.request
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable, List, Mapping, Optional

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

from .deck import KIND_LABELS, KINDS, lens, timestamp_url
from .export_anki import markdown_to_html
from .figures import figure_html
from .images import image_html

PKG = Path(__file__).resolve().parent
TEMPLATES = PKG / "templates"
STATIC = PKG / "static"

_MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()

# The leaves of the card-writing decision tree (see guidelines.py), in the order
# the guidelines ask the agent to try them.
KIND_INFO = [
    {"kind": "surprise", "label": "Wait, what?", "trigger": "It breaks what you'd expect",
     "rule": "Ask for what's really going on."},
    {"kind": "aha", "label": "Aha", "trigger": "A reason that makes something click",
     "rule": "Ask why. The answer gives the reason."},
    {"kind": "unique", "label": "Only here", "trigger": "An inside story you'd only get from this episode",
     "rule": "Keep what it shows, not who it happened to."},
    {"kind": "model", "label": "How it works", "trigger": "A mechanism or path you could draw",
     "rule": "Trace it, or name the steps."},
    {"kind": "debate", "label": "Opinion", "trigger": "One person's view, a prediction, or a disagreement",
     "rule": "Say it's an argument, and keep the hedges."},
    {"kind": "number", "label": "Number to keep", "trigger": "A number the argument rests on",
     "rule": "Orders of magnitude, never trivia."},
    {"kind": "term", "label": "Word to know", "trigger": "Jargon the rest of the episode needs",
     "rule": "Ask what it does."},
]
_ATTRIBUTION = re.compile(
    r"\b(according to|in (?:his|her|their) (?:view|words)|predicts?|predicted|argues?|argued|"
    r"(?:guest|speaker|host|founder|he|she|they)\s+(?:says|said|thinks|believes|expects|suggests|claims))\b",
    re.I)


def asset_version() -> str:
    """Short hash of the shipped CSS/JS, appended as ?v= so browsers and CDNs never serve stale assets."""
    import hashlib

    h = hashlib.sha1(usedforsecurity=False)
    static = Path(__file__).parent / "static"
    for f in sorted(static.glob("*")):
        if f.is_file() and f.suffix in (".css", ".js"):
            h.update(f.name.encode())
            h.update(f.read_bytes())
    return h.hexdigest()[:10]


def _env() -> Environment:
    """The template environment for the assets as they are on disk now."""
    return _env_for(str(TEMPLATES), asset_version())


@lru_cache(maxsize=4)
def _env_for(templates: str, asset_v: str) -> Environment:
    """One environment per asset version, so a site build compiles each template once, not once per page.

    asset_v is part of the key: editing a stylesheet gives a new environment, never a stale ?v=.
    Edited templates still reload, because Jinja checks their modification time.
    """
    env = Environment(
        loader=FileSystemLoader(templates),
        autoescape=select_autoescape(["html", "xml"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.globals["asset_v"] = asset_v
    env.filters["web_url"] = lambda u: u if isinstance(u, str) and u.strip().lower().startswith(("http://", "https://")) else "#"
    return env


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


def duration_label(seconds) -> str:
    s = int(seconds or 0)
    if not s:
        return ""
    h, m = s // 3600, s % 3600 // 60
    return f"{h}h {m:02d}m" if h else f"{m}m"


_NAMED = re.compile(r"\bper (?:[A-Z][a-z]+)(?: [A-Z][a-z]+)?")


def attribution_phrase(card: Mapping[str, Any]) -> str:
    """Who holds the view: the card's `who` field, else wording like "per Harshil" or "argues"."""
    if _nonempty(card.get("who")):
        return str(card["who"]).strip()
    text = f"{card.get('q') or ''} {card.get('a') or ''}"
    m = _NAMED.search(text) or _ATTRIBUTION.search(text)
    return m.group(0).strip() if m else ""


def is_attributed(card: Mapping[str, Any]) -> bool:
    """True if the card is someone's view: an Opinion card, a `who`, or wording that names who holds it."""
    if (card.get("kind") or "") == "debate" or _nonempty(card.get("who")):
        return True
    return bool(attribution_phrase(card))


def _nonempty(v: Any) -> bool:
    return isinstance(v, str) and bool(v.strip())


# ------------------------------------------------------------ transcript quotes
_TS_LINE = re.compile(r"^\[(?:(\d+):)?(\d+):(\d+)\]\s*(?:\[([^\]]+)\]\s*)?(.*)$")
_STOP = set("""a an and are as at be but by for from has have in into is it its of on or
that the their them they this to was were what which who why will with you your how does
did do not no so than then there these those about after before can could would should""".split())


def parse_transcript(text: str) -> List[tuple]:
    """[(t_s, speaker, text)] from transcript.md lines like "[1:02:03] [Name] words"."""
    out, speaker = [], ""
    for line in (text or "").splitlines():
        m = _TS_LINE.match(line.strip())
        if not m:
            continue
        h, mi, se, who, body = m.groups()
        if who:
            speaker = who
        out.append((int(h or 0) * 3600 + int(mi) * 60 + int(se), speaker, body.strip()))
    return out


def _words(s: str) -> set:
    return {w for w in re.findall(r"[a-z0-9₹]+", (s or "").lower()) if len(w) > 2 and w not in _STOP}


def _norm(s: str) -> str:
    """Lowercase words only, so a quote matches the transcript despite punctuation, tags and dashes."""
    s = re.sub(r"\[[^\]]*\]", " ", s or "")
    return " ".join(re.findall(r"[a-z0-9₹%]+", s.lower()))


def verify_quote(card: Mapping[str, Any], segs: List[tuple]) -> Optional[dict]:
    """The card's own `quote`, if it appears word for word in the transcript; else None.

    Quotes are chosen by the agent for each card. This only checks they are real, so the
    page never shows a line as evidence unless it was actually said."""
    q = card.get("quote")
    if not _nonempty(q) or not segs:
        return None
    want = _norm(q)
    if len(want) < 12:
        return None
    found, where = None, ""
    for st, _who, body in segs:                      # inside one timestamped paragraph
        if want in _norm(body):
            found, where = st, _norm(body)
            break
    if found is None:                                # or running across a paragraph break
        for i in range(len(segs) - 1):
            if want in _norm(segs[i][2] + " " + segs[i + 1][2]):
                found = segs[i][0]
                break
    if found is None:
        return None
    # Paragraphs can run a minute or more: place the quote by how far into its paragraph it sits.
    later = [st for st, _w, _b in segs if st > found]
    at = where.find(want)
    if later and at > 0:
        found = int(found + (min(later) - found) * at / len(where))
    return {"text": str(q).strip(), "t": found, "ts": short_ts(found)}


def unverified_quotes(deck: Mapping[str, Any], transcript: str) -> List[str]:
    """Ids of cards whose `quote` is not found word for word in the transcript."""
    segs = parse_transcript(transcript)
    bad = []
    for section in deck.get("sections") or []:
        for card in section.get("cards") or []:
            if _nonempty(card.get("quote")) and not verify_quote(card, segs):
                bad.append(card.get("id") or "?")
    return bad


def kind_counts(deck: Mapping[str, Any]) -> List[dict]:
    counts = {k: 0 for k in KINDS}
    for section in deck.get("sections") or []:
        for card in section.get("cards") or []:
            k = lens(card.get("kind") or "")
            if k in counts:
                counts[k] += 1
    total = sum(counts.values()) or 1
    return [dict(info, count=counts.get(info["kind"], 0),
                 pct=round(100 * counts.get(info["kind"], 0) / total))
            for info in KIND_INFO]


def cards_per_section_target(deck: Mapping[str, Any]) -> List[int]:
    """The [min, max] cards-per-section the deck was written against (profile, else 3-6)."""
    try:
        from .profile import load_profile
        prof = load_profile()
        if prof.get("name", "default") == (deck.get("profile_used") or "default"):
            cps = prof.get("cards_per_section") or [3, 6]
            if len(cps) == 2:
                return [int(cps[0]), int(cps[1])]
    except Exception:  # noqa: BLE001, S110 - rendering must not fail on a bad profile
        pass  # nosec B110
    return [3, 6]


def md(text: str) -> Markup:
    return Markup(markdown_to_html(text or ""))  # noqa: S704  # nosec B704 - markdown_to_html escapes first (tests/test_security.py)


def card_count(deck: Mapping[str, Any]) -> int:
    return sum(len(s.get("cards") or []) for s in deck.get("sections") or [])


FORMAT_LABELS = {"question": "", "fact": "Did you know?", "lesson": "Lesson"}


def card_format(card: Mapping[str, Any]) -> str:
    """question (default), fact or lesson. Unknown values fall back to question for display."""
    f = str(card.get("format") or "question").strip().lower()
    return f if f in FORMAT_LABELS else "question"


def section_notes(section: Mapping[str, Any]) -> List[Markup]:
    notes = section.get("notes") or []
    if not isinstance(notes, list):
        return []
    return [md(str(n)) for n in notes if isinstance(n, str) and n.strip()][:4]


def flatten_cards(deck: Mapping[str, Any], segs: Optional[List[tuple]] = None) -> List[dict]:
    """Stable list of {id, q, a, q_html, a_html, kind, t_s, section, n} for review mode."""
    out: List[dict] = []
    n = 0
    secs = deck.get("sections") or []
    for si, section in enumerate(secs):
        title = section.get("title") or ""
        start = section.get("start_s") or 0
        end = secs[si + 1].get("start_s") if si + 1 < len(secs) else None
        for card in section.get("cards") or []:
            n += 1
            t = card.get("t_s")
            in_section = None if t is None else (t >= start and (end is None or t < end))
            out.append({
                "id": card.get("id") or f"card-{n}",
                "q": card.get("q") or "",
                "a": card.get("a") or "",
                "q_html": markdown_to_html(card.get("q") or ""),
                "a_html": markdown_to_html(card.get("a") or ""),
                "fig_html": figure_html(card.get("figure")) + image_html(card.get("image")),
                "kind": lens(card.get("kind") or ""),
                "label": KIND_LABELS.get(lens(card.get("kind") or ""), ""),
                "format": card_format(card),
                "format_label": FORMAT_LABELS[card_format(card)],
                "cue": card.get("cue") or "",
                "t_s": card.get("t_s"),
                "in_section": in_section,
                "section": title,
                "n": n,
                "attributed": is_attributed(card),
                "attribution": attribution_phrase(card),
                "who": (card.get("who") or "").strip(),
                "quote": verify_quote(card, segs or []),
            })
    return out


_KATEX_VERSION = "0.16.22"
_KATEX_BASE = f"https://cdn.jsdelivr.net/npm/katex@{_KATEX_VERSION}/dist"
_KATEX_FILES = (
    "katex.min.css",
    "katex.min.js",
    "contrib/auto-render.min.js",
)


@dataclass(frozen=True)
class RenderOptions:
    site: bool = False
    static_prefix: str = "static"
    library_href: str | None = None
    copy_static: bool = True
    include_transcript_embed: bool = True
    show_transcript_download: bool = True


def _copy_static(dest_dir: Path) -> None:
    """Copy static/ (including fonts/) next to the output so file:// works."""
    if STATIC.is_dir():
        shutil.copytree(STATIC, dest_dir, dirs_exist_ok=True)


@lru_cache(maxsize=len(_KATEX_FILES))
def _katex_file(name: str) -> bytes:
    """Download one pinned KaTeX file, at most once per process. A failed download is not remembered."""
    req = urllib.request.Request(f"{_KATEX_BASE}/{name}", headers={"User-Agent": "podcast-flashcards/0.1"})  # noqa: S310 - fixed https CDN URL
    with urllib.request.urlopen(req, timeout=120) as resp:  # noqa: S310  # nosec B310 - fixed https CDN URL
        return resp.read()


def _ensure_katex_in_static(static_dir: Path) -> None:
    """Vendor KaTeX under static/katex/ for published sites (no CDN)."""
    dest = static_dir / "katex"
    bundled = STATIC / "katex"
    if bundled.is_dir() and all((bundled / name.split("/")[-1]).is_file() for name in _KATEX_FILES):
        shutil.copytree(bundled, dest, dirs_exist_ok=True)
        return
    dest.mkdir(parents=True, exist_ok=True)
    for name in _KATEX_FILES:
        target = dest / Path(name).name
        if target.is_file() and target.stat().st_size > 100:
            continue
        target.write_bytes(_katex_file(name))  # flat, where _katex_urls points the pages


def _katex_urls(opts: RenderOptions) -> tuple[str, str, str]:
    if opts.site:
        p = opts.static_prefix.rstrip("/")
        return (
            f"{p}/katex/katex.min.css",
            f"{p}/katex/katex.min.js",
            f"{p}/katex/auto-render.min.js",
        )
    base = f"https://cdn.jsdelivr.net/npm/katex@{_KATEX_VERSION}/dist"
    return (
        f"{base}/katex.min.css",
        f"{base}/katex.min.js",
        f"{base}/contrib/auto-render.min.js",
    )


def _read_transcript(out_dir: Path) -> str:
    path = Path(out_dir) / "transcript.md"
    return path.read_text(encoding="utf-8") if path.is_file() else ""


# ------------------------------------------------------------------- pages
def render_deck(
    deck_dict: dict,
    out_dir,
    *,
    transcript_text: str | None = None,
    opts: RenderOptions | None = None,
) -> Path:
    """Write `<out_dir>/index.html` plus a copy of static assets. Return that path."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    opts = opts or RenderOptions()
    if opts.copy_static:
        _copy_static(out / "static")
        if opts.site:
            _ensure_katex_in_static(out / "static")

    video = deck_dict.get("video") or {}
    url = video.get("url") or ""
    transcript = transcript_text if transcript_text is not None else _read_transcript(out)
    segs = parse_transcript(transcript)
    sections = []
    for si, section in enumerate(deck_dict.get("sections") or [], start=1):
        start = section.get("start_s") or 0
        cards = []
        for i, card in enumerate(section.get("cards") or [], start=1):
            t_s = card.get("t_s")
            cards.append({
                "id": card.get("id") or f"card-{i}",
                "n": i,
                "kind": lens(card.get("kind") or ""),
                "label": KIND_LABELS.get(lens(card.get("kind") or ""), ""),
                "format": card_format(card),
                "format_label": FORMAT_LABELS[card_format(card)],
                "cue": card.get("cue") or "",
                "q_html": md(card.get("q")),
                "a_html": md(card.get("a")),
                "figure": Markup(figure_html(card.get("figure")) + image_html(card.get("image"))),  # noqa: S704  # nosec B704 - both escape every value
                "watch_url": youtube_at(url, t_s) if (t_s is not None and url) else None,
                "ts": short_ts(t_s) if t_s is not None else "",
                "quote": verify_quote(card, segs),
            })
        sections.append({"title": section.get("title") or "", "cards": cards, "n": si,
                         "notes": section_notes(section),
                         "watch_url": youtube_at(url, start) if url else None, "ts": short_ts(start)})

    title, subtitle = split_title(deck_dict.get("title") or "")
    n_cards = card_count(deck_dict)
    meta = ["FLASHCARDS", month_label(deck_dict.get("created") or ""),
            f"{n_cards} CARD{'' if n_cards == 1 else 'S'}"]
    if opts.library_href is not None:
        library_href = opts.library_href
    else:
        in_library = out.parent.name == "decks"
        library_href = "../../index.html" if in_library else None

    katex_css, katex_js, katex_auto = _katex_urls(opts)
    summary = None
    sm = deck_dict.get("summary")
    if isinstance(sm, dict) and isinstance(sm.get("overview"), str) and sm["overview"].strip():
        vurl = str(video.get("url") or "")
        parts = []
        for part in sm.get("parts") or []:
            if not isinstance(part, dict) or not str(part.get("text") or "").strip():
                continue
            t = part.get("t_s")
            ok_t = isinstance(t, (int, float)) and not isinstance(t, bool) and t >= 0
            parts.append({"title": str(part.get("title") or "").strip(), "text_html": md(str(part["text"])),
                          "ts": short_ts(t) if ok_t else "", "watch_url": youtube_at(vurl, t) if ok_t and vurl else ""})
        summary = {"overview_html": md(sm["overview"]), "parts": parts}
    common = dict(
        deck=deck_dict,
        summary=summary,
        video=video,
        title=title,
        subtitle=subtitle,
        meta=" · ".join(m for m in meta if m),
        month=month_label(deck_dict.get("created") or ""),
        sections=sections,
        n_cards=n_cards,
        n_sections=len(sections),
        duration=duration_label(video.get("duration_s")),
        kinds=kind_counts(deck_dict),
        skipped=deck_dict.get("skipped") or [],
        library_href=library_href,
        review_cards=flatten_cards(deck_dict, segs),
        static_prefix=opts.static_prefix,
        publish_site=opts.site,
        show_transcript_download=opts.show_transcript_download,
        include_transcript_embed=opts.include_transcript_embed,
        katex_css=katex_css,
        katex_js=katex_js,
        katex_auto_js=katex_auto,
    )
    env = _env()
    embed_tx = transcript if opts.include_transcript_embed else ""
    html = env.get_template("deck.html").render(transcript=embed_tx, **common)
    dest = out / "index.html"
    dest.write_text(html, encoding="utf-8")

    core = sum(k["count"] for k in common["kinds"] if k["kind"] in ("surprise", "aha", "model", "unique"))
    core_pct = round(100 * core / n_cards) if n_cards else 0
    lo, hi = cards_per_section_target(deck_dict)
    shape = [{"n": x["n"], "title": x["title"], "count": len(x["cards"]),
              "status": "under" if len(x["cards"]) < lo else "over" if len(x["cards"]) > hi else "ok"}
             for x in sections]
    how = env.get_template("how.html").render(
        target=[lo, hi], shape=shape,
        shape_max=max([hi + 2] + [x["count"] for x in shape]),
        profile_name=deck_dict.get("profile_used") or "default",
        core_pct=core_pct,
        n_single=sum(1 for x in sections if len(x["cards"]) == 1),
        **common)
    (out / "how.html").write_text(how, encoding="utf-8")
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
            "thumbnail": (data.get("video") or {}).get("thumbnail") or "",
            "created": data.get("created") or "",
            "cards": n,
            "meta": " · ".join(x for x in (month_label(data.get("created") or ""),
                                           f"{n} CARD{'' if n == 1 else 'S'}") if x),
            "href": f"decks/{folder.name}/index.html",
            # Review progress lives in the browser under pf:<slug>:<card id>; the library
            # reads it to show what's due, so it needs every card id.
            "card_ids": [str(c.get("id")) for sec in data.get("sections") or []
                         for c in sec.get("cards") or [] if isinstance(c, dict) and c.get("id")],
        }


_INDEX_HREF_RE = re.compile(r'href="decks/([^"/]+)/index\.html"')


def _deck_folder_slugs(library_dir: Path) -> set[str]:
    root = library_dir / "decks"
    if not root.is_dir():
        return set()
    return {p.name for p in root.iterdir() if p.is_dir() and (p / "deck.json").is_file()}


def _slugs_in_library_index(index: Path) -> set[str]:
    if not index.is_file():
        return set()
    return set(_INDEX_HREF_RE.findall(index.read_text(encoding="utf-8")))


def library_index_stale(library_dir: Path) -> bool:
    """True when index.html is missing or does not list every deck folder with deck.json."""
    index = Path(library_dir) / "index.html"
    return not index.is_file() or _deck_folder_slugs(Path(library_dir)) != _slugs_in_library_index(index)


def ensure_library_index(library_dir) -> Path:
    """Create or refresh `<library>/index.html` when missing or out of date with decks/."""
    lib = Path(library_dir)
    if library_index_stale(lib):
        return render_index(lib)
    return lib / "index.html"


def render_index(library_dir) -> Path:
    """Write `<library>/index.html` listing every `decks/*/deck.json`, newest first."""
    lib = Path(library_dir)
    lib.mkdir(parents=True, exist_ok=True)
    _copy_static(lib / "static")
    decks = sorted(_iter_library_decks(lib), key=lambda d: (d["created"], d["slug"]), reverse=True)
    lib_data = [{"slug": d["slug"], "href": d["href"], "title": d["title"], "ids": d.get("card_ids", [])}
                for d in decks]
    html = _env().get_template("library.html").render(
        decks=decks,
        n_decks=len(decks),
        lib_data=lib_data,
        static_prefix="static",
    )
    dest = lib / "index.html"
    dest.write_text(html, encoding="utf-8")
    return dest


def _site_snippets(github_repo: str, revision: str) -> tuple[dict, str, bool]:
    """Install snippets for the public site. Until the repo is public they point at a local checkout,
    so the page never shows an OWNER/ placeholder."""
    from .install_snippets import cursor_deeplink, mcp_snippets, repo_is_unpublished

    repo = github_repo or "OWNER/podcast-flashcards"
    unpublished = repo_is_unpublished(repo)
    snippets = mcp_snippets(repo, revision)
    if unpublished:
        local = "/path/to/podcast-flashcards"
        git_from = f"git+https://github.com/{repo}.git@{revision}"
        git_bare = f"git+https://github.com/{repo}.git"
        snippets = {k: v.replace(git_from, local).replace(git_bare, local).replace(repo, local)
                    for k, v in snippets.items()}
    deeplink = cursor_deeplink(json.loads(snippets["cursor_json"]))
    return snippets, deeplink, unpublished


_EMPTY_LANDING = {"demo": None, "showcase": [], "notes": None, "stack": [], "preview": None}


def render_site_index(out_dir: Path, decks: list[dict], samples: Optional[list[dict]] = None,
                      github_repo: str = "", revision: str = "main", landing: Optional[dict] = None) -> Path:
    """The front page at the site root: one column of today's paper, and the website right below it."""
    out = Path(out_dir)
    snippets, deeplink, unpublished = _site_snippets(github_repo, revision)
    html = _env().get_template("site_front.html").render(
        page="front",
        decks=decks,
        n_decks=len(decks),
        total_cards=sum(int(d.get("cards") or 0) for d in decks),
        samples=[dict(c, a_html=md(c.get("a", ""))) for c in (samples or [])],
        snippets=snippets,
        deeplink=deeplink,
        repo_unpublished=unpublished,
        github_repo=github_repo,
        github_revision=revision,
        landing=landing or _EMPTY_LANDING,
        static_prefix="static",
        root="",
    )
    dest = out / "index.html"
    dest.write_text(html, encoding="utf-8")
    return dest


_HOME_REDIRECT = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>flash</title>
<meta http-equiv="refresh" content="0; url=../index.html#site">
<link rel="canonical" href="../index.html">
<script>location.replace("../index.html#site")</script></head>
<body><p><a href="../index.html#site">flash has moved to the front page.</a></p></body></html>
"""


SITE_PAGES = ("home", "decks", "guide", "install")


def render_site_page(out_dir: Path, page: str, *, decks: Optional[list[dict]] = None,
                     landing: Optional[dict] = None, github_repo: str = "", revision: str = "main") -> Path:
    """One page of the website (home/, decks/, guide/, install/). Pages sit one folder deep."""
    if page not in SITE_PAGES:
        raise ValueError(f"unknown site page: {page}")
    decks = decks or []
    snippets, deeplink, unpublished = _site_snippets(github_repo, revision)
    out = Path(out_dir) / page
    out.mkdir(parents=True, exist_ok=True)
    if page == "home":  # the home page lives at the root now, under the paper; keep old links working
        dest = out / "index.html"
        dest.write_text(_HOME_REDIRECT, encoding="utf-8")
        return dest
    html = _env().get_template(f"site_{page}.html").render(
        page=page,
        decks=decks,
        n_decks=len(decks),
        total_cards=sum(int(d.get("cards") or 0) for d in decks),
        landing=landing or _EMPTY_LANDING,
        snippets=snippets,
        deeplink=deeplink,
        repo_unpublished=unpublished,
        github_repo=github_repo,
        github_revision=revision,
        static_prefix="../static",
        root="../",
    )
    dest = out / "index.html"
    dest.write_text(html, encoding="utf-8")
    return dest


def render_install(install_dir: Path, github_repo: str, revision: str) -> Path:
    """The site's install page (kept for callers that only want this one page)."""
    return render_site_page(Path(install_dir).parent, "install", github_repo=github_repo, revision=revision)
