import copy

import pytest

from podcast_flashcards.figures import figure_html, validate_figure

GOOD = [
    {"type": "flow", "caption": "c", "steps": ["a", "b"]},
    {"type": "sequence", "caption": "c", "actors": ["A", "B"], "messages": [["A", "B", "hi"]]},
    {"type": "split", "caption": "c", "unit": "%", "parts": [["x", 1.5], ["y", 2]]},
    {"type": "compare", "caption": "c", "columns": [{"title": "l", "items": ["1"]}, {"title": "r", "items": ["2"]}]},
    {"type": "hub", "caption": "c", "n": 5, "hub": "H"},
]


@pytest.mark.parametrize("f", GOOD, ids=lambda f: f["type"])
def test_every_type_draws(f):
    assert validate_figure(f) == []
    out = figure_html(f)
    assert out.startswith("<figure") and "<svg" in out and "data-step" in out


@pytest.mark.parametrize("bad", [
    None, "x", {"type": "pie"}, {"type": "flow", "caption": "c", "steps": ["one"]},
    {"type": "flow", "steps": ["a", "b"]},
    {"type": "sequence", "caption": "c", "actors": ["A", "B"], "messages": [["A", "Z", "hi"]]},
    {"type": "sequence", "caption": "c", "actors": ["A", "B"], "messages": [["A", "A", "hi"]]},
    {"type": "split", "caption": "c", "parts": [["x", 0], ["y", 2]]},
    {"type": "hub", "caption": "c", "n": 50, "hub": "H"},
])
def test_bad_figures_are_rejected_and_never_drawn(bad):
    assert validate_figure(bad)
    assert figure_html(bad) == ""


def test_text_is_escaped():
    f = copy.deepcopy(GOOD[0])
    f["steps"][0] = f["caption"] = '<script>"x"</script>'
    assert "<script>" not in figure_html(f)
