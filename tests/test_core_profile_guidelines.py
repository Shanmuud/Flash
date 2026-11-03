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
    assert P.update_profile({"level": None}, home=tmp_path)["level"] == "beginner-intermediate"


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
    assert "4-8 cards per section" in text
    assert "**expert**" in text and "ships ML systems" in text and "scaling, RL" in text
    assert "**de**" in text and "don't use analogies" in text and "use LaTeX freely" in text
    assert '"profile_used": "ml-engineer"' in text
    for kind in ("concept", "why", "how", "number", "formula", "compare", "example"):
        assert f"`{kind}`" in text


def test_guidelines_default_profile_from_home(tmp_path, monkeypatch):
    monkeypatch.setenv(P.ENV_HOME, str(tmp_path))
    P.update_profile({"cards_per_section": [2, 3]})
    assert "2-3 cards per section" in G.render_guidelines()
