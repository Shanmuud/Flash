"""The public site: one column of today's paper at /, the website right below it, then decks/, guide/, install/."""

import json
import re
from pathlib import Path

import pytest

from podcast_flashcards.site import build_site

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "sample_deck.json"
PAGES = ("home", "decks", "guide", "install")


@pytest.fixture
def site(tmp_path):
    deck = json.loads(FIXTURE.read_text(encoding="utf-8"))
    d = tmp_path / "lib" / "decks" / deck["slug"]
    d.mkdir(parents=True)
    (d / "deck.json").write_text(json.dumps(deck), encoding="utf-8")
    return build_site(tmp_path / "out", tmp_path / "lib"), deck


def _local_links(html: str):
    for href in re.findall(r'(?:href|src)="([^"#]+)', html):
        if href.startswith(("http", "data:", "mailto:", "cursor:")):
            continue
        yield href.split("?", 1)[0]


def test_every_site_page_is_built_and_links_resolve(site):
    out, _ = site
    for page in PAGES:
        f = out / page / "index.html"
        assert f.is_file(), page
        html = f.read_text(encoding="utf-8")
        for href in _local_links(html):
            target = (f.parent / href).resolve()
            assert target.is_file() or (target / "index.html").is_file(), f"{page}: {href}"


def test_front_page_is_the_paper_then_the_site_on_scroll(site):
    out, _ = site
    f = out / "index.html"
    html = f.read_text(encoding="utf-8")
    paper, nav = html.index('class="sheet"'), html.index('<header class="nav"')
    assert paper < nav < html.index('id="how"') < html.index('id="install"')   # paper first, site below
    assert 'href="#site"' in html and 'id="site"' in html                  # "continued below" lands on the site
    assert "location.replace" not in html and "data-enter" not in html     # no redirect, no fold
    for href in _local_links(html):
        target = (f.parent / href).resolve()
        assert target.is_file() or (target / "index.html").is_file(), href


def test_old_home_links_land_on_the_front_page(site):
    out, _ = site
    html = (out / "home" / "index.html").read_text(encoding="utf-8")
    assert "../index.html#site" in html


def test_site_pages_link_back_to_the_front_page(site):
    out, _ = site
    for page in PAGES[1:]:
        html = (out / page / "index.html").read_text(encoding="utf-8")
        assert 'href="../index.html#site"' in html and "?paper" not in html and "read-paper" not in html


def test_decks_page_lists_every_deck_and_deck_pages_link_back_to_it(site):
    out, deck = site
    html = (out / "decks" / "index.html").read_text(encoding="utf-8")
    assert f'../{deck["slug"]}/index.html' in html
    deck_html = (out / deck["slug"] / "index.html").read_text(encoding="utf-8")
    assert "../decks/index.html" in deck_html


def test_install_page_has_a_no_agent_path(site):
    out, _ = site
    html = (out / "install" / "index.html").read_text(encoding="utf-8")
    assert "No agent" in html and " fetch &lt;youtube url&gt;" in html and " save deck.json" in html
    assert "OWNER" not in html


def test_site_shows_the_workflow_terminal_then_the_real_deck(site):
    out, deck = site
    html = (out / "index.html").read_text(encoding="utf-8")
    nav = html.index('<header class="nav"')
    term, arrow, browser = html.index('class="term-win'), html.index('class="flow-link"'), html.index('class="pv flow-step"')
    assert nav < term < arrow < browser                                      # in the website, not in the paper
    assert 'class="term-win' not in html[:nav]
    assert "claude plugin install flash@flash" in html and "make flashcards from" in html
    assert f'decks/{deck["slug"]}/index.html' in html                      # the browser shows the deck's own path
    first_q = deck["sections"][0]["cards"][0]["q"]
    assert any(c["q"] in html for s in deck["sections"] for c in s["cards"]), first_q
    for view in ("pv-deck", "pv-review", "pv-notes"):
        assert f'id="{view}"' in html
    assert "no account" not in html.lower() and "podcast in a week" not in html
