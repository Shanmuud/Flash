"""MCP install text for the public /install/ page."""

from __future__ import annotations

import base64
import json
import re

_UNPUBLISHED = re.compile(r"^OWNER/", re.I)


def repo_is_unpublished(repo: str) -> bool:
    return bool(_UNPUBLISHED.match((repo or "").strip()))


def cursor_deeplink(mcp_json: dict) -> str:
    raw = json.dumps(mcp_json, separators=(",", ":")).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    return f"cursor://anysphere.cursor-deeplink/mcp/install?name=podcast-flashcards&config={b64}"


def mcp_snippets(repo: str, revision: str) -> dict[str, str]:
    git_from = f"git+https://github.com/{repo}.git@{revision}"
    claude = f"claude mcp add podcast-flashcards -- uvx --from {git_from} podcast-flashcards"
    codex = (
        f"[mcp_servers.podcast_flashcards]\n"
        f'command = "uvx"\n'
        f'args = ["--from", "{git_from}", "podcast-flashcards"]\n'
        "startup_timeout_sec = 60\n"
        "tool_timeout_sec = 180\n"
    )
    cursor_json = {
        "mcpServers": {
            "podcast-flashcards": {
                "command": "uvx",
                "args": ["--from", git_from, "podcast-flashcards"],
            }
        }
    }
    return {"claude": claude, "codex": codex, "cursor_json": json.dumps(cursor_json, indent=2)}