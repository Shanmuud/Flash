import base64
import json
import re
from pathlib import Path

import pytest

from podcast_flashcards.install_snippets import cursor_deeplink, mcp_snippets
from podcast_flashcards.site import build_site, paths_with_transcript

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "sample_deck.json"
INTEL_SLUG = "what-will-computer-chips-look-like-in-2045"


@pytest.fixture
def mini_library(tmp_path):
    deck = json.loads(FIXTURE.read_text(encoding="utf-8"))
    deck_dir = tmp_path / "decks" / deck["slug"]
    deck_dir.mkdir(parents=True)
    (deck_dir / "deck.json").write_text(json.dumps(deck), encoding="utf-8")
    (deck_dir / "transcript.md").write_text(
        "[0:01] [Host] Sample line for quotes.\n[8:17] We start from board playouts.\n",
        encoding="utf-8",
    )
    return tmp_path


def test_site_excludes_transcript(mini_library, tmp_path):
    out = build_site(tmp_path / "dist", mini_library)
    assert paths_with_transcript(out) == []
    assert not any("deck.backup" in str(p) for p in out.rglob("*"))
    slug = json.loads(FIXTURE.read_text())["slug"]
    assert (out / slug / "index.html").is_file()
    assert (out / slug / "how.html").is_file()
    assert (out / slug / "flashcards.apkg").is_file()
    assert not (out / slug / "transcript.md").is_file()


def test_site_links_resolve(mini_library, tmp_path):
    out = build_site(tmp_path / "dist", mini_library)
    index = (out / "index.html").read_text(encoding="utf-8")
    hrefs = re.findall(r'href="([^"#]+)"', index)
    for href in hrefs:
        if href.startswith(("http", "cursor:", "data:")):
            continue
        assert (out / href.split("?", 1)[0]).is_file(), href


def test_install_page_snippets(mini_library, tmp_path):
    out = build_site(tmp_path / "dist", mini_library)
    html = (out / "install" / "index.html").read_text(encoding="utf-8")
    assert "Before you start" in html and "docs.astral.sh/uv/" in html
    assert "macOS" in html and "Approve" in html
    from podcast_flashcards.site_config import GITHUB_REPO
    assert "Not published yet" not in html and "OWNER" not in html          # the real repo is configured
    assert f"git+https://github.com/{GITHUB_REPO}.git" in html
    assert "make flashcards from" in html


def test_install_page_published_snippets(tmp_path):
    deck = json.loads(FIXTURE.read_text(encoding="utf-8"))
    lib = tmp_path / "lib"
    deck_dir = lib / "decks" / deck["slug"]
    deck_dir.mkdir(parents=True)
    (deck_dir / "deck.json").write_text(json.dumps(deck), encoding="utf-8")
    from podcast_flashcards.render import render_install
    from podcast_flashcards.site_config import GITHUB_REVISION

    render_install(tmp_path / "install", "acme/podcast-flashcards", GITHUB_REVISION)
    html = (tmp_path / "install" / "index.html").read_text(encoding="utf-8")
    snips = mcp_snippets("acme/podcast-flashcards", "main")
    assert snips["claude"] in html
    assert "[mcp_servers.flash]" in html


def test_cursor_deeplink_decodes():
    cfg = {"mcpServers": {"podcast-flashcards": {"command": "uvx", "args": ["podcast-flashcards"]}}}
    link = cursor_deeplink(cfg)
    assert link.startswith("cursor://anysphere.cursor-deeplink/mcp/install?")
    b64 = link.split("config=", 1)[1]
    pad = "=" * (-len(b64) % 4)
    decoded = json.loads(base64.urlsafe_b64decode(b64 + pad))
    assert decoded == cfg


def test_site_only_filter(mini_library, tmp_path):
    slug = json.loads(FIXTURE.read_text(encoding="utf-8"))["slug"]
    out = build_site(tmp_path / "dist", mini_library, only_slugs=["other"])
    assert not (out / slug).is_dir()
    assert "No decks published yet." in (out / "index.html").read_text(encoding="utf-8")

def test_landing_shows_all_install_paths_when_published(tmp_path):
    from podcast_flashcards.render import render_site_index

    render_site_index(tmp_path, [], [], "acme/podcast-flashcards", "main")
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert "claude plugin marketplace add acme/podcast-flashcards" in html
    assert "codex plugin add flash@flash" in html
    assert "npx skills add acme/podcast-flashcards" in html
    assert "[mcp_servers.flash]" in html
    assert "OWNER" not in html and "Coming soon" not in html


def test_landing_unpublished_never_shows_owner_placeholder(tmp_path):
    from podcast_flashcards.render import render_site_index

    render_site_index(tmp_path, [], [], "OWNER/podcast-flashcards", "main")
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert "OWNER" not in html and "Coming soon" in html


def test_landing_uses_real_cards_notes_and_demo_numbers(tmp_path):
    """The landing page is built from library decks: one card per style, a notes example, real counts."""
    import json as _json

    lib = tmp_path / "lib"
    d = lib / "decks" / "talk"
    d.mkdir(parents=True)
    deck = {
        "schema": 1, "slug": "talk", "title": "Chips: how they are made", "created": "2026-11-27",
        "video": {"url": "https://www.youtube.com/watch?v=dX9CGRZwD-w", "id": "dX9CGRZwD-w", "channel": "Branch", "duration_s": 1680},
        "fit": {"verdict": "good", "category": "Education", "reasons": []},
        "sections": [{"title": "Fab scale", "notes": ["A fab runs **thousands** of steps.", "Tools cost millions."], "cards": [
            {"id": "q1", "format": "question", "q": "Why does a wafer need so many steps?", "a": "Each layer repeats the same loop.", "kind": "model"},
            {"id": "f1", "format": "fact", "q": "A top litho tool costs about $170 million.", "a": "That is why fabs run them nonstop.", "kind": "number"},
            {"id": "l1", "format": "lesson", "q": "Every layer is the same loop: coat, pattern, etch, fill.", "a": "So yield problems compound.", "kind": "aha"},
        ]}],
    }
    (d / "deck.json").write_text(_json.dumps(deck), encoding="utf-8")
    out = build_site(tmp_path / "dist", lib)
    html = (out / "index.html").read_text(encoding="utf-8")
    assert "youtu.be/dX9CGRZwD-w" in html                      # demo uses the real link
    for text in ("Did you know?", "Lesson", "A top litho tool costs about $170 million.", "Fab scale"):
        assert text in html, text
    assert "<b>thousands</b>" in html                           # notes are rendered markdown
    assert "builtin_function" not in html


def test_assets_are_versioned_so_updates_are_never_stale(mini_library, tmp_path):
    from podcast_flashcards.render import asset_version

    out = build_site(tmp_path / "dist", mini_library)
    html = (out / "index.html").read_text(encoding="utf-8")
    v = asset_version()
    assert f"site.css?v={v}" in html and f"site.js?v={v}" in html
    assert re.fullmatch(r"[0-9a-f]{10}", v)


def test_vendored_katex_lands_where_site_pages_load_it(tmp_path, monkeypatch):
    """Published deck pages load static/katex/<file>; the downloader must write exactly there."""
    import io
    from functools import lru_cache
    from pathlib import Path as P
    from podcast_flashcards import render

    calls = []

    def urlopen(req, timeout=0):
        calls.append(req.full_url)
        return io.BytesIO(b"x" * 200)

    monkeypatch.setattr(render, "STATIC", tmp_path / "no-bundle")
    monkeypatch.setattr(render.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(render, "_katex_file", lru_cache(render._katex_file.__wrapped__))  # keep the fake files out of other tests
    static = tmp_path / "static"
    render._ensure_katex_in_static(static)
    render._ensure_katex_in_static(tmp_path / "second-site")
    assert len(calls) == len(render._KATEX_FILES)  # a second site reuses the first download
    opts = render.RenderOptions(site=True, static_prefix=str(static))
    for url in render._katex_urls(opts):
        assert P(url).is_file(), url


def test_edited_stylesheet_gets_a_new_asset_version_without_a_restart(monkeypatch):
    """Templates are cached per asset version, so a CSS edit must not keep serving the old ?v=."""
    from podcast_flashcards import render

    before = render._env()
    assert render._env() is before
    monkeypatch.setattr(render, "asset_version", lambda: "0123456789")
    after = render._env()
    assert after.globals["asset_v"] == "0123456789"
    assert before.globals["asset_v"] != "0123456789"
