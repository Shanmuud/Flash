"""Open deck pages in the system browser when appropriate."""

from __future__ import annotations

import os
import sys
import webbrowser


ENV_NO_OPEN = "PODCAST_FLASHCARDS_NO_OPEN"
_CI_VARS = ("CI", "GITHUB_ACTIONS", "GITLAB_CI", "BUILD_NUMBER", "TF_BUILD")


def may_open_browser() -> bool:
    if os.environ.get(ENV_NO_OPEN) == "1":
        return False
    if any(os.environ.get(k) for k in _CI_VARS):
        return False
    if sys.platform.startswith("linux"):
        if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
            return False
    return True


def try_open_uri(uri: str) -> bool:
    if not may_open_browser():
        return False
    try:
        return bool(webbrowser.open(uri))
    except Exception:
        return False