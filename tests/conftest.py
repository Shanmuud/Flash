import os

import pytest

from podcast_flashcards.browser_open import ENV_NO_OPEN


@pytest.fixture(autouse=True)
def _no_browser_open(monkeypatch):
    """Tests must never launch a real browser."""
    monkeypatch.setenv(ENV_NO_OPEN, "1")