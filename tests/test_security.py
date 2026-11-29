"""Hostile decks: an agent's deck JSON can be steered by a video's transcript or description
(prompt injection), so nothing in it may become script on a deck page or a path outside the deck."""

import json
from pathlib import Path

import pytest

from podcast_flashcards import deck as D
from podcast_flashcards import images as I
from podcast_flashcards.render import _env
from html.parser import HTMLParser


def live_script(html: str) -> list:
    """Anything in parsed HTML that would run: inline scripts (not JSON data), on* handlers, javascript: links."""
    found = []

    class P(HTMLParser):
        def handle_starttag(self, tag, attrs):
            a = dict(attrs)
            if tag == "script" and not a.get("src") and a.get("type") != "application/json":
                found.append(("inline <script>", self.getpos()))
            for k, v in a.items():
                if k.startswith("on"):
                    found.append((tag, k))
                if k in ("href", "src", "action", "formaction") and (v or "").strip().lower().startswith(("javascript:", "data:text/html")):
                    found.append((tag, k, v))

    # the one known inline script: picks the reading look before paint; it holds no deck content
    early = '<script>try{if(localStorage.getItem("pf:font")==="book")document.documentElement.dataset.font="book"}catch(e){}</script>'
    P().feed(html.replace(early, ""))
    return found

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "sample_deck.json"
JS = "javascript:alert(document.domain)"


def hostile_deck():
    d = json.loads(FIXTURE.read_text(encoding="utf-8"))
    card = d["sections"][0]["cards"][0]
    card["q"] = 'What is <script>alert(1)</script> <img src=x onerror=alert(2)>?'
    card["a"] = 'See [this](javascript:alert(3)) and <a href="javascript:alert(4)">that</a>. `<b>code</b>`'
    return d


@pytest.mark.parametrize("url", [JS, " JavaScript:alert(1)", "data:text/html,<script>alert(1)</script>", "file:///etc/passwd"])
def test_video_url_must_be_a_web_link(url):
    d = hostile_deck()
    d["video"]["url"] = url
    assert any("video.url" in e for e in D.validate(d)), url


def test_video_thumbnail_must_be_a_web_link():
    d = hostile_deck()
    d["video"]["thumbnail"] = JS
    assert any("video.thumbnail" in e for e in D.validate(d))


def test_a_bare_youtube_id_still_saves_as_a_full_link(tmp_path, monkeypatch):
    monkeypatch.setenv("PODCAST_FLASHCARDS_HOME", str(tmp_path))
    d = D.normalize({**hostile_deck(), "video": {"url": "dX9CGRZwD-w"}})
    assert d["video"]["url"] == "https://www.youtube.com/watch?v=dX9CGRZwD-w"
    assert not [e for e in D.validate(d) if "video" in e]


@pytest.mark.parametrize("field,value", [("source_page", JS), ("url", JS), ("local", "../../../secrets.png"),
                                         ("local", "assets/../../x.png"), ("local", "C:/Windows/win.ini")])
def test_image_fields_cannot_carry_script_or_escape_the_deck(field, value):
    img = {"url": "https://upload.wikimedia.org/a.png", "alt": "a chip", "credit": "Jane Doe", "license": "CC BY 4.0",
           "source_page": "https://commons.wikimedia.org/wiki/File:A.png"}
    img[field] = value
    assert I.validate_image(img), (field, value)
    assert JS not in I.image_html(img)


def test_card_text_is_escaped_and_links_are_web_only():
    from podcast_flashcards.export_anki import markdown_to_html

    d = hostile_deck()
    c = d["sections"][0]["cards"][0]
    out = markdown_to_html(c["q"]) + markdown_to_html(c["a"])
    assert live_script(out) == []
    assert "&lt;script&gt;" in out                                          # shown as text, not run


def test_templates_never_print_a_script_link_even_for_an_old_unchecked_deck():
    """Decks saved before validation existed are re-rendered by refresh/site; the web_url filter guards them."""
    f = _env().filters["web_url"]
    assert f(JS) == "#" and f("data:text/html,x") == "#" and f(None) == "#"
    assert f("https://youtu.be/x") == "https://youtu.be/x"
    deck_tpl = (Path(__file__).resolve().parents[1] / "src/podcast_flashcards/templates/deck.html").read_text(encoding="utf-8")
    for var in ("video.url", "section.watch_url", "card.watch_url", "link.url"):
        assert f"{{{{ {var} | web_url }}}}" in deck_tpl, var


def test_rendered_hostile_deck_page_has_no_script_links(tmp_path, monkeypatch):
    """End to end: a deck whose video link slipped past validation (an old deck.json) renders without a javascript: href."""
    from podcast_flashcards.render import render_deck

    d = hostile_deck()
    d["video"]["url"] = JS
    d.setdefault("further_reading", []).append({"title": "evil", "url": JS})
    card = d["sections"][0]["cards"][0]
    card["q"] = "</script><script>alert(1)</script>" + card["q"]           # tries to break out of the page's JSON data
    card["quote"] = "</script><script>alert(5)</script>"
    render_deck(d, tmp_path, transcript_text="")
    for page in ("index.html", "how.html"):
        html = (tmp_path / page).read_text(encoding="utf-8")
        assert live_script(html) == [], page
        assert "<script>alert" not in html, page


def test_image_download_never_buffers_more_than_the_cap(tmp_path, monkeypatch):
    asked = {}

    class Resp:
        headers = {"Content-Type": "image/png"}

        def read(self, n=-1):
            asked["n"] = n
            return b"\x89PNG" + b"0" * (n if n > 0 else 50_000_000)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(I._OPENER, "open", lambda req, timeout=0: Resp())
    monkeypatch.setattr(I, "_public_http_url", lambda u: True)
    monkeypatch.setattr(I.time, "sleep", lambda s: None)
    d = {"sections": [{"cards": [{"id": "c1", "image": {"url": "https://example.org/huge.png", "alt": "big", "credit": "A",
                                                          "license": "CC0", "source_page": "https://example.org/"}}]}]}
    warnings = I.materialize_images(d, tmp_path)
    assert 0 < asked["n"] <= 12_000_001
    assert warnings and "larger than 12 MB" in warnings[0]
    assert not list((tmp_path / "assets").iterdir())


def test_slug_cannot_leave_the_decks_folder():
    for bad in ("../evil", "..", "a/b", "C:\\x", "a..b/../c"):
        with pytest.raises(ValueError):
            D.deck_dir(bad)


@pytest.mark.parametrize("url", ["http://127.0.0.1/a.png", "http://localhost:8000/a.png", "http://169.254.169.254/latest/meta-data/",
                                 "http://10.0.0.5/a.png", "http://192.168.1.1/a.png", "http://[::1]/a.png", "file:///etc/passwd",
                                 "ftp://example.org/a.png", "http://0.0.0.0/a.png"])
def test_card_images_never_reach_this_machine_or_the_local_network(url):
    assert I._public_http_url(url) is False


def test_an_image_url_that_redirects_into_the_local_network_is_refused():
    import urllib.error
    import urllib.request

    h = I._PublicRedirects()
    req = urllib.request.Request("https://example.org/a.png")
    with pytest.raises(urllib.error.URLError):
        h.redirect_request(req, None, 302, "Found", {}, "http://169.254.169.254/latest/meta-data/")


def test_local_image_urls_are_skipped_with_a_warning_and_nothing_written(tmp_path):
    d = {"sections": [{"cards": [{"id": "c1", "image": {"url": "http://127.0.0.1:9/a.png", "alt": "a", "credit": "A",
                                                          "license": "CC0", "source_page": "https://example.org/"}}]}]}
    warns = I.materialize_images(d, tmp_path)
    assert warns and "not a public" in warns[0] and "local" not in d["sections"][0]["cards"][0]["image"]


@pytest.mark.parametrize("name", ["id_rsa", "notes.txt", ".env", "deck.json"])
def test_subtitle_path_only_reads_caption_files(tmp_path, name):
    from podcast_flashcards import transcript as T

    f = tmp_path / name
    f.write_text("WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nsecret\n", encoding="utf-8")
    with pytest.raises(T.TranscriptError, match="vtt or .srt"):
        T.fetch_from_subtitle("https://youtu.be/dX9CGRZwD-w", f)


@pytest.mark.parametrize("url", ["https://example.org/talk", "http://169.254.169.254/", "file:///etc/passwd", "https://evil.com/?youtube.com"])
def test_network_fetch_is_youtube_only(url):
    from podcast_flashcards import transcript as T

    with pytest.raises(T.TranscriptError, match="YouTube links"):
        T.extract_info(url)


def test_youtube_links_still_pass_the_host_check():
    from podcast_flashcards import transcript as T

    for u in ("https://www.youtube.com/watch?v=dX9CGRZwD-w", "youtu.be/dX9CGRZwD-w", "https://m.youtube.com/watch?v=x",
              "https://music.youtube.com/watch?v=x", "dX9CGRZwD-w"):
        assert T._youtube_host(u), u


def test_questions_with_dropped_words_are_flagged():
    d = json.loads(FIXTURE.read_text(encoding="utf-8"))
    d["sections"][0]["cards"][0]["q"] = "What is an instruction set architecture (ISA), ?"
    assert any("broken punctuation" in w for w in D.quality_warnings(d))
    d["sections"][0]["cards"][0]["q"] = "Why does calling `Fu()` resemble a factory?"
    assert not any("broken punctuation" in w for w in D.quality_warnings(d))
