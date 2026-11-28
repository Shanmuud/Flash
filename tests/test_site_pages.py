"""The public site: today's paper at / as the onboarding, then a website at home/, decks/, guide/, install/."""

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


def test_paper_is_the_onboarding_and_leads_into_the_site(site):
    out, _ = site
    html = (out / "index.html").read_text(encoding="utf-8")
    assert 'location.replace("home/index.html"' in html          # returning readers skip the paper
    assert 'indexOf("paper")' in html                             # ...unless they ask for it
    assert html.count("data-enter") >= 3                          # nav, last page, floating pill
    assert 'class="enter-pill"' in html and 'id="enter"' in html


def test_site_pages_mark_the_paper_read_and_link_back_to_it(site):
    out, _ = site
    for page in PAGES:
        html = (out / page / "index.html").read_text(encoding="utf-8")
        assert 'localStorage.setItem("flash:read-paper","1")' in html
        assert "../index.html?paper" in html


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
