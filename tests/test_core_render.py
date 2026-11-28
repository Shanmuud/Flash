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
    assert "NOV 2026 · 5 cards" in html
    assert "<h1>Sample</h1>" in html
    assert '<p class="subtitle">Building AlphaGo from scratch</p>' in html
    assert 'Sample Channel' not in html.split('id="deck-data"')[0]  # ideas only: no host on the page
    assert "&larr; Home" not in html  # not inside a library
    # sections: timestamp link, numbered italic title, a text toggle
    assert 'href="https://www.youtube.com/watch?v=dQw4w9WgXcQ&amp;t=497s"' in html
    assert ">8:17</a>" in html and "<h2>Monte Carlo Tree Search</h2>" in html
    assert html.count('class="n"') == 5
    # legacy kinds map onto the v0.3 categories (how/formula -> model, why -> aha)
    assert 'data-kind="model"' in html and 'data-kind="aha"' in html
    assert 'class="chip"' not in html and 'class="stamp"' not in html
    assert 'id="onboard"' not in html and 'id="editor"' in html and 'class="tool star"' in html
    assert 'href="how.html"' in html
    # Markdown is rendered server-side, math left for KaTeX with \( \) delimiters
    assert "<ol><li><b>Select</b>: walk down the tree with PUCT.</li>" in html
    assert r"\(P(s,a)\)" in html and r"\[U(s,a)" in html
    assert ">8:40</a>" in html  # per-card timestamp after the answer
    for link in ("flashcards.apkg", "flashcards.md", "transcript.md", "Review", "how.html"):
        assert link in html
    for gone in ("due-today", "marked.min.js"):
        assert gone not in html
    assert (tmp_path / "static" / "fonts" / "et-book-roman-old-style-figures.woff").is_file()
    assert (tmp_path / "static" / "how.js").is_file()
    review = json.loads(html.split('id="deck-data">')[1].split("</script>")[0])
    assert len(review) == 5 and review[0]["a_html"].startswith("<ol>")
    assert {"kind", "label", "cue", "attributed", "section"} <= set(review[0])
    deck_json = json.loads(html.split('id="deck-json">')[1].split("</script>")[0])
    assert deck_json["slug"] == sample["slug"]  # embedded for "download the edited deck"


def test_how_page_decision_tree(sample, tmp_path):
    R.render_deck(sample, tmp_path)
    html = (tmp_path / "how.html").read_text(encoding="utf-8")
    assert "How these cards were made" in html and "What it's built on" in html
    for node in ("n-start", "n-year", "n-src", "n-opin", "n-kind", "n-and", "n-gates", "n-save"):
        assert f'id="{node}"' in html
    for kind in ("surprise", "aha", "unique", "model", "debate", "number", "term"):
        assert f'id="n-k-{kind}"' in html
    assert '<option value="mcts-1">' in html
    assert "aiming for 2–5 cards a section" in html
    assert 'src="static/how.js?v=' in html


def test_attribution_and_kind_counts(sample):
    assert R.is_attributed({"q": "According to the guest, why did X fail?", "a": "Y"})
    assert R.is_attributed({"q": "What does Sameer predict about MDR?", "a": "He predicts..."})
    assert not R.is_attributed({"q": "What is NPCI?", "a": "Think of it as a switchboard."})
    counts = {k["kind"]: k["count"] for k in R.kind_counts(sample)}
    assert sum(counts.values()) == 5 and counts["model"] >= 2  # how + formula
    sample["sections"][0]["cards"][0].update(kind="surprise", cue="Why?")
    review = R.flatten_cards(sample)
    assert review[0]["label"] == "Wait, what?" and review[0]["cue"] == "Why?"


def test_back_link_inside_library(sample, tmp_path):
    out = tmp_path / "decks" / sample["slug"]
    html = R.render_deck(sample, out).read_text(encoding="utf-8")
    assert 'href="../../index.html"' in html and "&larr; Home" in html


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
    assert '<span class="deck-sub">B</span>' in html and "5 cards" in html
    assert 'decks/new/index.html#review' in html  # one-click review from the library


def test_quotes_are_verified_and_opinions_recorded():
    from podcast_flashcards.render import parse_transcript, verify_quote, unverified_quotes, attribution_phrase, is_attributed
    tx = ("## Intro\n\n[0:06] [Nikhil] Hello there.\n"
          "[1:02:03] -So, each transaction is roughly 10 API calls. [Sohini] And all in milliseconds.\n")
    segs = parse_transcript(tx)
    assert segs[0] == (6, "Nikhil", "Hello there.")
    assert segs[1][0] == 3723 and segs[1][1] == "Nikhil"
    real = {"id": "a", "q": "x", "a": "y", "quote": "each transaction is roughly 10 API calls. And all in milliseconds"}
    q = verify_quote(real, segs)
    assert q and q["ts"] == "1:02:03" and q["text"] == real["quote"]
    fake = {"id": "b", "q": "x", "a": "y", "quote": "each transaction is roughly 20 API calls"}
    assert verify_quote(fake, segs) is None                      # never shown if not said
    assert verify_quote({"id": "c", "q": "x", "a": "y"}, segs) is None  # no quote chosen, none invented
    deck = {"sections": [{"cards": [real, fake]}]}
    assert unverified_quotes(deck, tx) == ["b"]
    assert attribution_phrase({"q": "New banks get burned, per Harshil.", "a": ""}) == "per Harshil"
    assert attribution_phrase({"q": "x", "a": "y", "who": "Sameer Nigam"}) == "Sameer Nigam"
    # labels like "Failed:" or "Push:" are not people
    assert not is_attributed({"kind": "model", "q": "Push: the payer starts it.", "a": "Failed: much of Asia."})


def test_verified_quote_time_is_placed_inside_a_long_paragraph():
    from podcast_flashcards.render import verify_quote

    first = "a" * 50 + " the tools cost a few million to 170 million dollars " + "b" * 46
    segs = [(0, "", first), (100, "", "Later talk.")]
    card = {"id": "c", "q": "x", "a": "y", "quote": "the tools cost a few million to 170 million dollars"}
    assert 25 <= verify_quote(card, segs)["t"] <= 45                      # a third of the way in, not the paragraph start
    segs = [(0, "", "the tools cost a few million to 170 million dollars")]
    assert verify_quote(card, segs)["t"] == 0                             # at the start, or no next paragraph: unchanged


def test_quote_time_ignores_an_empty_chapter_line_with_the_same_start():
    from podcast_flashcards.render import verify_quote

    body = "x" * 60 + " the tools cost a few million to 170 million dollars " + "y" * 60
    segs = [(0, "", ""), (0, "", body), (64, "", "Later talk.")]
    card = {"id": "c", "q": "x", "a": "y", "quote": "the tools cost a few million to 170 million dollars"}
    assert 20 <= verify_quote(card, segs)["t"] <= 35
