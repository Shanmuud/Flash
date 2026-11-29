"""podcast-flashcards phone: a private, read-only link to the library over home Wi-Fi."""

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from podcast_flashcards import phone as P

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "sample_deck.json"


@pytest.fixture
def lib(tmp_path):
    from podcast_flashcards.render import render_deck, render_index

    deck = json.loads(FIXTURE.read_text(encoding="utf-8"))
    d = tmp_path / "decks" / deck["slug"]
    d.mkdir(parents=True)
    (d / "deck.json").write_text(json.dumps(deck), encoding="utf-8")
    render_deck(deck, d, transcript_text="hello")
    (d / "assets").mkdir()
    (d / "assets" / "a.png").write_bytes(b"\x89PNG")
    (d / "deck.backup-1.json").write_text("{}", encoding="utf-8")
    (d / "flashcards.apkg").write_bytes(b"PK")
    (tmp_path / "profile.json").write_text('{"cookies_file": "x"}', encoding="utf-8")
    (tmp_path / "cookies.txt").write_text("secret", encoding="utf-8")
    render_index(tmp_path)
    return tmp_path, deck["slug"]


@pytest.fixture
def served(lib):
    home, slug = lib
    secret = P.link_secret(home)
    httpd = P.make_server(home, secret, "127.0.0.1", 0)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    yield base, secret, slug
    httpd.shutdown(); httpd.server_close()


def get(url):
    try:
        with urllib.request.urlopen(url, timeout=5) as r:  # noqa: S310 - test server on 127.0.0.1
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""


def test_library_and_decks_open_through_the_private_link(served):
    base, secret, slug = served
    assert get(f"{base}/{secret}/")[0] == 200
    status, body = get(f"{base}/{secret}/decks/{slug}/index.html")
    assert status == 200 and b"review-link" in body
    assert get(f"{base}/{secret}/decks/{slug}/assets/a.png")[0] == 200
    assert get(f"{base}/{secret}/decks/{slug}/flashcards.apkg")[0] == 200
    assert get(f"{base}/{secret}/static/app.js")[0] == 200


@pytest.mark.parametrize("path", ["/", "/index.html", "/decks/", "/wrongsecret/index.html"])
def test_without_the_secret_nothing_is_served(served, path):
    base, _, _ = served
    assert get(base + path)[0] == 404


@pytest.mark.parametrize("rel", ["profile.json", "cookies.txt", ".phone-link", "decks/", "decks/{slug}/deck.backup-1.json",
                                 "decks/{slug}/deck.json", "../profile.json", "decks/{slug}/../../profile.json", "%2e%2e/profile.json"])
def test_private_files_and_folders_stay_private(served, rel):
    base, secret, slug = served
    assert get(f"{base}/{secret}/" + rel.format(slug=slug))[0] == 404


def test_the_link_stays_the_same_until_a_new_one_is_asked_for(tmp_path):
    a = P.link_secret(tmp_path)
    assert P.link_secret(tmp_path) == a and len(a) >= 16
    assert P.link_secret(tmp_path, new=True) != a


def test_qr_code_is_drawn_for_the_link():
    assert len(P.qr_text("http://192.168.1.23:8765/abc/").splitlines()) > 10
