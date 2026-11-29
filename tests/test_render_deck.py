import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from podcast_flashcards.render import render_deck  # noqa: E402

FIXTURE = ROOT / "fixtures" / "sample_deck.json"


def _deck():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_render_deck_writes_index_and_static(tmp_path):
    dest = render_deck(_deck(), tmp_path)
    assert dest == tmp_path / "index.html"
    html = dest.read_text(encoding="utf-8")
    assert "Sample: Building AlphaGo from scratch" in html
    assert "5 cards" in html
    assert ">Episode</a>" in html
    assert '<div class="a-body">' in html and 'class="video"' not in html
    assert (tmp_path / "static" / "style.css").is_file()
    assert (tmp_path / "static" / "app.js").is_file()
    assert 'href="static/book.css?v=' in html and (tmp_path / "static" / "book.css").is_file()
    assert "http://127.0.0.1" not in html
    assert 'src="/static' not in html


def test_render_deck_sections_youtube_and_cards(tmp_path):
    html = render_deck(_deck(), tmp_path).read_text(encoding="utf-8")
    assert "Monte Carlo Tree Search" in html
    assert "Self-play" in html
    assert ">8:17</a>" in html  # section timestamp link
    assert "t=497s" in html
    assert "t=3633s" in html
    assert "t=520s" in html
    assert "t=3700s" in html
    assert "What are the three steps of one MCTS simulation in AlphaZero?" in html
    assert html.count('aria-expanded="false"') == 5
    assert 'class="mark"' in html
    assert "review-link" in html
    assert "id=\"review\"" in html
    assert "flashcards.apkg" in html
    assert "flashcards.md" in html
    assert "transcript.md" in html
    assert "katex" in html
    assert "id=\"deck-data\"" in html


def test_render_deck_embeds_transcript(tmp_path):
    (tmp_path / "transcript.md").write_text("hello from the show", encoding="utf-8")
    html = render_deck(_deck(), tmp_path).read_text(encoding="utf-8")
    assert "hello from the show" in html


def test_deck_page_has_continue_and_phone_dock(tmp_path):
    """Continue where you left off + a thumb-reach dock on phones; Review is the main toolbar action."""
    html = render_deck(_deck(), tmp_path).read_text(encoding="utf-8")
    assert 'id="resume"' in html and 'id="resume-go"' in html and "Continue where you left off" in html
    assert 'id="dock"' in html and 'id="dock-review"' in html and 'id="dock-view"' in html
    assert 'class="label review-pill"' in html
    assert html.index('class="bar-main"') < html.index('class="bar-more"')        # Review + views first, downloads after
    app = (tmp_path / "static" / "app.js").read_text(encoding="utf-8")
    assert 'local.set("pf:last"' in app and 'K("last")' in app                    # remembered per deck and across decks


def test_deck_opens_with_the_talk_in_brief(tmp_path):
    """A deck's summary comes first: overview, then parts with jump-to-moment timestamps, before any card."""
    html = render_deck(_deck(), tmp_path).read_text(encoding="utf-8")
    assert "The talk in brief" in html and 'id="summary"' in html
    assert html.index('id="summary"') < html.index('id="s-1"')
    assert "Searching with a learned prior" in html and "<b>Monte Carlo Tree Search</b>" in html
    assert "t=497s" in html.split('id="s-1"')[0]                                   # part timestamp links to the video


def test_summary_is_validated_and_optional():
    from podcast_flashcards import deck as D

    d = _deck()
    assert not D.validate(d)
    d.pop("summary")
    assert not D.validate(d) and any(w.startswith("no summary") for w in D.quality_warnings(d))
    for bad in ({"overview": ""}, {"overview": "x" * 1300}, {"overview": "ok", "parts": [{"title": "", "text": "t"}]},
                {"overview": "ok", "parts": [{"title": "t", "text": "t", "t_s": -1}]}, {"overview": "ok", "extra": 1}, "text"):
        d["summary"] = bad
        assert any(e.startswith("summary") for e in D.validate(d)), bad


def test_markdown_export_starts_with_the_summary():
    from podcast_flashcards.export_md import deck_to_markdown

    out = deck_to_markdown(_deck())
    assert out.index("## The talk in brief") < out.index("## Monte Carlo Tree Search")
    assert "### Searching with a learned prior [▶" in out
