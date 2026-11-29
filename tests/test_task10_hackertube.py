from pathlib import Path
"""HackerTube round-2 fixes: anecdote warnings, 429 backoff, cookies file."""

import pytest

from podcast_flashcards import profile as P
from podcast_flashcards import transcript as T
from podcast_flashcards.deck import back_looks_like_pure_narrative, quality_warnings

SINEK_PILOT_BACK = (
    "Ground unease on the radio signaled real danger; the pilot dove through storms to suppress "
    "fire in a valley, counting passes aloud while ammo lasted so **22** troops returned with "
    "zero casualties."
)
MECHANISM_BACK = (
    "Medals reward sacrificing yourself so others gain; typical business bonuses reward sacrificing "
    "others so you gain—the talk argues organizations feel unsafe when incentives run backward."
)


def test_back_narrative_heuristic():
    assert back_looks_like_pure_narrative(SINEK_PILOT_BACK)
    assert not back_looks_like_pure_narrative(MECHANISM_BACK)


def test_quality_warns_pure_narrative_back():
    deck = {
        "video": {"url": "https://youtu.be/x", "id": "x", "duration_s": 2760},
        "sections": [
            {
                "title": "Sacrifice norms",
                "cards": [{"id": "sac-1", "q": "Why?", "a": SINEK_PILOT_BACK, "kind": "unique"}],
            }
        ],
    }
    warns = quality_warnings(deck)
    assert any("narrative only" in w and "sac-1" in w for w in warns)


def test_ydl_opts_prefers_cookie_file(tmp_path, monkeypatch):
    cookies = tmp_path / "cookies.txt"
    cookies.write_text("# Netscape HTTP Cookie File\n", encoding="utf-8")
    monkeypatch.setenv(P.ENV_COOKIES_FILE, str(cookies))
    monkeypatch.delenv(P.ENV_COOKIES_BROWSER, raising=False)
    opts = T._ydl_opts()
    copy = Path(opts["cookiefile"])
    assert copy != cookies and copy.read_text(encoding="utf-8") == cookies.read_text(encoding="utf-8")  # yt-dlp gets a copy
    assert "cookiesfrombrowser" not in opts
    T._drop_cookie_copy(opts)
    assert not copy.exists() and cookies.exists()                       # copy removed, the user's file untouched


def test_cookies_browser_cleared_when_file_set(tmp_path, monkeypatch):
    cookies = tmp_path / "cookies.txt"
    cookies.write_text("# Netscape HTTP Cookie File\n", encoding="utf-8")
    monkeypatch.setenv(P.ENV_COOKIES_FILE, str(cookies))
    monkeypatch.setenv(P.ENV_COOKIES_BROWSER, "chrome")
    assert P.cookies_from_browser_name() == ""


def test_extract_info_429_backoff_seconds(monkeypatch):
    sleeps: list[float] = []
    monkeypatch.setattr(T.time, "sleep", lambda s: sleeps.append(s))
    calls = {"n": 0}

    class YDL:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def extract_info(self, url, download=False):
            calls["n"] += 1
            if calls["n"] <= 3:
                raise RuntimeError("HTTP Error 429: Too Many Requests")
            return {
                "id": "x",
                "subtitles": {"en": [{"ext": "vtt", "url": "http://example/cap.vtt"}]},
                "automatic_captions": {},
            }

        def urlopen(self, url):
            class R:
                def read(self):
                    return b"WEBVTT\n\n00:00:00.000 --> 00:00:02.000\nHi\n"

            return R()

    import yt_dlp

    monkeypatch.setattr(yt_dlp, "YoutubeDL", lambda opts: YDL())
    T.extract_info("https://www.youtube.com/watch?v=x")
    assert sleeps == [5, 20, 60]


def test_extract_info_429_error_message(monkeypatch):
    monkeypatch.setattr(T.time, "sleep", lambda _s: None)

    class YDL:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def extract_info(self, url, download=False):
            raise RuntimeError("HTTP Error 429: Too Many Requests")

    import yt_dlp

    monkeypatch.setattr(yt_dlp, "YoutubeDL", lambda opts: YDL())
    with pytest.raises(T.TranscriptError, match="(?i)wait a minute and call fetch_video again"):
        T.extract_info("https://www.youtube.com/watch?v=x")