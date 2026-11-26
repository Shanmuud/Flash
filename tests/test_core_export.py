import json
import sqlite3
import zipfile
from pathlib import Path

import pytest

from podcast_flashcards import export_anki as A
from podcast_flashcards import export_md as M

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "sample_deck.json"


@pytest.fixture
def sample():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


# ------------------------------------------------------------- markdown -> html
@pytest.mark.parametrize("md, html", [
    ("The prior $P(s,a)$.", "The prior \\(P(s,a)\\)."),
    ("$$U = c \\frac{a}{b}$$", "\\[U = c \\frac{a}{b}\\]"),
    ("It costs $5 and $10.", "It costs $5 and $10."),
    ("**bold** and *it* and `x<y`", "<b>bold</b> and <i>it</i> and <code>x&lt;y</code>"),
    ("a < b & c", "a &lt; b &amp; c"),
    ("$a<b$", "\\(a&lt;b\\)"),
    ("snake_case_name stays", "snake_case_name stays"),
    ("[link](https://x.org/a?b=1&c=2)", '<a href="https://x.org/a?b=1&amp;c=2">link</a>'),
])
def test_markdown_inline(md, html):
    assert A.markdown_to_html(md) == html


def test_markdown_blocks():
    md = "1. **Select**: walk\n2. **Expand**: $(p, v)$\n   continued\n\nAfter.\nLine two."
    out = A.markdown_to_html(md)
    assert out == ("<ol><li><b>Select</b>: walk</li><li><b>Expand</b>: \\((p, v)\\) continued</li></ol>"
                   "<p>After.<br>Line two.</p>")
    assert A.markdown_to_html("- a\n- b") == "<ul><li>a</li><li>b</li></ul>"
    assert A.markdown_to_html("```\nx = 1 < 2\n```") == "<pre><code>x = 1 &lt; 2</code></pre>"


def test_display_math_with_inline_inside_paragraph():
    md = "Text.\n\n$$U(s,a) = c_{puct} P(s,a)$$"
    assert A.markdown_to_html(md) == "<p>Text.</p><p>\\[U(s,a) = c_{puct} P(s,a)\\]</p>"


# --------------------------------------------------------------------- anki
def test_stable_ids():
    assert A.stable_id("x") == A.stable_id("x")
    assert A.stable_id("x") != A.stable_id("y")
    assert (1 << 30) <= A.stable_id("anything") < (1 << 31)


def test_export_anki(sample, tmp_path):
    out = A.export_anki(sample, tmp_path / "out" / "flashcards.apkg")
    assert out.exists()
    with zipfile.ZipFile(out) as z:
        names = z.namelist()
        assert "collection.anki2" in names
        z.extract("collection.anki2", tmp_path)
    con = sqlite3.connect(tmp_path / "collection.anki2")
    try:
        rows = con.execute("select guid, flds, tags from notes").fetchall()
        decks = json.loads(con.execute("select decks from col").fetchone()[0])
    finally:
        con.close()
    assert len(rows) == 5
    fields = {r[1].split("\x1f")[5]: (r[1].split("\x1f"), r[2]) for r in rows}
    f, tags = fields["mcts-2"]
    assert "\\(P(s,a)\\)" in f[1] and "\\[U(s,a)" in f[1]
    assert f[2] == "Monte Carlo Tree Search" and f[4] == "How it works"
    assert "monte-carlo-tree-search" in tags.split() and "puct" in tags.split()
    # a card without t_s links to its section start
    assert "t=497s" in fields["mcts-2"][0][3] and "t=520s" in fields["mcts-1"][0][3]
    assert any(d.get("name") == "Podcast flashcards::" + sample["title"] for d in decks.values())

    # re-exporting gives the same deck id and note guids (re-import updates, no duplicates)
    deck_ids = {int(k) for k in decks} - {1}
    assert deck_ids == {A.stable_id("podcast-flashcards:deck:sample-alphago")}
    pkg2 = A.build_package(sample)
    assert sorted(n.guid for n in pkg2.decks[0].notes) == sorted(r[0] for r in rows)


# ----------------------------------------------------------------- markdown
def test_export_md(sample, tmp_path):
    out = M.export_md(sample, tmp_path / "flashcards.md")
    text = out.read_text(encoding="utf-8")
    assert text.startswith("# Sample: Building AlphaGo from scratch\n\n5 cards · Sample Channel · 2026-11-04")
    assert "## Monte Carlo Tree Search [▶ 8:17](https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=497s)" in text
    assert "**1.** What are the three steps of one MCTS simulation in AlphaZero?" in text
    assert "> 1. **Select**: walk down the tree with PUCT." in text
    assert "> How it works · [▶ 8:40](https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=520s) · #mcts" in text
    assert "**5.** Roughly how many legal moves" in text
    assert "$$U(s,a)" in text  # LaTeX untouched
