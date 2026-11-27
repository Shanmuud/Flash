"""The user's profile: who the cards are written for.

Stored at <home>/profile.json, where <home> is $PODCAST_FLASHCARDS_HOME or
~/.podcast-flashcards. The file only needs the keys the user changed; the rest
come from DEFAULT_PROFILE.
"""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any

ENV_HOME = "PODCAST_FLASHCARDS_HOME"
ENV_COOKIES_BROWSER = "PODCAST_FLASHCARDS_COOKIES_BROWSER"
ENV_COOKIES_FILE = "PODCAST_FLASHCARDS_COOKIES_FILE"

DEFAULT_PROFILE: dict[str, Any] = {
    "name": "default",
    "level": "general",
    "background": "curious adult listener; no specialist field assumed",
    "interests": [],
    "cards_per_section": [2, 5],
    "style": {"analogies": True, "include_numbers": True, "math": "when essential"},
    "avoid": ["trivia about guests", "sponsor reads"],
    "language": "en",
    "auto_open": True,
}

MATH_LEVELS = ("none", "when essential", "full")


def home_dir(home: str | os.PathLike | None = None) -> Path:
    """The library directory. `home` overrides the env var and the default."""
    if home is not None:
        return Path(home)
    env = os.environ.get(ENV_HOME)
    return Path(env) if env else Path.home() / ".podcast-flashcards"


def profile_path(home: str | os.PathLike | None = None) -> Path:
    return home_dir(home) / "profile.json"


def deep_merge(base: dict, patch: dict) -> dict:
    """Return base updated with patch. Nested dicts merge; lists and scalars are
    replaced; a None value removes the key (so it falls back to the default)."""
    out = copy.deepcopy(base)
    for key, value in patch.items():
        if value is None:
            out.pop(key, None)
        elif isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def _is_str_list(x: Any) -> bool:
    return isinstance(x, list) and all(isinstance(i, str) for i in x)


def validate_profile(profile: dict) -> list[str]:
    """Human-readable problems with a (merged) profile; empty if it's fine."""
    errors: list[str] = []
    if not isinstance(profile, dict):
        return ["profile must be a JSON object"]
    for key in ("name", "level", "background", "language", "cookies_from_browser"):
        if key in profile and profile[key] is not None and not isinstance(profile[key], str):
            errors.append(f"{key}: must be a string")
    for key in ("interests", "avoid"):
        if key in profile and not _is_str_list(profile[key]):
            errors.append(f"{key}: must be a list of strings")
    cps = profile.get("cards_per_section")
    if cps is not None:
        ok = (isinstance(cps, list) and len(cps) == 2
              and all(isinstance(n, int) and not isinstance(n, bool) for n in cps))
        if not ok:
            errors.append("cards_per_section: must be [min, max], two integers, e.g. [3, 6]")
        elif not (1 <= cps[0] <= cps[1] <= 20):
            errors.append("cards_per_section: need 1 <= min <= max <= 20")
    style = profile.get("style")
    if style is not None:
        if not isinstance(style, dict):
            errors.append("style: must be an object")
        else:
            for key in ("analogies", "include_numbers"):
                if key in style and not isinstance(style[key], bool):
                    errors.append(f"style.{key}: must be true or false")
            if "math" in style and style["math"] not in MATH_LEVELS:
                errors.append(f"style.math: must be one of {', '.join(repr(m) for m in MATH_LEVELS)}")
    if "auto_open" in profile and not isinstance(profile["auto_open"], bool):
        errors.append("auto_open: must be true or false")
    return errors


def _read_stored(home=None) -> dict:
    path = profile_path(home)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def load_profile(home: str | os.PathLike | None = None) -> dict:
    """The active profile: defaults merged with <home>/profile.json (if any)."""
    return deep_merge(DEFAULT_PROFILE, _read_stored(home))


def cookies_from_browser_name(home: str | os.PathLike | None = None) -> str:
    """Browser name for yt-dlp cookiesfrombrowser (env overrides profile)."""
    if cookies_file_path(home):
        return ""
    env = os.environ.get(ENV_COOKIES_BROWSER, "").strip()
    if env:
        return env
    val = load_profile(home).get("cookies_from_browser")
    return str(val).strip() if val else ""


def cookies_file_path(home: str | os.PathLike | None = None) -> str:
    """Netscape cookies.txt for yt-dlp (env overrides profile)."""
    env = os.environ.get(ENV_COOKIES_FILE, "").strip()
    if env:
        return env
    val = load_profile(home).get("cookies_file")
    return str(val).strip() if val else ""


def save_profile(profile: dict, home: str | os.PathLike | None = None) -> Path:
    errors = validate_profile(profile)
    if errors:
        raise ValueError("invalid profile: " + "; ".join(errors))
    path = profile_path(home)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(profile, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def update_profile(patch: dict, home: str | os.PathLike | None = None) -> dict:
    """Merge `patch` into the stored profile, validate, save, and return the
    full active profile. A None value resets that key to its default.
    Raises ValueError (nothing saved) if the result is invalid."""
    if not isinstance(patch, dict):
        raise ValueError("invalid profile: patch must be a JSON object")
    stored = deep_merge(_read_stored(home), patch)
    full = deep_merge(DEFAULT_PROFILE, stored)
    errors = validate_profile(full)
    if errors:
        raise ValueError("invalid profile: " + "; ".join(errors))
    save_profile(stored, home)
    return full
