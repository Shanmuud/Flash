"""Server tools, called directly (no network), plus a real stdio round-trip."""

import asyncio
import builtins
import json
import os
import sys
from pathlib import Path

import pytest

from podcast_flashcards import server as S
from podcast_flashcards import transcript as T

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "fixtures" / "sample_deck.json"

VTT = """WEBVTT

00:00:01.000 --> 00:00:04.000
Today we build AlphaGo from scratch.

00:08:20.000 --> 00:08:25.000
Monte Carlo tree search uses the prior from the network.

00:12:00.000 --> 00:12:05.000
Self-play makes the training data.
"""

INFO = {"id": "dQw4w9WgXcQ", "title": "Sample: Building AlphaGo from scratch", "channel": "Sample Channel",
        "duration": 7200, "subtitles": {"en": [{"ext": "vtt", "url": "x"}]},
        "chapters": [{"start_time": 0, "end_time": 497, "title": "Intro"},
                     {"start_time": 497, "end_time": 700, "title": "Monte Carlo Tree Search"},
                     {"start_time": 700, "end_time": 7200, "title": "Self-play"}]}


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PODCAST_FLASHCARDS_HOME", str(tmp_path))
    return tmp_path


@pytest.fixture
def fake_fetch(monkeypatch):
    calls = []

    def fetch(url, max_chars=12000, langs=("en",)):
        calls.append(url)
        return T.build_result(INFO, VTT, url, max_chars, {"lang": "en", "auto": False, "url": "x"})

    monkeypatch.setattr(T, "fetch", fetch)
    return calls


@pytest.fixture
def sample():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_fetch_video_caches_transcript(home, fake_fetch):
    url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    res = S.fetch_video(url)
    assert res["slug"] == "sample-building-alphago-from-scratch"
    assert [s["title"] for s in res["sections"]] == ["Intro", "Monte Carlo Tree Search", "Self-play"]
    assert "[8:20] Monte Carlo tree search" in res["sections"][1]["transcript"]
    tpath = Path(res["transcript_path"])
    assert tpath == home / "decks" / res["slug"] / "transcript.md" and tpath.exists()
    assert "## Monte Carlo Tree Search" in tpath.read_text(encoding="utf-8")
    assert "get_card_guidelines" in res["next_step"]

    again = S.fetch_video("https://youtu.be/dQw4w9WgXcQ")  # same video, other URL form
    assert again["cached"] is True and len(fake_fetch) == 1
    assert again["sections"] == res["sections"]
    S.fetch_video(url, max_chars_per_section=5000)  # different sectioning -> refetch
    assert len(fake_fetch) == 2


def test_fetch_video_always_returns_a_lowercase_slug(home, monkeypatch):
    def fetch(url, max_chars=12000, langs=("en",)):
        res = T.build_result(INFO, VTT, url, max_chars)
        res["slug"] = "If-UPI-Is-Free"  # what the last real run handed back
        return res

    monkeypatch.setattr(T, "fetch", fetch)
    res = S.fetch_video("https://youtu.be/dQw4w9WgXcQ")
    assert res["slug"] == "if-upi-is-free"
    assert Path(res["transcript_path"]).parent.name == "if-upi-is-free"
    deck = {"slug": res["slug"], "title": res["title"], "video": res["video"],
            "sections": [{"title": "Intro", "start_s": 0,
                          "cards": [{"q": "Q?", "a": "A.", "kind": "concept"}]}]}
    assert S.save_deck(deck)["ok"] is True
    # an agent that echoes a capitalised slug is still accepted
    assert S.save_deck(dict(deck, slug="If-UPI-Is-Free"))["slug"] == "if-upi-is-free"


def test_fetch_video_error_propagates(home, monkeypatch):
    def boom(url, max_chars=12000, langs=("en",)):
        raise T.TranscriptError("no en captions (manual or automatic) for this video")
    monkeypatch.setattr(T, "fetch", boom)
    with pytest.raises(T.TranscriptError, match="no en captions"):
        S.fetch_video("https://youtu.be/dQw4w9WgXcQ")


def test_guidelines_include_profile(home):
    S.update_profile({"level": "advanced", "cards_per_section": [2, 4]})
    text = S.get_card_guidelines()
    assert "**advanced**" in text and "hard cap 40" in text and "save_deck" in text


def test_save_deck_writes_everything(home, sample):
    (home / "decks" / sample["slug"]).mkdir(parents=True)
    (home / "decks" / sample["slug"] / "transcript.md").write_text("# T\n", encoding="utf-8")
    res = S.save_deck(sample)
    assert res["ok"] is True, res
    assert res["cards"] == 5 and res["sections"] == 2 and "warnings" not in res
    d = home / "decks" / "sample-alphago"
    assert res["paths"] == {
        "deck_json": str(d / "deck.json"), "transcript": str(d / "transcript.md"),
        "anki": str(d / "flashcards.apkg"), "markdown": str(d / "flashcards.md"),
        "html": str(d / "index.html"), "library_index": str(home / "index.html")}
    for p in res["paths"].values():
        assert Path(p).exists(), p
    assert res["open"].startswith("file:") and res["open"].endswith("/index.html")
    saved = json.loads((d / "deck.json").read_text(encoding="utf-8"))
    for sec in saved["sections"]:
        for card in sec["cards"]:
            assert card.get("format") == "question"
    assert saved["slug"] == sample["slug"] and saved["title"] == sample["title"]
    assert S.list_decks()["decks"][0]["slug"] == "sample-alphago"


def test_save_deck_accepts_json_string_and_fills_defaults(home, sample):
    del sample["created"], sample["profile_used"], sample["sections"][0]["cards"][0]["id"]
    res = S.save_deck(json.dumps(sample))
    assert res["ok"] is True, res
    saved = json.loads(Path(res["paths"]["deck_json"]).read_text(encoding="utf-8"))
    assert saved["profile_used"] == "default" and saved["created"]
    assert saved["sections"][0]["cards"][0]["id"] == "monte-carlo-tree-search-1"
    assert any("transcript" in w for w in res["warnings"])


def test_save_deck_returns_errors_and_saves_nothing(home, sample):
    sample["sections"][0]["cards"][1]["kind"] = "trivia"
    sample["sections"][1]["cards"][0]["q"] = ""
    res = S.save_deck(sample)
    assert res["ok"] is False and len(res["errors"]) == 2
    assert "sections[0].cards[1].kind" in res["errors"][0]
    assert not (home / "decks").exists()
    assert "expected the deck JSON object" in S.save_deck("{not json")["errors"][0]


def test_save_deck_loads_json_file_path(home, sample, tmp_path):
    path = tmp_path / "incoming.json"
    path.write_text(json.dumps(sample), encoding="utf-8")
    res = S.save_deck(str(path))
    assert res["ok"] is True, res
    assert json.loads(Path(res["paths"]["deck_json"]).read_text(encoding="utf-8"))["slug"] == sample["slug"]


def test_save_deck_without_render_module(home, sample, monkeypatch):
    real_import = builtins.__import__

    def fake_import(name, globals=None, locals=None, fromlist=(), level=0):
        if (level == 1 and fromlist and "render" in fromlist) or name.endswith("podcast_flashcards.render"):
            raise ImportError("render is not built yet")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.delitem(sys.modules, "podcast_flashcards.render", raising=False)
    monkeypatch.setattr(builtins, "__import__", fake_import)
    res = S.save_deck(sample)
    assert res["ok"] is True and "html" not in res["paths"] and "open" not in res
    assert any("web page skipped" in w for w in res["warnings"])
    assert Path(res["paths"]["anki"]).exists() and Path(res["paths"]["markdown"]).exists()


def test_profile_tools(home):
    assert S.get_profile()["level"] == "general"
    out = S.update_profile({"interests": ["economics"], "style": {"analogies": False}})
    assert out["interests"] == ["economics"] and out["style"]["analogies"] is False
    assert out["style"]["math"] == "when essential"
    assert S.get_profile() == out
    with pytest.raises(ValueError, match="cards_per_section"):
        S.update_profile({"cards_per_section": [9, 2]})


def test_prompt_mentions_the_workflow():
    text = S.make_flashcards("https://youtu.be/dQw4w9WgXcQ")
    assert "https://youtu.be/dQw4w9WgXcQ" in text
    order = [text.index(t) for t in ("fetch_video", "get_card_guidelines", "save_deck")]
    assert order == sorted(order)


def test_registered_tools_and_prompt():
    tools = {t.name: t for t in asyncio.run(S.mcp.list_tools())}
    assert set(tools) == {"fetch_video", "get_card_guidelines", "save_deck", "list_decks",
                          "get_profile", "update_profile", "refresh"}
    assert set(tools["fetch_video"].inputSchema["properties"]) == {
        "url", "max_chars_per_section", "transcript_text", "subtitle_path",
    }
    assert tools["fetch_video"].inputSchema["required"] == ["url"]
    assert "STEP 1" in tools["fetch_video"].description
    prompts = asyncio.run(S.mcp.list_prompts())
    assert [p.name for p in prompts] == ["make_flashcards"]
    assert [a.name for a in prompts[0].arguments] == ["url"]


def test_stdio_roundtrip(home):
    """Spawn the real server over stdio and talk MCP to it."""
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    env = dict(os.environ, PODCAST_FLASHCARDS_HOME=str(home),
               PYTHONPATH=str(ROOT / "src") + os.pathsep + os.environ.get("PYTHONPATH", ""))
    params = StdioServerParameters(command=sys.executable, args=["-m", "podcast_flashcards.server"], env=env)

    async def run():
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as session:
                init = await session.initialize()
                tools = await session.list_tools()
                prompts = await session.list_prompts()
                saved = await session.call_tool("save_deck", {"deck": json.loads(FIXTURE.read_text("utf-8"))})
                listed = await session.call_tool("list_decks", {})
                return init, tools, prompts, saved, listed

    init, tools, prompts, saved, listed = asyncio.run(asyncio.wait_for(run(), 60))
    assert init.serverInfo.name == "podcast-flashcards"
    assert "fetch_video" in (init.instructions or "")
    assert len(tools.tools) == 7 and [p.name for p in prompts.prompts] == ["make_flashcards"]
    assert not saved.isError
    body = json.loads(saved.content[0].text)
    assert body["ok"] is True and body["cards"] == 5
    assert "sample-alphago" in listed.content[0].text


def test_list_decks_on_an_empty_library_still_says_something(home):
    """An empty list would reach the agent as no content at all; say so instead."""
    res = S.list_decks()
    assert res["ok"] is True and res["decks"] == [] and "make flashcards" in res["hint"]
