import json

import pytest

from podcast_flashcards import guidelines as G
from podcast_flashcards import profile as P


def test_defaults_when_no_file(tmp_path):
    assert P.load_profile(tmp_path) == P.DEFAULT_PROFILE
    assert P.validate_profile(P.DEFAULT_PROFILE) == []


def test_deep_merge():
    base = {"a": 1, "style": {"x": True, "y": 2}, "list": [1, 2]}
    out = P.deep_merge(base, {"style": {"y": 3}, "list": [9], "a": None, "new": "n"})
    assert out == {"style": {"x": True, "y": 3}, "list": [9], "new": "n"}
    assert base["style"]["y"] == 2  # not mutated


def test_update_profile_merges_saves_and_reloads(tmp_path):
    out = P.update_profile({"level": "advanced", "style": {"math": "full"},
                            "interests": ["economics"]}, home=tmp_path)
    assert out["level"] == "advanced"
    assert out["style"] == {"analogies": True, "include_numbers": True, "math": "full"}
    assert out["interests"] == ["economics"]
    assert P.load_profile(tmp_path) == out
    stored = json.loads((tmp_path / "profile.json").read_text(encoding="utf-8"))
    assert stored["level"] == "advanced"
    # None resets a key to its default
    assert P.update_profile({"level": None}, home=tmp_path)["level"] == "general"


@pytest.mark.parametrize("patch, expect", [
    ({"cards_per_section": [6, 3]}, "cards_per_section"),
    ({"cards_per_section": 5}, "cards_per_section"),
    ({"cards_per_section": [0, 3]}, "cards_per_section"),
    ({"interests": "AI"}, "interests"),
    ({"style": {"analogies": "yes"}}, "style.analogies"),
    ({"style": {"math": "lots"}}, "style.math"),
    ({"level": 3}, "level"),
])
def test_update_profile_rejects_invalid(tmp_path, patch, expect):
    with pytest.raises(ValueError, match=expect):
        P.update_profile(patch, home=tmp_path)
    assert not (tmp_path / "profile.json").exists()


def test_corrupt_profile_falls_back_to_defaults(tmp_path):
    (tmp_path / "profile.json").write_text("{not json", encoding="utf-8")
    assert P.load_profile(tmp_path) == P.DEFAULT_PROFILE


def test_home_env(tmp_path, monkeypatch):
    monkeypatch.setenv(P.ENV_HOME, str(tmp_path))
    assert P.home_dir() == tmp_path
    monkeypatch.delenv(P.ENV_HOME)
    assert P.home_dir().name == ".podcast-flashcards"


def test_guidelines_cover_the_rules_and_profile():
    prof = P.deep_merge(P.DEFAULT_PROFILE, {
        "name": "ml-engineer", "level": "expert", "background": "ships ML systems",
        "interests": ["scaling", "RL"], "cards_per_section": [4, 8], "language": "de",
        "style": {"analogies": False, "math": "full"}, "avoid": ["sponsor reads"]})
    text = G.render_guidelines(prof)
    for word in ("Focused", "Precise", "Consistent", "Tractable", "Effortful", "why", "how"):
        assert word in text
    assert "8–12 cards per 30 minutes" in text
    assert "**expert**" in text and "ships ML systems" in text and "scaling, RL" in text
    assert "**de**" in text and "don't use analogies" in text and "use LaTeX freely" in text
    assert '"profile_used": "ml-engineer"' in text
    for kind in ("surprise", "aha", "unique", "model", "debate", "number", "term"):
        assert f"`{kind}`" in text
    assert "hook" in text and "personal history" in text
    assert "failure stories" in text and "no mechanism/cause/trade-off" in text
    # the rules must not contradict themselves (older versions asked for these)
    for old in ("Cover the **whole** video", "name them in the hook", "Follow the video's sections", '"who":'):
        assert old not in text


def test_guidelines_default_profile_from_home(tmp_path, monkeypatch):
    monkeypatch.setenv(P.ENV_HOME, str(tmp_path))
    P.update_profile({"cards_per_section": [2, 3]})
    assert "hard cap 40" in G.render_guidelines()


def test_quality_warnings_flag_form_but_not_good_cards():
    from podcast_flashcards.deck import quality_warnings
    def deck(*cards):
        return {"video": {"channel": "Jane Host"}, "summary": {"overview": "A talk."}, "sections": [{"title": "t", "cards": list(cards)}]}
    good = {"id": "ok", "q": "Why does netting cut settlement?", "a": "Only the net amount moves."}
    assert quality_warnings(deck(good)) == []
    bad = quality_warnings(deck(
        good, {"id": "stmt", "q": "UPI is fast.", "a": "Yes."},
        {"id": "life", "q": "How did the startup begin?", "a": "She grew up in Pune."},
        {"id": "host", "q": "Why is it free?", "a": "Jane Host says so."},
        {"id": "long", "q": "Why " + "x" * 170 + "?", "a": "y"}))
    joined = " | ".join(bad)
    for cid in ("stmt", "life", "host", "long"):
        assert cid in joined
    assert not any("ok" in w.split(": ")[-1].split(", ") for w in bad)


def test_quality_warnings_two_questions_on_front():
    from podcast_flashcards.deck import quality_warnings

    def deck(*cards):
        return {"video": {"channel": ""}, "summary": {"overview": "A talk."}, "sections": [{"title": "t", "cards": list(cards)}]}

    single = {"id": "one", "q": "Why does netting cut settlement?", "a": "Only the net amount moves."}
    double_mark = {"id": "two-q", "q": "What is NPCI? And who runs it?", "a": "A switchboard for banks."}
    compound = {"id": "compound", "q": "What is UPI, and why is it free?", "a": "A layer on NPCI rails."}
    assert quality_warnings(deck(single)) == []
    multi = [w for w in quality_warnings(deck(single, double_mark, compound)) if "one question" in w]
    assert len(multi) == 1 and "two-q" in multi[0] and "compound" in multi[0]
    ids = {x.strip() for x in multi[0].split(": ", 1)[-1].split(", ")}
    assert ids == {"two-q", "compound"}


def test_skipped_entry_with_lesson_signals_warns():
    from podcast_flashcards.deck import quality_warnings

    deck = {
        "video": {"channel": ""},
        "sections": [{"title": "t", "start_s": 0, "cards": [
            {"id": "a", "q": "Why?", "a": "Because.", "kind": "aha"},
        ]}],
        "skipped": [{"title": "10 nm cobalt pivot", "start_s": 1, "reason": "cobalt yield trade-off story"}],
    }
    assert any("skipped entry" in w for w in quality_warnings(deck))
    deck["skipped"][0]["reason"] = "no mechanism/cause/trade-off"
    assert not any("skipped entry" in w for w in quality_warnings(deck))


def test_quality_warnings_long_answer():
    from podcast_flashcards.deck import quality_warnings

    long_a = " ".join(["word"] * 75)
    deck = {"video": {"channel": ""}, "sections": [{"title": "t", "cards": [
        {"id": "long", "q": "Why?", "a": long_a, "kind": "aha"},
        {"id": "ok", "q": "Why?", "a": "Two short sentences here.", "kind": "aha"},
    ]}]}
    hits = [w for w in quality_warnings(deck) if "70 words" in w]
    assert len(hits) == 1 and "long" in hits[0] and "ok" not in hits[0]


def test_quality_warnings_quote_overlap_with_answer():
    from podcast_flashcards.deck import quality_warnings

    def deck(*cards):
        return {"video": {"channel": ""}, "summary": {"overview": "A talk."}, "sections": [{"title": "t", "cards": list(cards)}]}

    good = {
        "id": "aligned",
        "q": "Why use netting?",
        "a": "Netting reduces gross settlement volume between banks.",
        "quote": "Netting reduces gross settlement volume between participating banks.",
    }
    bad = {
        "id": "tangential",
        "q": "Why use netting?",
        "a": "Netting reduces gross settlement volume between banks.",
        "quote": "The weather in Mumbai was unusually humid that week.",
    }
    assert not any("aligned" in w for w in quality_warnings(deck(good)))
    assert any("tangential" in w for w in quality_warnings(deck(bad)))
