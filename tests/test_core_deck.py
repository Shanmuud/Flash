import copy
import json
from pathlib import Path

import pytest

from podcast_flashcards import deck as D

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "sample_deck.json"


@pytest.fixture
def sample():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_fixture_is_valid(sample):
    assert D.validate(sample) == []
    assert D.count_cards(sample) == 5


def test_not_an_object():
    assert D.validate([]) == ["deck: must be a JSON object"]


@pytest.mark.parametrize("mutate, expect", [
    (lambda d: d.update(schema=2), "schema: must be 1"),
    (lambda d: d.update(slug="Bad Slug"), "slug:"),
    (lambda d: d.update(slug="trailing-"), "slug:"),
    (lambda d: d.update(title=""), "title:"),
    (lambda d: d.update(created="04/11/2026"), "created:"),
    (lambda d: d.update(created="2026-13-01"), "created:"),
    (lambda d: d.pop("video"), "video:"),
    (lambda d: d["video"].pop("url"), "video.url:"),
    (lambda d: d["video"].update(duration_s=-1), "video.duration_s:"),
    (lambda d: d.update(sections=[]), "sections:"),
    (lambda d: d["sections"][0].pop("start_s"), "sections[0] ('Monte Carlo Tree Search').start_s:"),
    (lambda d: d["sections"][0]["cards"].clear(), ".cards: required, a non-empty list"),
    (lambda d: d["sections"][0]["cards"][1].update(kind="trivia"), "sections[0].cards[1].kind: must be one of"),
    (lambda d: d["sections"][0]["cards"][0].update(q="  "), "sections[0].cards[0].q:"),
    (lambda d: d["sections"][0]["cards"][0].pop("a"), "sections[0].cards[0].a:"),
    (lambda d: d["sections"][1]["cards"][0].update(t_s="1:00"), "sections[1].cards[0].t_s:"),
    (lambda d: d["sections"][0]["cards"][0].update(tags="mcts"), "sections[0].cards[0].tags:"),
    (lambda d: d["sections"][0]["cards"][0].update(id="has space"), "sections[0].cards[0].id:"),
    (lambda d: d["sections"][1]["cards"][0].update(id="mcts-1"),
     "sections[1].cards[0].id: duplicate id 'mcts-1' (also used at sections[0].cards[0])"),
])
def test_validation_errors(sample, mutate, expect):
    mutate(sample)
    errors = D.validate(sample)
    assert any(expect in e for e in errors), errors


def test_bool_is_not_a_number(sample):
    sample["sections"][0]["start_s"] = True
    assert any("start_s" in e for e in D.validate(sample))


def test_collects_all_errors(sample):
    sample["schema"] = 0
    sample["sections"][0]["cards"][0]["kind"] = "x"
    sample["sections"][1]["cards"][1]["q"] = ""
    assert len(D.validate(sample)) == 3


def test_optional_fields_may_be_absent(sample):
    for key in ("created", "profile_used"):
        sample.pop(key)
    for key in ("channel", "duration_s", "thumbnail"):
        sample["video"].pop(key)
    assert D.validate(sample) == []


def test_slugify():
    assert D.slugify("Eric Jang: Building AlphaGo from scratch!") == "eric-jang-building-alphago-from-scratch"
    assert D.slugify("  Café — naïve résumé ") == "cafe-naive-resume"
    assert D.slugify("???") == "deck"
    long = D.slugify("word " * 40, max_len=20)
    assert len(long) <= 20 and not long.endswith("-") and D.SLUG_RE.match(long)


@pytest.mark.parametrize("url, vid", [
    ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "dQw4w9WgXcQ"),
    ("https://www.youtube.com/watch?list=x&v=dQw4w9WgXcQ&t=30s", "dQw4w9WgXcQ"),
    ("https://youtu.be/dQw4w9WgXcQ?t=10", "dQw4w9WgXcQ"),
    ("youtube.com/shorts/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
    ("https://www.youtube.com/live/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
    ("dQw4w9WgXcQ", "dQw4w9WgXcQ"),
    ("https://example.com/watch?v=nope", None),
    ("", None),
])
def test_youtube_id(url, vid):
    assert D.youtube_id(url) == vid


def test_timestamps():
    assert D.fmt_ts(0) == "0:00"
    assert D.fmt_ts(497) == "8:17"
    assert D.fmt_ts(3725) == "1:02:05"
    assert D.timestamp_url("https://youtu.be/dQw4w9WgXcQ", 497.9) == \
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=497s"


def test_normalize_fills_defaults_without_overriding(sample):
    minimal = {"title": "My Talk!", "video": {"url": "https://youtu.be/dQw4w9WgXcQ"},
               "sections": [{"title": "Intro", "cards": [
                   {"q": "Q?", "a": "A.", "kind": "concept"},
                   {"id": "custom", "q": "Q2?", "a": "A2.", "kind": "why"}]}]}
    d = D.normalize(minimal, profile_name="ml-engineer", today="2026-11-04")
    assert D.validate(d) == []
    assert d["slug"] == "my-talk" and d["schema"] == 1 and d["created"] == "2026-11-04"
    assert d["profile_used"] == "ml-engineer"
    assert d["video"]["id"] == "dQw4w9WgXcQ"
    assert d["video"]["thumbnail"].endswith("/dQw4w9WgXcQ/hqdefault.jpg")
    assert d["sections"][0]["start_s"] == 0
    assert [c["id"] for c in d["sections"][0]["cards"]] == ["intro-1", "custom"]
    assert "slug" not in minimal  # input untouched
    norm = D.normalize(sample)
    for sec in norm["sections"]:
        for card in sec["cards"]:
            assert card.get("format") == "question"
    assert {k: v for k, v in norm.items() if k != "sections"} == {k: v for k, v in sample.items() if k != "sections"}


def test_normalize_repairs_an_invalid_slug(sample):
    sample["slug"] = "If-UPI-Is-Free, Who Pays"
    d = D.normalize(sample)
    assert d["slug"] == "if-upi-is-free-who-pays" and D.validate(d) == []


def test_save_load_list_roundtrip(sample, tmp_path):
    path = D.save_deck(sample, home=tmp_path)
    assert path == tmp_path / "decks" / "sample-alphago" / "deck.json"
    assert D.load_deck("sample-alphago", home=tmp_path) == sample
    assert D.load_deck(path) == sample
    assert D.load_deck(path.parent) == sample

    other = copy.deepcopy(sample)
    other.update(slug="older", title="Older deck", created="2025-01-01")
    D.save_deck(other, home=tmp_path)
    (tmp_path / "decks" / "broken").mkdir()
    (tmp_path / "decks" / "broken" / "deck.json").write_text("{nope", encoding="utf-8")

    listed = D.list_decks(home=tmp_path)
    assert [r["slug"] for r in listed] == ["sample-alphago", "older"]
    assert listed[0] == {"slug": "sample-alphago", "title": sample["title"], "cards": 5,
                         "created": "2026-11-04", "path": str(path.parent)}


def test_save_rejects_invalid(sample, tmp_path):
    sample["slug"] = "../escape"
    with pytest.raises(ValueError, match="slug"):
        D.save_deck(sample, home=tmp_path)
    assert not (tmp_path / "decks").exists()


def test_list_decks_empty(tmp_path):
    assert D.list_decks(home=tmp_path) == []


def test_home_env(sample, tmp_path, monkeypatch):
    monkeypatch.setenv("PODCAST_FLASHCARDS_HOME", str(tmp_path / "lib"))
    D.save_deck(sample)
    assert (tmp_path / "lib" / "decks" / "sample-alphago" / "deck.json").exists()
