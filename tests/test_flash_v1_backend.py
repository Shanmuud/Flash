"""flash v1 backend: fit gate, card formats, open, edge cases."""

import json
from pathlib import Path

import pytest

from podcast_flashcards import deck as D
from podcast_flashcards import fit as F
from podcast_flashcards import server as S
from podcast_flashcards import transcript as T
from podcast_flashcards.browser_open import ENV_NO_OPEN, may_open_browser
from podcast_flashcards.export_anki import build_package
from podcast_flashcards.export_md import deck_to_markdown

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "fixtures" / "sample_deck.json"


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PODCAST_FLASHCARDS_HOME", str(tmp_path))
    return tmp_path


@pytest.fixture
def sample():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_fit_gaming_skip():
    info = {"title": "Let's Play Minecraft", "categories": ["Gaming"], "tags": []}
    out = F.assess_fit(info, wpm=120)
    assert out["verdict"] == "skip"


def test_fit_education_good():
    info = {"title": "How neural nets learn", "categories": ["Education"], "tags": []}
    out = F.assess_fit(info, wpm=100)
    assert out["verdict"] == "good"


def test_fit_low_wpm_doubtful():
    info = {"title": "A quiet afternoon", "categories": ["People & Blogs"], "tags": []}
    out = F.assess_fit(info, wpm=40)
    assert out["verdict"] == "doubtful"


def test_validate_card_format_unknown():
    deck = {"schema": 1, "slug": "x", "title": "T", "video": {"url": "https://youtu.be/x", "id": "x"},
            "sections": [{"title": "A", "start_s": 0,
                          "cards": [{"id": "a", "q": "Why?", "a": "Z", "kind": "aha", "format": "quiz"}]}]}
    assert any("format" in e for e in D.validate(deck))


def test_quality_format_question_mark(sample):
    deck = D.normalize(sample)
    deck["sections"][0]["cards"][0]["format"] = "fact"
    deck["sections"][0]["cards"][0]["q"] = "Why no question mark?"
    warns = D.quality_warnings(deck)
    assert any("fact/lesson" in w for w in warns)


def test_quality_fit_skip_with_cards(sample):
    deck = D.normalize(sample)
    deck["fit"] = {"verdict": "skip", "reasons": ["gaming"], "category": "Gaming"}
    warns = D.quality_warnings(deck)
    assert any("fit.verdict is skip" in w for w in warns)


def test_save_empty_deck_rejected(home, sample):
    deck = D.normalize(sample)
    deck["sections"] = [{"title": "Empty", "start_s": 0, "cards": []}]
    # drop all cards by replacing with one empty section still has 0 cards if no cards key
    deck["sections"] = []
    res = S.save_deck_impl({"schema": 1, "slug": "empty", "title": "T",
                            "video": {"url": "https://youtu.be/x", "id": "x"},
                            "sections": [{"title": "A", "start_s": 0, "cards": []}]})
    assert res["ok"] is False
    assert "nothing worth keeping" in res["errors"][0]


def test_save_opened_false_in_tests(home, sample, monkeypatch):
    monkeypatch.setenv(ENV_NO_OPEN, "1")
    assert may_open_browser() is False
    res = S.save_deck_impl(sample)
    assert res["ok"] is True
    assert res.get("opened") is False


def test_slug_collision_suffix(home, sample):
    first = D.normalize(sample)
    S.save_deck_impl(first)
    other = D.normalize(dict(sample, video=dict(sample["video"], id="otherid1111")))
    other["slug"] = first["slug"]
    resolved = D.normalize(other)
    assert resolved["slug"] != first["slug"] or resolved["slug"].endswith("-2")


def test_open_unknown_slug(home):
    out = S.open_deck("no-such-deck")
    assert out["ok"] is False
    assert "slugs" in out


def test_fetch_attaches_fit(home, monkeypatch):
    vtt = "WEBVTT\n\n00:00:01.000 --> 00:00:03.000\nHello world.\n"
    info = {"id": "abcdefghijk", "title": "Science lecture", "categories": ["Education"],
            "duration": 120, "subtitles": {"en": [{"ext": "vtt", "url": "x"}]}, "chapters": None}

    monkeypatch.setattr(
        T,
        "fetch",
        lambda url, max_chars=12000, langs=("en",): T.build_result(
            info, vtt, url, max_chars, {"lang": "en", "auto": False, "url": "x"}
        ),
    )
    res = S.fetch_video("https://www.youtube.com/watch?v=abcdefghijk")
    assert res["fit"]["verdict"] in ("good", "doubtful", "skip")
    assert res["fit"]["reasons"]


def test_no_captions_message(home, monkeypatch):
    def boom(url, max_chars=12000, langs=("en",)):
        raise T.TranscriptError("no en captions (manual or automatic) for this video")

    monkeypatch.setattr(T, "fetch", boom)
    with pytest.raises(T.TranscriptError, match="no en captions"):
        S.fetch_video("https://youtu.be/x")


def test_live_stream_error(monkeypatch):
    class YDL:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def extract_info(self, url, download=False):
            return {"id": "x", "live_status": "is_live", "_type": "video"}

    import yt_dlp

    monkeypatch.setattr(yt_dlp, "YoutubeDL", lambda opts: YDL())
    with pytest.raises(T.TranscriptError, match="live stream"):
        T.extract_info("https://www.youtube.com/watch?v=x")


def test_playlist_rejected(monkeypatch):
    class YDL:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def extract_info(self, url, download=False):
            return {"_type": "playlist"}

    import yt_dlp

    monkeypatch.setattr(yt_dlp, "YoutubeDL", lambda opts: YDL())
    with pytest.raises(T.TranscriptError, match="playlist"):
        T.extract_info("https://www.youtube.com/playlist?list=abc")


def test_youtube_id_urls():
    assert D.youtube_id("https://youtu.be/abcdEFGhij0") == "abcdEFGhij0"
    assert D.youtube_id("https://www.youtube.com/shorts/abcdEFGhij0") == "abcdEFGhij0"
    assert D.youtube_id("https://m.youtube.com/watch?v=abcdEFGhij0&t=90") == "abcdEFGhij0"


def test_export_labels_and_notes(sample):
    deck = D.normalize(sample)
    c = deck["sections"][0]["cards"][0]
    c["format"] = "fact"
    c["q"] = "Surprising statement here."
    deck["sections"][0]["notes"] = ["Topic framing note."]
    md = deck_to_markdown(deck)
    assert "Did you know?" in md
    assert "### Notes" in md
    pkg = build_package(deck)
    assert pkg.decks


def test_duplicate_card_id_error(sample):
    deck = D.normalize(sample)
    deck["sections"][0]["cards"].append(dict(deck["sections"][0]["cards"][0]))
    errs = D.validate(deck)
    assert any("duplicate id" in e for e in errs)


def test_section_notes_too_many(sample):
    deck = D.normalize(sample)
    deck["sections"][0]["notes"] = ["a", "b", "c", "d", "e"]
    errs = D.validate(deck)
    assert any("notes" in e for e in errs)


def test_unicode_title_slug():
    title = "Ñoño: café & timezones — 日本語"
    slug = D.slugify(title)
    assert slug and D.SLUG_RE.match(slug)


def test_cli_open_json(home, capsys):
    from podcast_flashcards.cli import main as cli_main

    assert cli_main(["open"]) in (0, 1)
    out = json.loads(capsys.readouterr().out)
    assert "ok" in out

def test_fact_and_lesson_fronts_are_not_flagged_as_statements():
    """Regression: the old 'statement front' check made agents drop every fact/lesson card."""
    from podcast_flashcards import deck as dk

    d = {"schema": 1, "slug": "x", "title": "X", "video": {"url": "https://youtu.be/dQw4w9WgXcQ", "id": "dQw4w9WgXcQ", "duration_s": 1800},
         "sections": [{"title": "Idea", "cards": [
             {"id": "f1", "format": "fact", "q": "An EUV machine fires 50,000 tin droplets a second.", "a": "Each droplet is hit twice by a laser to make 13.5 nm light.", "kind": "number"},
             {"id": "l1", "format": "lesson", "q": "Shrinking stopped being enough, so transistors went 3D.", "a": "Flat transistors leaked when shrunk; wrapping the gate around the channel fixed it.", "kind": "aha"},
             {"id": "q1", "format": "question", "q": "The gate wraps the channel.", "a": "Because it leaks less.", "kind": "aha"},
         ]}]}
    stmt = [w for w in dk.quality_warnings(d) if w.startswith("front is a statement")]
    assert stmt and "q1" in stmt[0] and "f1" not in stmt[0] and "l1" not in stmt[0]
