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
        if href.startswith(("http", "cursor:")):
            continue
        assert (out / href).is_file(), href


def test_install_page_snippets(mini_library, tmp_path):
    out = build_site(tmp_path / "dist", mini_library)
    html = (out / "install" / "index.html").read_text(encoding="utf-8")
    assert "Before you start" in html and "docs.astral.sh/uv/" in html
    assert "macOS" in html and "Approve" in html
    assert "Not published yet" in html
    assert "git+https://github.com/OWNER/podcast-flashcards.git" not in html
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
