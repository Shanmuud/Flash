"""HackerTube user-test fixes (deck budget, topics, fetch fallbacks)."""

import json
from pathlib import Path

import pytest

from podcast_flashcards import transcript as T
from podcast_flashcards.deck import (
    DECK_CARD_CAP,
    deck_card_budget,
    quality_warnings,
    section_title_looks_like_raw_chapter,
)


def _deck(cards: int, duration_s: int = 2760, sections=None):
    sections = sections or [{"title": "Trust in teams", "cards": [{"id": f"c{i}", "q": "Why?", "a": "Because.", "kind": "aha"} for i in range(cards)]}]
    return {
        "video": {"url": "https://youtu.be/x", "id": "x", "duration_s": duration_s},
        "sections": sections,
    }


def test_deck_card_budget_scales_with_duration():
    assert deck_card_budget(0) == DECK_CARD_CAP
    # 46 min (Sinek-class): ~18 cards budget at 12/30min
    assert deck_card_budget(2760) == 18
    assert deck_card_budget(5700) == 38  # 95 min
    assert deck_card_budget(7200) == DECK_CARD_CAP


def test_quality_warns_on_sinek_sized_deck():
    warns = quality_warnings(_deck(66, duration_s=2760))
    assert any("66 cards" in w and "hard cap is 40" in w for w in warns)


def test_quality_warns_over_budget_under_cap():
    warns = quality_warnings(_deck(35, duration_s=2760))
    assert any("35 cards" in w and "budget" in w for w in warns)


def test_quality_hard_cap_40():
    warns = quality_warnings(_deck(45, duration_s=7200))
    assert any("hard cap is 40" in w for w in warns)


def test_section_title_bad_chapter_names():
    assert section_title_looks_like_raw_chapter("Part 1 (0:00-10:00)")
    assert section_title_looks_like_raw_chapter("<Untitled Chapter 1>")
    assert section_title_looks_like_raw_chapter("Sponsor break")
    assert not section_title_looks_like_raw_chapter("Why infinite games need trust")


def test_quality_warns_raw_section_titles():
    deck = _deck(3, duration_s=3600, sections=[{"title": "Part 2 (0:10-0:20)", "cards": [{"id": "a", "q": "Why?", "a": "X", "kind": "aha"}]}])
    assert any("raw chapter" in w for w in quality_warnings(deck))


def test_fetch_from_transcript_text(tmp_path, monkeypatch):
    monkeypatch.setattr(T, "metadata_only", lambda url: {"title": "Talk", "id": "abc", "duration": 120, "chapters": None})
    text = "[0:05] [Host] Hello world\n[1:00] A second idea here."
    result = T.fetch_from_transcript_text("https://www.youtube.com/watch?v=abc", text, max_chars=5000)
    assert result["slug"]
    assert len(result["sections"]) >= 1
    assert "Hello world" in result["sections"][0]["transcript"]


def test_fetch_from_subtitle_vtt(tmp_path, monkeypatch):
    monkeypatch.setattr(T, "metadata_only", lambda url: {"title": "Talk", "id": "abc", "duration": 120})
    vtt = Path(tmp_path / "cap.vtt")
    vtt.write_text(
        "WEBVTT\n\n00:00:01.000 --> 00:00:03.000\nHello\n\n00:00:03.000 --> 00:00:05.000\nWorld\n",
        encoding="utf-8",
    )
    result = T.fetch_from_subtitle("https://www.youtube.com/watch?v=abc", vtt)
    assert "Hello" in result["sections"][0]["transcript"]


def test_extract_info_retries_on_429(monkeypatch):
    calls = {"n": 0}

    class YDL:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def extract_info(self, url, download=False):
            calls["n"] += 1
            if calls["n"] < 3:
                raise RuntimeError("HTTP Error 429: Too Many Requests")
            return {
                "id": "x",
                "title": "T",
                "duration": 60,
                "subtitles": {"en": [{"ext": "vtt", "url": "http://example/cap.vtt"}]},
                "automatic_captions": {},
            }

        def urlopen(self, url):
            class R:
                def read(self):
                    return b"WEBVTT\n\n00:00:00.000 --> 00:00:02.000\nHi\n"

            return R()

    monkeypatch.setattr(T.time, "sleep", lambda _s: None)
    import yt_dlp

    monkeypatch.setattr(yt_dlp, "YoutubeDL", lambda opts: YDL())
    info, track, vtt = T.extract_info("https://www.youtube.com/watch?v=x")
    assert calls["n"] == 3
    assert info["id"] == "x"
    assert "Hi" in vtt

def test_budget_floor_for_short_dense_videos():
    assert deck_card_budget(612) == 8  # 10-minute explainer keeps a real deck
    assert deck_card_budget(376) == 5  # 6-minute clip stays small
