"""Heuristic: is this YouTube video worth a flashcard deck?"""

from __future__ import annotations

import re
from typing import Any

_SKIP_CATEGORY = frozenset({"gaming", "music"})
_SKIP_KEYWORDS = re.compile(
    r"(?i)\b(comedy[- ]sketch|vlog|reaction|prank|unboxing|let'?s play|full gameplay|"
    r"walkthrough|asmr|compilation|gameplay)\b",
)
_GOOD_CATEGORY = re.compile(r"(?i)(education|science\s*&\s*technology|howto)")
_GOOD_KEYWORDS = re.compile(r"(?i)\b(podcast|lecture|talk|seminar|course|tutorial|explainer)\b")
_DOUBTFUL_CATEGORY = re.compile(r"(?i)(entertainment|people\s*&\s*blogs)")
_EXPLAIN_TITLE = re.compile(r"(?i)\b(explained|lecture|podcast|talk|how\s+(it|to)|course|tutorial)\b")


def words_per_minute_from_sections(sections: list[dict], duration_s: int) -> float:
    text = " ".join(str(s.get("transcript") or "") for s in sections)
    words = len(text.split())
    if duration_s <= 0:
        return float(words)
    return words / max(duration_s / 60.0, 1 / 60.0)


def words_per_minute(segments: list[Any], duration_s: int) -> float:
    if duration_s <= 0:
        return 0.0
    text = " ".join(getattr(s, "text", "") if not isinstance(s, dict) else s.get("text", "")
                    for s in segments)
    words = len(text.split())
    return words / max(duration_s / 60.0, 1 / 60.0)


def _category_label(categories: list[str] | None) -> str:
    if not categories:
        return ""
    return ", ".join(str(c) for c in categories[:3])


def assess_fit(info: dict, *, wpm: float, caption_lang: str = "en") -> dict[str, Any]:
    """Return {verdict, reasons, category} for fetch_video / deck.fit."""
    categories = [str(c) for c in (info.get("categories") or []) if c]
    tags = [str(t) for t in (info.get("tags") or []) if t]
    title = str(info.get("title") or "")
    desc = str(info.get("description") or "")[:500]
    blob = " ".join([title, desc, " ".join(categories), " ".join(tags[:20])])
    cat_lower = {c.lower() for c in categories}
    reasons: list[str] = []
    primary = _category_label(categories) or "Uncategorized"

    if any(c in _SKIP_CATEGORY for c in cat_lower) or _SKIP_KEYWORDS.search(blob):
        if "gaming" in cat_lower:
            reasons.append("YouTube categorises this as Gaming.")
        elif "music" in cat_lower:
            reasons.append("YouTube categorises this as Music.")
        else:
            reasons.append("The title or tags look like gameplay, vlog, reaction, or similar low-idea content.")
        return {"verdict": "skip", "reasons": reasons, "category": primary,
                "caption_lang": caption_lang, "words_per_minute": round(wpm, 1)}

    if _GOOD_CATEGORY.search(blob) or _GOOD_KEYWORDS.search(blob) or _EXPLAIN_TITLE.search(title):
        if wpm < 60:
            reasons.append(f"Caption density is low (~{wpm:.0f} words/min); still treating as idea-dense from category.")
        else:
            reasons.append("Category and metadata look like a talk, lesson, or explainer.")
        return {"verdict": "good", "reasons": reasons, "category": primary,
                "caption_lang": caption_lang, "words_per_minute": round(wpm, 1)}

    if _DOUBTFUL_CATEGORY.search(blob) or wpm < 60:
        if _DOUBTFUL_CATEGORY.search(blob):
            reasons.append("YouTube lists Entertainment or People & Blogs — keep only clear ideas.")
        if wpm < 60:
            reasons.append(f"Captions are sparse (~{wpm:.0f} words/min); a small deck or zero cards is fine.")
        if not reasons:
            reasons.append("No strong education signals; use judgment.")
        return {"verdict": "doubtful", "reasons": reasons, "category": primary,
                "caption_lang": caption_lang, "words_per_minute": round(wpm, 1)}

    reasons.append("Defaulting to a standard explainer-style pass.")
    return {"verdict": "good", "reasons": reasons, "category": primary,
            "caption_lang": caption_lang, "words_per_minute": round(wpm, 1)}