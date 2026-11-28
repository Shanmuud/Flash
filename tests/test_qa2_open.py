"""QA2: open builds library index; hand-copied decks appear after open."""

import json
from pathlib import Path

import pytest

from podcast_flashcards import server as S
from podcast_flashcards.cli import main as cli_main

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "fixtures" / "sample_deck.json"


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PODCAST_FLASHCARDS_HOME", str(tmp_path))
    return tmp_path


def test_open_creates_index_on_empty_home(home, monkeypatch):
    monkeypatch.setenv("PODCAST_FLASHCARDS_NO_OPEN", "1")
    assert not (home / "index.html").is_file()
    out = S.open_deck()
    assert out["ok"] is True
    assert out["path"].endswith("index.html")
    assert (home / "index.html").is_file()


def test_open_refreshes_stale_library_index(home, monkeypatch):
    monkeypatch.setenv("PODCAST_FLASHCARDS_NO_OPEN", "1")
    deck = json.loads(FIXTURE.read_text(encoding="utf-8"))
    ddir = home / "decks" / deck["slug"]
    ddir.mkdir(parents=True)
    (ddir / "deck.json").write_text(json.dumps(deck), encoding="utf-8")
    # Stale index that lists nothing
    (home / "index.html").write_text("<html>0 decks</html>", encoding="utf-8")

    out = S.open_deck()
    assert out["ok"] is True
    html = (home / "index.html").read_text(encoding="utf-8")
    assert f'decks/{deck["slug"]}/index.html' in html


def test_cli_open_returns_index_path(home, monkeypatch, capsys):
    monkeypatch.setenv("PODCAST_FLASHCARDS_NO_OPEN", "1")
    code = cli_main(["open"])
    payload = json.loads(capsys.readouterr().out)
    assert code == 0 and payload["ok"] is True
    assert payload["path"].endswith("index.html")