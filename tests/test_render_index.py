import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from podcast_flashcards.render import render_deck, render_index  # noqa: E402

FIXTURE = ROOT / "fixtures" / "sample_deck.json"


def test_render_index_lists_library_decks(tmp_path):
    deck = json.loads(FIXTURE.read_text(encoding="utf-8"))
    slug_dir = tmp_path / "decks" / deck["slug"]
    slug_dir.mkdir(parents=True)
    (slug_dir / "deck.json").write_text(json.dumps(deck), encoding="utf-8")
    render_deck(deck, slug_dir)

    other = dict(deck)
    other["slug"] = "other-talk"
    other["title"] = "Other Talk"
    other_dir = tmp_path / "decks" / "other-talk"
    other_dir.mkdir()
    (other_dir / "deck.json").write_text(json.dumps(other), encoding="utf-8")

    dest = render_index(tmp_path)
    assert dest == tmp_path / "index.html"
    html = dest.read_text(encoding="utf-8")
    assert "2 decks" in html
    assert "Sample: Building AlphaGo from scratch" in html
    assert "Other Talk" in html
    assert f'decks/{deck["slug"]}/index.html' in html
    assert "decks/other-talk/index.html" in html
    assert (tmp_path / "static" / "app.js").is_file()
    assert 'href="static/landing.css?v=' in html
    assert "fonts.googleapis" not in html  # works offline, no third-party requests


def test_render_index_empty_library(tmp_path):
    html = render_index(tmp_path).read_text(encoding="utf-8")
    assert "No decks yet" in html
    assert "0 decks" in html
    assert "what's due today" not in html


def test_library_offers_continue_reading(tmp_path):
    html = render_index(tmp_path).read_text(encoding="utf-8")
    assert 'id="continue"' in html and "Continue reading" in html
    lib = (tmp_path / "static" / "library.js").read_text(encoding="utf-8")
    assert 'get("pf:last")' in lib and "#card-" in lib
