"""QA backend fixes: fetch file errors, deck backup, refresh."""

import json
from pathlib import Path

import pytest

from podcast_flashcards import deck as D
from podcast_flashcards import server as S
from podcast_flashcards.cli import main as cli_main
from podcast_flashcards.refresh import refresh_decks

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "fixtures" / "sample_deck.json"


@pytest.fixture
def sample():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PODCAST_FLASHCARDS_HOME", str(tmp_path))
    return tmp_path


def test_fetch_missing_transcript_file_json(capsys):
    code = cli_main(["fetch", "https://youtu.be/x", "--transcript-file", "/no/such/file.txt"])
    out = json.loads(capsys.readouterr().out)
    assert code == 1
    assert out["ok"] is False
    assert "not found" in out["error"]


def test_fetch_missing_subtitle_file_json(capsys):
    code = cli_main(["fetch", "https://youtu.be/x", "--subtitle", "missing.vtt"])
    out = json.loads(capsys.readouterr().out)
    assert code == 1 and out["ok"] is False
    assert "subtitle" in out["error"].lower()


def test_save_creates_backup_and_replaced(home, sample):
    r1 = S.save_deck_impl(sample)
    assert r1["ok"] and not r1.get("replaced")
    other = json.loads(json.dumps(sample))
    other["title"] = "Renamed deck"
    other["sections"][0]["cards"][0]["a"] = "Different back."
    r2 = S.save_deck_impl(other)
    assert r2.get("replaced") is True
    assert r2.get("previous_title") == sample["title"]
    backup = home / "decks" / sample["slug"] / "deck.backup.json"
    assert backup.is_file()
    old = json.loads(backup.read_text(encoding="utf-8"))
    assert old["title"] == sample["title"]


def test_refresh_renders_library(home, sample):
    S.save_deck_impl(sample, open_browser=False)
    deck_dir = home / "decks" / sample["slug"]
    html = deck_dir / "index.html"
    assert html.is_file()
    mtime = html.stat().st_mtime
    # Touch invalid then valid — refresh should rebuild
    res = refresh_decks()
    assert res["ok"] is True
    assert sample["slug"] in res["refreshed"]
    assert html.stat().st_mtime >= mtime
    assert (home / "index.html").is_file()


def test_refresh_skips_broken(home, sample):
    S.save_deck_impl(sample, open_browser=False)
    bad = home / "decks" / "broken"
    bad.mkdir(parents=True)
    (bad / "deck.json").write_text("{not json", encoding="utf-8")
    res = refresh_decks()
    assert res["ok"] is True
    assert "broken" in {x["slug"] for x in res["skipped"]}
    assert sample["slug"] in res["refreshed"]


def test_refresh_one_slug(home, sample):
    S.save_deck_impl(sample, open_browser=False)
    res = refresh_decks(sample["slug"])
    assert res == {"ok": True, "refreshed": [sample["slug"]], "skipped": []}