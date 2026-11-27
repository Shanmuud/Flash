"""Install text for README, /install/, and plugin manifests."""

from __future__ import annotations

import base64
import json
import re

from . import __version__
from .site_config import GITHUB_REPO, PRODUCT_NAME, git_clone_url, git_clone_url_pinned

_UNPUBLISHED = re.compile(r"^OWNER/", re.I)


def repo_is_unpublished(repo: str) -> bool:
    return bool(_UNPUBLISHED.match((repo or "").strip()))


def cursor_deeplink(mcp_json: dict) -> str:
    raw = json.dumps(mcp_json, separators=(",", ":")).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    return f"cursor://anysphere.cursor-deeplink/mcp/install?name=flash&config={b64}"


def mcp_snippets(repo: str, revision: str) -> dict[str, str]:
    git_from = git_clone_url_pinned(repo, revision)
    git_plain = git_clone_url(repo)
    claude = f"claude mcp add flash -- uvx --from {git_from} podcast-flashcards"
    codex = (
        f"[mcp_servers.flash]\n"
        f'command = "uvx"\n'
        f'args = ["--from", "{git_from}", "podcast-flashcards"]\n'
        "startup_timeout_sec = 120\n"
        "tool_timeout_sec = 180\n"
    )
    cursor_json = {
        "mcpServers": {
            "flash": {
                "command": "uvx",
                "args": ["--from", git_from, "podcast-flashcards"],
            }
        }
    }
    claude_plugin = f"claude plugin marketplace add {repo}\nclaude plugin install flash@flash"
    codex_plugin = f"codex plugin marketplace add {repo}\ncodex plugin add flash@flash"
    npx_skills = f"npx skills add {repo}"
    return {
        "claude": claude,
        "codex": codex,
        "cursor_json": json.dumps(cursor_json, indent=2),
        "claude_plugin": claude_plugin,
        "codex_plugin": codex_plugin,
        "npx_skills": npx_skills,
        "uvx_from_git": f"uvx --from {git_plain} podcast-flashcards",
        "package_version": __version__,
    }