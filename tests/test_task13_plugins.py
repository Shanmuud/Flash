"""Plugin manifests, CLI subcommands, and install snippet consistency."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from podcast_flashcards import __version__
from podcast_flashcards import server as S
from podcast_flashcards.install_snippets import mcp_snippets
from podcast_flashcards.site_config import GITHUB_REPO, git_clone_url

ROOT = Path(__file__).resolve().parents[1]
GIT_FROM = git_clone_url(GITHUB_REPO)
MANIFEST_PATHS = [
    ROOT / "claude.mcp.json",
    ROOT / "codex.mcp.json",
    ROOT / ".claude-plugin" / "plugin.json",
    ROOT / ".claude-plugin" / "marketplace.json",
    ROOT / ".codex-plugin" / "plugin.json",
    ROOT / ".cursor-plugin" / "plugin.json",
]


def _load(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def _walk_strings(obj, out: list[str]) -> None:
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            _walk_strings(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _walk_strings(v, out)


@pytest.mark.parametrize("path", MANIFEST_PATHS, ids=lambda p: p.name)
def test_manifest_repo_and_version(path):
    data = _load(path)
    text = []
    _walk_strings(data, text)
    blob = " ".join(text)
    assert GITHUB_REPO in blob, f"{path}: missing repo {GITHUB_REPO}"
    assert GIT_FROM in blob or GITHUB_REPO in blob, f"{path}: missing git clone url"
    if "version" in json.dumps(data):
        assert __version__ in blob, f"{path}: version must match pyproject ({__version__})"


def test_mcp_uvx_args_match_repo():
    for path in (ROOT / "claude.mcp.json", ROOT / "codex.mcp.json"):
        data = _load(path)
        srv = next(iter(data["mcpServers"].values()))
        assert srv["command"] == "uvx"
        assert GIT_FROM in srv["args"]
        assert srv["args"][-1] == "podcast-flashcards"


def test_codex_mcp_timeouts():
    srv = _load(ROOT / "codex.mcp.json")["mcpServers"]["flash"]
    assert srv["startup_timeout_sec"] == 120
    assert srv["tool_timeout_sec"] == 180


def test_install_snippets_exposes_plugin_paths():
    sn = mcp_snippets(GITHUB_REPO, "main")
    for key in ("claude_plugin", "codex_plugin", "npx_skills", "claude", "codex", "cursor_json"):
        assert key in sn and sn[key].strip()


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PODCAST_FLASHCARDS_HOME", str(tmp_path))
    return tmp_path


def test_cli_guidelines_json(home, capsys):
    from podcast_flashcards.cli import main as cli_main

    assert cli_main(["guidelines"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and "guidelines" in out
    assert "schema" in out["guidelines"].lower() or "deck" in out["guidelines"].lower()


def test_cli_decks_json(home, capsys):
    from podcast_flashcards.cli import main as cli_main

    assert cli_main(["decks"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["decks"] == []


def test_cli_save_fixture(home, capsys):
    from podcast_flashcards.cli import main as cli_main

    deck = ROOT / "fixtures" / "sample_deck.json"
    assert cli_main(["save", str(deck)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["slug"] == json.loads(deck.read_text(encoding="utf-8"))["slug"]


def test_cli_fetch_json(home, monkeypatch, capsys):
    from podcast_flashcards import transcript as T
    from podcast_flashcards.cli import main as cli_main

    vtt = "WEBVTT\n\n00:00:01.000 --> 00:00:04.000\nHello.\n"
    info = {
        "id": "abcdefghijk",
        "title": "CLI test",
        "channel": "Ch",
        "duration": 120,
        "subtitles": {"en": [{"ext": "vtt", "url": "x"}]},
        "chapters": None,
    }

    monkeypatch.setattr(
        T,
        "fetch",
        lambda url, max_chars=12000, langs=("en",): T.build_result(info, vtt, url, max_chars, {"lang": "en", "auto": False, "url": "x"}),
    )
    assert cli_main(["fetch", "https://www.youtube.com/watch?v=abcdefghijk"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["slug"]


def test_main_still_runs_mcp_without_subcommand(monkeypatch):
    """No-args path still reaches mcp.run (smoke)."""
    import podcast_flashcards.server as srv

    calls = []
    monkeypatch.setattr(srv.mcp, "run", lambda: calls.append(1))
    srv.main([])
    assert calls == [1]

def test_unknown_command_errors_instead_of_starting_server(capsys):
    import pytest
    from podcast_flashcards.server import main

    with pytest.raises(SystemExit) as e:
        main(["fecth", "https://youtu.be/x"])
    assert e.value.code == 2
    assert "unknown command" in capsys.readouterr().err


def test_cli_json_survives_non_cp1252_characters(monkeypatch):
    import io as _io
    import sys as _sys
    from podcast_flashcards import cli

    raw = _io.BytesIO()
    cp1252_console = _io.TextIOWrapper(raw, encoding="cp1252")  # what Windows gives a piped process
    monkeypatch.setattr(_sys, "stdout", cp1252_console)
    cli._print_json({"title": "♪ Never gonna ♪ — Д.Ильин"})
    out = raw.getvalue().decode("utf-8")
    assert "♪ Never gonna ♪" in out and "Д" in out


def test_fetch_error_hint_appears_once(monkeypatch):
    import pytest
    from podcast_flashcards import server, transcript as tmod

    def boom(*a, **k):
        raise tmod.TranscriptError(f"yt-dlp failed: HTTP Error 429. {tmod.FETCH_FALLBACK_HINT}")

    monkeypatch.setattr(tmod, "fetch", boom)
    with pytest.raises(tmod.TranscriptError) as e:
        server._fetch_video_impl("https://youtu.be/dQw4w9WgXcQ") if hasattr(server, "_fetch_video_impl") else server.fetch_video("https://youtu.be/dQw4w9WgXcQ")
    assert str(e.value).count(tmod.FETCH_FALLBACK_HINT) == 1


def test_every_cli_subcommand_is_reachable_from_the_entry_point(monkeypatch):
    """Regression: 'open' existed in cli.py but the entry point rejected it as unknown."""
    from podcast_flashcards import cli, server

    seen = []
    monkeypatch.setattr(cli, "main", lambda argv: seen.append(argv[0]) or 0)
    names = list(cli.build_parser()._subparsers._group_actions[0].choices)
    for name in names:
        try:
            server.main([name])
        except SystemExit as e:
            assert e.code == 0, name
    assert sorted(seen) == sorted(names)
