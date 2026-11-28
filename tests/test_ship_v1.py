"""Ship v1 UX fixes: library due bar, empty state, review closure, how nav."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from podcast_flashcards.cli import main as cli_main  # noqa: E402
from podcast_flashcards.render import render_deck, render_index  # noqa: E402

FIXTURE = ROOT / "fixtures" / "sample_deck.json"


@pytest.fixture
def sample():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_library_empty_state_sample_prompt(tmp_path):
    html = render_index(tmp_path).read_text(encoding="utf-8")
    assert "make flashcards from https://www.youtube.com/watch?v=VIDEO_ID" in html
    assert "No decks yet" in html
    assert "what's due today" not in html


def test_library_due_bar_and_review_all_due(sample, tmp_path):
    slug_dir = tmp_path / "decks" / sample["slug"]
    slug_dir.mkdir(parents=True)
    (slug_dir / "deck.json").write_text(json.dumps(sample), encoding="utf-8")
    render_deck(sample, slug_dir)
    html = render_index(tmp_path).read_text(encoding="utf-8")
    assert 'id="due-bar"' in html
    assert "Review all due" in html
    assert "library.js" in html


def test_how_page_links_library_and_deck(sample, tmp_path):
    out = tmp_path / "decks" / sample["slug"]
    render_deck(sample, out)
    how = (out / "how.html").read_text(encoding="utf-8")
    assert 'href="../../index.html"' in how and "Library" in how
    assert 'href="index.html"' in how and "Back to the cards" in how


def test_review_closure_markup(sample, tmp_path):
    html = render_deck(sample, tmp_path).read_text(encoding="utf-8")
    assert 'id="review-finished"' in html
    assert 'id="review-done-notes"' in html
    assert "Done for today" not in html or 'id="review-section"' in html


def test_save_missing_deck_preserves_path_in_error(capsys):
    code = cli_main(["save", "/nonexistent/deck.json"])
    out = json.loads(capsys.readouterr().out)
    assert code == 1 and out["ok"] is False
    assert "/nonexistent/deck.json" in out["errors"][0]
    assert "Program Files\\Git" not in out["errors"][0]