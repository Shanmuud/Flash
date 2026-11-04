"""Redesigned (book-style) deck page: title split, meta line, server-side Markdown, library."""

import json
from pathlib import Path

import pytest

from podcast_flashcards import render as R

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "sample_deck.json"


@pytest.fixture
def sample():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


@pytest.mark.parametrize("title, expect", [
    ("If UPI Is Free, Who Pays for It? | PhonePe, Razorpay & NPCI | WTF is Payments?",
     ("If UPI Is Free, Who Pays for It?", "PhonePe, Razorpay & NPCI · WTF is Payments?")),
    ("Eric Jang - Building AlphaGo from scratch", ("Eric Jang", "Building AlphaGo from scratch")),
    ("Eric Jang: Building AlphaGo from scratch", ("Eric Jang", "Building AlphaGo from scratch")),
    ("But what is a neural network?", ("But what is a neural network?", "")),
    ("Ratio 3:2 explained", ("Ratio 3:2 explained", "")),
])
def test_split_title(title, expect):
    assert R.split_title(title) == expect


def test_timestamps_and_month():
    assert R.hms(497) == "00:08:17" and R.hms(3725) == "01:02:05"
    assert R.short_ts(520) == "8:40" and R.short_ts(3725) == "1:02:05"
    assert R.month_label("2026-11-04") == "NOV 2026" and R.month_label("") == ""


def test_deck_page_structure(sample, tmp_path):
    html = R.render_deck(sample, tmp_path).read_text(encoding="utf-8")
    assert "FLASHCARDS · NOV 2026 · 5 CARDS" in html
    assert "<h1>Sample</h1>" in html and '<p class="subtitle">Building AlphaGo from scratch</p>' in html
    assert '<p class="channel">Sample Channel</p>' in html
    assert "&larr; Library" not in html  # not inside a library
    # sections: timestamp link above an italic title, plus a text toggle
    assert 'href="https://www.youtube.com/watch?v=dQw4w9WgXcQ&amp;t=497s"' in html
    assert "00:08:17 &#8599;" in html and "<h2>Monte Carlo Tree Search</h2>" in html
    assert html.count('class="toggle caps"') == 2
    # Markdown is rendered server-side, math left for KaTeX with \( \) delimiters
    assert "<ol><li><b>Select</b>: walk down the tree with PUCT.</li>" in html
    assert r"\(P(s,a)\)" in html and r"\[U(s,a)" in html
    assert "&#8599; 8:40" in html  # per-card timestamp after the answer
    for link in ("flashcards.apkg", "flashcards.md", "transcript.md", "Copy transcript", "Review"):
        assert link in html
    # no app-style leftovers
    for gone in ("btn", "theme-btn", "due-today", "marked.min.js"):
        assert gone not in html
    assert (tmp_path / "static" / "fonts" / "et-book-roman-old-style-figures.woff").is_file()
    review = json.loads(html.split('id="deck-data">')[1].split("</script>")[0])
    assert len(review) == 5 and review[0]["a_html"].startswith("<ol>")


def test_back_link_inside_library(sample, tmp_path):
    out = tmp_path / "decks" / sample["slug"]
    html = R.render_deck(sample, out).read_text(encoding="utf-8")
    assert 'href="../../index.html"' in html and "&larr; Library" in html


def test_card_html_is_escaped(sample, tmp_path):
    sample["sections"][0]["cards"][0]["q"] = "Is <script>alert(1)</script> safe?"
    html = R.render_deck(sample, tmp_path).read_text(encoding="utf-8")
    page = html.split('id="deck-data"')[0]
    assert "<script>alert(1)</script>" not in page and "&lt;script&gt;" in page


def test_library_newest_first(sample, tmp_path):
    for slug, created, title in (("old", "2025-01-02", "Old talk"), ("new", "2026-11-04", "A | B")):
        d = tmp_path / "decks" / slug
        d.mkdir(parents=True)
        (d / "deck.json").write_text(json.dumps(dict(sample, slug=slug, created=created, title=title)), "utf-8")
    html = R.render_index(tmp_path).read_text(encoding="utf-8")
    assert html.index("decks/new/index.html") < html.index("decks/old/index.html")
    assert '<p class="subtitle">B</p>' in html and "JAN 2025 · 5 CARDS" in html
