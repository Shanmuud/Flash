import pytest

from podcast_flashcards import transcript as T

# Shape of a real YouTube auto-caption VTT: each cue repeats the previous line,
# the new line carries word timing tags, and 10 ms "flash" cues repeat the text.
# "<SP>" marks the whitespace-only spacer lines YouTube emits (kept explicit so an
# editor can't strip them).
AUTO_VTT = """WEBVTT
Kind: captions
Language: en

00:00:00.000 --> 00:00:02.310 align:start position:0%
<SP>
hello<00:00:00.320><c> everyone</c><00:00:00.640><c> and</c><00:00:01.000><c> welcome</c>

00:00:02.310 --> 00:00:02.320 align:start position:0%
hello everyone and welcome
<SP>

00:00:02.320 --> 00:00:05.000 align:start position:0%
hello everyone and welcome
to<00:00:02.800><c> the</c><00:00:03.000><c> show</c>

00:00:05.000 --> 00:00:05.010 align:start position:0%
to the show
<SP>

00:00:05.010 --> 00:01:10.000 align:start position:0%
to the show
[Music]

00:01:10.000 --> 00:01:12.000 align:start position:0%
&gt;&gt; today we talk about MCTS &amp; self-play

00:11:00.000 --> 00:11:03.000
NOTE this is a cue whose text starts with NOTE

00:11:03.000 --> 00:11:05.000
the end
""".replace("<SP>", " ")

# The same file after something stripped trailing whitespace: the spacer lines
# become empty, which splits each cue's text from its timing line.
STRIPPED_VTT = AUTO_VTT.replace("\n \n", "\n\n")

MANUAL_VTT = """\ufeffWEBVTT

NOTE a comment block
that spans lines

STYLE
::cue { color: yellow }

intro-1
00:00.000 --> 00:02.000
<v Host>Welcome back.</v>

2
00:00:02.000 --> 00:00:04.500
Today: <i>AlphaGo</i>.
Second line.
"""


def test_parse_vtt_cleans_tags_and_noise():
    cues = T.parse_vtt(AUTO_VTT)
    assert cues[0].lines == ["hello everyone and welcome"]
    assert cues[0].start == 0 and cues[0].end == pytest.approx(2.31)
    assert all("[Music]" not in ln for c in cues for ln in c.lines)
    assert "today we talk about MCTS & self-play" in [ln for c in cues for ln in c.lines]


def test_parse_manual_vtt_header_note_style_and_ids():
    cues = T.parse_vtt(MANUAL_VTT)
    assert [c.lines for c in cues] == [["Welcome back."], ["Today: AlphaGo.", "Second line."]]
    assert cues[1].start == 2.0 and cues[1].end == 4.5


def test_dedupe_rolling_auto_captions():
    segs = T.dedupe(T.parse_vtt(AUTO_VTT))
    assert [s.text for s in segs] == [
        "hello everyone and welcome",
        "to the show",
        "today we talk about MCTS & self-play",
        "NOTE this is a cue whose text starts with NOTE",
        "the end",
    ]
    assert segs[1].start == pytest.approx(2.32)


def test_stripped_spacers_parse_the_same():
    assert STRIPPED_VTT != AUTO_VTT
    a = [(s.start, s.text) for s in T.dedupe(T.parse_vtt(AUTO_VTT))]
    b = [(s.start, s.text) for s in T.dedupe(T.parse_vtt(STRIPPED_VTT))]
    assert a == b


def test_dedupe_keeps_manual_captions():
    segs = T.dedupe(T.parse_vtt(MANUAL_VTT))
    assert [s.text for s in segs] == ["Welcome back.", "Today: AlphaGo.", "Second line."]


def _segs(n, every=30.0, text="word " * 20):
    return [T.Segment(i * every, f"{text}{i}") for i in range(n)]


def test_sectionize_by_chunks_without_chapters():
    segs = _segs(50)  # 0 .. 1470 s
    secs = T.sectionize(segs, chapters=None, duration_s=1500)
    assert [s["title"] for s in secs] == ["Part 1 (0:00–10:00)", "Part 2 (10:00–20:00)", "Part 3 (20:00–25:00)"]
    assert [(s["start_s"], s["end_s"]) for s in secs] == [(0, 600), (600, 1200), (1200, 1500)]
    assert secs[0]["transcript"].startswith("[0:00] ")
    assert "[1:00] " in secs[0]["transcript"]  # ~1-minute paragraphs


def test_sectionize_by_chapters_with_intro_and_gaps():
    segs = _segs(40)  # 0 .. 1170 s
    chapters = [
        {"start_time": 60, "end_time": 300, "title": "Monte Carlo Tree Search"},
        {"start_time": 300, "end_time": 330, "title": "Empty-ish"},
        {"start_time": 330, "end_time": 2000, "title": "Self-play"},
    ]
    secs = T.sectionize(segs, chapters=chapters, duration_s=2000)
    titles = [s["title"] for s in secs]
    assert titles == ["Intro", "Monte Carlo Tree Search", "Empty-ish", "Self-play"]
    assert secs[1]["start_s"] == 60 and secs[1]["end_s"] == 300


def test_sectionize_drops_sections_without_speech():
    segs = [T.Segment(10, "a"), T.Segment(900, "b")]
    chapters = [{"start_time": 0, "end_time": 100, "title": "A"},
                {"start_time": 100, "end_time": 800, "title": "Silent"},
                {"start_time": 800, "end_time": 1000, "title": "B"}]
    assert [s["title"] for s in T.sectionize(segs, chapters, 1000)] == ["A", "B"]


def test_long_sections_are_split_into_parts():
    segs = _segs(40, every=15.0, text="x" * 200 + " ")  # 10 min, ~8k chars of text
    secs = T.sectionize(segs, chapters=[{"start_time": 0, "end_time": 600, "title": "Big"}],
                        duration_s=600, max_chars=3000)
    assert len(secs) > 1
    assert secs[0]["title"] == f"Big (part 1/{len(secs)})"
    assert all(len(s["transcript"]) <= 3000 for s in secs)
    assert secs[0]["start_s"] == 0 and secs[-1]["end_s"] == 600
    assert all(a["end_s"] == b["start_s"] for a, b in zip(secs, secs[1:]))


INFO = {
    "id": "dQw4w9WgXcQ", "title": "Eric Jang: Building AlphaGo from scratch",
    "channel": "Dwarkesh Patel", "duration": 700,
    "chapters": None,
    "subtitles": {"de": [{"ext": "vtt", "url": "de"}], "live_chat": [{"ext": "json", "url": "chat"}]},
    "automatic_captions": {"en": [{"ext": "json3", "url": "j"}, {"ext": "vtt", "url": "auto-en"}],
                           "en-orig": [{"ext": "vtt", "url": "auto-en-orig"}],
                           "fr": [{"ext": "vtt", "url": "fr"}]},
}


def test_pick_track_prefers_manual_then_orig_auto():
    assert T.pick_track(INFO) == {"lang": "en-orig", "auto": True, "url": "auto-en-orig"}
    manual = dict(INFO, subtitles={"en-GB": [{"ext": "vtt", "url": "gb"}],
                                   "en": [{"ext": "srv3", "url": "x"}, {"ext": "vtt", "url": "man-en"}]})
    assert T.pick_track(manual) == {"lang": "en", "auto": False, "url": "man-en"}
    assert T.pick_track(dict(INFO, subtitles={}, automatic_captions={"fr": []})) is None


def test_build_result_and_markdown():
    res = T.build_result(INFO, AUTO_VTT, url="https://youtu.be/dQw4w9WgXcQ", track=T.pick_track(INFO))
    assert res["slug"] == "eric-jang-building-alphago-from-scratch"
    assert res["video"] == {"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "id": "dQw4w9WgXcQ",
                            "channel": "Dwarkesh Patel", "duration_s": 700,
                            "thumbnail": "https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg"}
    assert res["captions"] == {"lang": "en-orig", "auto": True, "chapters": False}
    assert [s["title"] for s in res["sections"]] == ["Part 1 (0:00–10:00)", "Part 2 (10:00–11:40)"]
    assert "hello everyone and welcome to the show" in res["sections"][0]["transcript"]

    md = T.transcript_markdown(res)
    assert md.startswith("# Eric Jang: Building AlphaGo from scratch")
    assert "Auto-generated captions" in md
    assert "## Part 2 (10:00–11:40)" in md
    assert "(https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=600s)" in md


def test_build_result_empty_captions():
    with pytest.raises(T.TranscriptError):
        T.build_result(INFO, "WEBVTT\n\n")


def test_fetch_uses_yt_dlp_without_network(monkeypatch):
    calls = {}

    class FakeResp:
        def read(self):
            return AUTO_VTT.encode()

    class FakeYDL:
        def __init__(self, opts):
            calls["opts"] = opts

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def extract_info(self, url, download):
            calls["url"], calls["download"] = url, download
            return INFO

        def urlopen(self, url):
            calls["caption_url"] = url
            return FakeResp()

    import types, sys
    monkeypatch.setitem(sys.modules, "yt_dlp", types.SimpleNamespace(YoutubeDL=FakeYDL))
    res = T.fetch("https://youtu.be/dQw4w9WgXcQ")
    assert calls["download"] is False and calls["opts"]["skip_download"] is True
    assert calls["caption_url"] == "auto-en-orig"
    assert res["title"] == INFO["title"]

    no_caps = dict(INFO, automatic_captions={})
    FakeYDL.extract_info = lambda self, url, download: no_caps
    with pytest.raises(T.TranscriptError, match="no en captions"):
        T.fetch("https://youtu.be/dQw4w9WgXcQ")
