"""deck.json -> a readable Markdown file (flashcards.md).

Answers are blockquoted under each question, so the file reads well on GitHub and
in Obsidian, and the LaTeX ($...$) is left as-is for renderers that support it.
"""

from __future__ import annotations

from pathlib import Path

from .deck import count_cards, fmt_ts, timestamp_url


def _quote(text: str) -> str:
    return "\n".join("> " + ln if ln.strip() else ">" for ln in text.strip().splitlines())


def deck_to_markdown(deck: dict) -> str:
    video = deck.get("video") or {}
    url = video.get("url", "")
    n = count_cards(deck)
    meta = [f"{n} cards"]
    if video.get("channel"):
        meta.append(video["channel"])
    if deck.get("created"):
        meta.append(deck["created"])
    lines = [f"# {deck['title']}", "", " · ".join(meta), ""]
    if url:
        lines += [f"Video: <{url}>", ""]

    num = 0
    for sec in deck["sections"]:
        head = f"## {sec['title']}"
        if url:
            head += f" [▶ {fmt_ts(sec.get('start_s', 0))}]({timestamp_url(url, sec.get('start_s', 0))})"
        lines += [head, ""]
        for card in sec["cards"]:
            num += 1
            q = card["q"].strip()
            first, *rest = q.splitlines()
            lines.append(f"**{num}.** {first}")
            lines += rest
            lines.append("")
            lines.append(_quote(card["a"]))
            extra = [f"`{card['kind']}`"]
            if card.get("t_s") is not None and url:
                extra.append(f"[▶ {fmt_ts(card['t_s'])}]({timestamp_url(url, card['t_s'])})")
            if card.get("tags"):
                extra.append(" ".join(f"#{t}" for t in card["tags"]))
            lines += [">", "> " + " · ".join(extra), ""]
    return "\n".join(lines).rstrip() + "\n"


def export_md(deck: dict, out_path: str | Path) -> Path:
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(deck_to_markdown(deck), encoding="utf-8")
    return out
