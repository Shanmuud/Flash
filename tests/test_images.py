

from podcast_flashcards import images as I
from podcast_flashcards.deck import quality_warnings, validate
from podcast_flashcards.export_md import deck_to_markdown


GOOD = {
    "url": "https://upload.wikimedia.org/wikipedia/commons/8/8a/MOSFET_enhancement-mode_n-channel_en.svg",
    "alt": "NMOS cross-section",
    "credit": "Phirosiberia",
    "license": "CC BY-SA 4.0",
    "source_page": "https://commons.wikimedia.org/wiki/File:MOSFET_enhancement-mode_n-channel_en.svg",
}


def test_validate_image_requires_url_and_alt():
    assert I.validate_image(GOOD) == []
    assert I.validate_image({**GOOD, "url": ""})
    assert I.validate_image({**GOOD, "alt": ""})


def test_image_credit_quality_warning():
    deck = {"video": {"channel": ""}, "sections": [{"title": "t", "cards": [
        {"id": "x", "q": "Why?", "a": "Because.", "kind": "aha", "image": {**GOOD, "credit": ""}},
    ]}]}
    assert any("credit or license" in w for w in quality_warnings(deck))


def test_image_generic_credit_warning():
    deck = {"video": {"channel": ""}, "sections": [{"title": "t", "cards": [
        {"id": "x", "q": "Why?", "a": "Because.", "kind": "aha",
         "image": {**GOOD, "credit": "Wikipedia contributors"}},
    ]}]}
    assert any("generic" in w for w in quality_warnings(deck))


def test_image_logo_brand_quality_warning():
    deck = {"video": {"channel": ""}, "sections": [{"title": "t", "cards": [
        {"id": "logo-1", "q": "Why?", "a": "Because.", "kind": "aha", "image": {
            **GOOD,
            "url": "https://upload.wikimedia.org/wikipedia/commons/x/UPI_logo.svg",
            "alt": "UPI logo",
        }},
    ]}]}
    hits = [w for w in quality_warnings(deck) if "logo or brand" in w]
    assert hits and "logo-1" in hits[0]
    assert not any("logo or brand" in w for w in quality_warnings({
        "video": {"channel": ""},
        "sections": [{"title": "t", "cards": [{"id": "ok", "q": "Q?", "a": "A.", "kind": "aha", "image": GOOD}]}],
    }))


def test_image_html_shows_credit():
    html = I.image_html(GOOD)
    assert "img-credit" in html and "CC BY-SA" in html and "Phirosiberia" in html


def test_materialize_downloads(tmp_path, monkeypatch):
    data = b"<svg xmlns='http://www.w3.org/2000/svg'/>"

    class Resp:
        headers = {"Content-Type": "image/svg+xml"}

        def read(self, n=-1):
            return data

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(I._OPENER, "open", lambda *a, **k: Resp())
    monkeypatch.setattr(I, "_public_http_url", lambda u: True)
    deck = {"sections": [{"cards": [{"id": "chip-1", "image": dict(GOOD)}]}]}
    warns = I.materialize_images(deck, tmp_path)
    assert warns == []
    loc = deck["sections"][0]["cards"][0]["image"]["local"]
    assert (tmp_path / loc).read_bytes() == data


def test_export_md_includes_image_credit():
    deck = {
        "title": "T", "slug": "t", "schema": 1,
        "video": {"url": "https://youtu.be/x", "id": "x"},
        "sections": [{"title": "S", "start_s": 0, "cards": [
            {"id": "c1", "q": "Why?", "a": "Short.", "kind": "aha", "image": GOOD},
        ]}],
    }
    text = deck_to_markdown(deck)
    assert "CC BY-SA" in text and "MOSFET" in text


def test_deck_schema_accepts_further_reading():
    base = {"schema": 1, "slug": "t", "title": "T",
            "video": {"url": "https://youtu.be/x", "id": "x"},
            "sections": [{"title": "S", "start_s": 0, "cards": [
                {"id": "c1", "q": "Why?", "a": "A.", "kind": "aha"},
            ]}],
            "further_reading": [{"title": "Paper", "url": "https://example.com/p"}]}
    assert validate(base) == []
    assert validate({**base, "further_reading": [{"title": "", "url": "x"}]})