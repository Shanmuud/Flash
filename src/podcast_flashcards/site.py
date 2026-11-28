"""Build a static publish tree for flash.rishi.boo (no transcript, shared static/)."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
from typing import Iterable, Sequence

from . import deck as deckmod
from . import profile as profmod
from .export_anki import export_anki
from .export_md import export_md
from .render import SITE_PAGES, RenderOptions, _copy_static, _ensure_katex_in_static, render_deck, render_site_index, render_site_page
from .site_config import GITHUB_REPO, GITHUB_REVISION

_TRANSCRIPT_NAME = "transcript.md"
_SKIP_COPY = frozenset({_TRANSCRIPT_NAME, "source.json"})
_SKIP_PREFIXES = ("deck.backup", "deck.v")


def _skip_file(name: str) -> bool:
    if name in _SKIP_COPY:
        return True
    return any(name.startswith(p) for p in _SKIP_PREFIXES)


def _iter_decks(library: Path, only_slugs: Sequence[str] | None) -> Iterable[tuple[Path, dict]]:
    root = library / "decks"
    if not root.is_dir():
        return
    allow = {s.strip() for s in only_slugs or [] if s.strip()}
    for folder in sorted(p for p in root.iterdir() if p.is_dir()):
        path = folder / "deck.json"
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        slug = str(data.get("slug") or folder.name)
        if allow and slug not in allow and folder.name not in allow:
            continue
        yield folder, data


def _copy_assets(src: Path, dest: Path) -> None:
    assets = src / "assets"
    if not assets.is_dir():
        return
    out = dest / "assets"
    out.mkdir(parents=True, exist_ok=True)
    for p in assets.iterdir():
        if p.is_file():
            shutil.copy2(p, out / p.name)


def _ensure_exports(deck: dict, deck_src: Path, out: Path) -> None:
    apkg = deck_src / "flashcards.apkg"
    md = deck_src / "flashcards.md"
    if apkg.is_file():
        shutil.copy2(apkg, out / "flashcards.apkg")
    else:
        export_anki(deck, out / "flashcards.apkg")
    if md.is_file():
        shutil.copy2(md, out / "flashcards.md")
    else:
        export_md(deck, out / "flashcards.md")


def _sample_card(data: dict, slug: str, deck_title: str) -> dict | None:
    """One showcase card per deck for the landing page: prefer a card with a local image."""
    from .render import short_ts, youtube_at

    cards = [c for s in data.get("sections") or [] for c in s.get("cards") or []]
    if not cards:
        return None
    pick = next((c for c in cards if (c.get("image") or {}).get("local")), cards[0])
    img = pick.get("image") or {}
    url = (data.get("video") or {}).get("url") or ""
    t = pick.get("t_s")
    return {
        "q": pick.get("q", ""),
        "format_label": {"fact": "Did you know?", "lesson": "Lesson"}.get(str(pick.get("format") or ""), ""),
        "a": pick.get("a", ""),
        "quote": pick.get("quote", ""),
        "ts": short_ts(t) if isinstance(t, (int, float)) else "",
        "video_at": youtube_at(url, t) if url else "",
        "deck_title": deck_title,
        "deck_href": f"{slug}/index.html",
        "img": f"{slug}/{img['local']}" if img.get("local") else "",
        "img_alt": img.get("alt", ""),
        "credit": img.get("credit", ""),
        "license": img.get("license", ""),
        "source_page": img.get("source_page", ""),
    }


def build_site(
    out_dir: str | Path,
    library: str | Path | None = None,
    *,
    only_slugs: Sequence[str] | None = None,
) -> Path:
    """Write a static site to ``out_dir``. Returns ``out_dir``."""
    lib = Path(library or profmod.home_dir())
    out = Path(out_dir)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    render_opts = RenderOptions(
        site=True,
        static_prefix="../static",
        library_href="../decks/index.html",
        copy_static=False,
        include_transcript_embed=False,
        show_transcript_download=False,
    )
    shared_static = out / "static"
    _copy_static(shared_static)
    _ensure_katex_in_static(shared_static)

    decks_meta = []
    sample_pool: list = []
    raw_decks: list = []
    for deck_src, data in _iter_decks(lib, only_slugs):
        slug = str(data.get("slug") or deck_src.name)
        dest = out / slug
        dest.mkdir(parents=True, exist_ok=True)
        tx_path = deck_src / _TRANSCRIPT_NAME
        transcript = tx_path.read_text(encoding="utf-8") if tx_path.is_file() else ""
        render_deck(data, dest, transcript_text=transcript, opts=render_opts)
        _ensure_exports(data, deck_src, dest)
        _copy_assets(deck_src, dest)

        topics = [str(s.get("title") or "").strip() for s in data.get("sections") or []]
        topics = [t for t in topics if t]
        from .render import month_label, split_title

        title, subtitle = split_title(data.get("title") or slug)
        decks_meta.append({
            "slug": slug,
            "href": f"{slug}/index.html",
            "title": title,
            "subtitle": subtitle,
            "full_title": data.get("title") or slug,
            "created": data.get("created") or "",
            "date_label": month_label(data.get("created") or ""),
            "cards": deckmod.count_cards(data),
            "topics": topics,
            "topics_line": " · ".join(topics[:4]) + ("…" if len(topics) > 4 else ""),
            "thumb": (data.get("video") or {}).get("thumbnail") or "",
            "channel": (data.get("video") or {}).get("channel") or "",
        })
        sample_pool.append(_sample_card(data, slug, title))
        raw_decks.append((slug, data))

    decks_meta.sort(key=lambda d: (d["created"], d["slug"]), reverse=True)
    samples = [c for c in sample_pool if c and c.get("img")] + [c for c in sample_pool if c and not c.get("img")]
    from .landing_data import build_landing_data

    landing = build_landing_data(raw_decks)
    render_site_index(out, decks_meta, samples[:3], GITHUB_REPO, GITHUB_REVISION, landing=landing)
    for page in SITE_PAGES:
        render_site_page(out, page, decks=decks_meta, landing=landing,
                         github_repo=GITHUB_REPO, revision=GITHUB_REVISION)
    return out


def collect_site_paths(out: Path) -> list[str]:
    return sorted(str(p.relative_to(out)).replace("\\", "/") for p in out.rglob("*") if p.is_file())


def paths_with_transcript(out: Path) -> list[str]:
    return [p for p in collect_site_paths(out) if Path(p).name == _TRANSCRIPT_NAME]


def build_site_cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="podcast-flashcards site")
    parser.add_argument("out_dir", help="Output directory (e.g. site/dist)")
    parser.add_argument("--library", default=None, help="Library root (default: PODCAST_FLASHCARDS_HOME)")
    parser.add_argument("--only", action="append", default=[], help="Include only this deck slug (repeatable)")
    args = parser.parse_args(argv)
    only = args.only or None
    path = build_site(args.out_dir, args.library, only_slugs=only)
    n = sum(1 for _ in _iter_decks(Path(args.library or profmod.home_dir()), only))
    print(f"Built site at {path} ({n} deck(s))")
    return 0