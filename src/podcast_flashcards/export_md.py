"""deck.json -> a readable Markdown file (flashcards.md).

Answers are blockquoted under each question, so the file reads well on GitHub and
in Obsidian, and the LaTeX ($...$) is left as-is for renderers that support it.
"""

from __future__ import annotations

from pathlib import Path

from .deck import FORMAT_LABELS, KIND_LABELS, card_format, count_cards, fmt_ts, lens, timestamp_url
from .images import credit_line, image_src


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
    for item in deck.get("further_reading") or []:
        if isinstance(item, dict) and item.get("title") and item.get("url"):
            lines.append(f"- [{item['title']}]({item['url']})")
    if deck.get("further_reading"):
        lines.append("")

    sm = deck.get("summary")
    if isinstance(sm, dict) and str(sm.get("overview") or "").strip():
        lines += ["## The talk in brief", "", sm["overview"].strip(), ""]
        for part in sm.get("parts") or []:
            if not isinstance(part, dict) or not str(part.get("text") or "").strip():
                continue
            head = f"### {str(part.get('title') or '').strip()}"
            t = part.get("t_s")
            if url and isinstance(t, (int, float)) and not isinstance(t, bool):
                head += f" [▶ {fmt_ts(t)}]({timestamp_url(url, t)})"
            lines += [head, "", part["text"].strip(), ""]

    num = 0
    for sec in deck["sections"]:
        head = f"## {sec['title']}"
        if url:
            head += f" [▶ {fmt_ts(sec.get('start_s', 0))}]({timestamp_url(url, sec.get('start_s', 0))})"
        lines += [head, ""]
        notes = sec.get("notes")
        if isinstance(notes, list) and notes:
            lines += ["### Notes", ""]
            for note in notes:
                if isinstance(note, str) and note.strip():
                    lines.append(f"- {note.strip()}")
            lines.append("")
        for card in sec["cards"]:
            num += 1
            fmt_label = FORMAT_LABELS.get(card_format(card), "")
            q = card["q"].strip()
            first, *rest = q.splitlines()
            head = f"**{num}.**"
            if fmt_label:
                head += f" *{fmt_label}*"
            lines.append(f"{head} {first}")
            lines += rest
            if card.get("cue"):
                lines += ["", f"*{card['cue'].strip()}*"]
            lines.append("")
            lines.append(_quote(card["a"]))
            if card.get("figure"):
                lines += [">", f"> *Diagram: {card['figure'].get('caption', '')}*"]
            img = card.get("image")
            if isinstance(img, dict) and img.get("alt"):
                lines += [">", f"> ![{img['alt']}]({image_src(img)})"]
                cap = credit_line(img)
                if cap:
                    lines.append(f"> *{cap}*")
                if img.get("source_page"):
                    lines.append(f"> Source: <{img['source_page']}>")
            extra = [KIND_LABELS.get(lens(card.get("kind") or ""), card.get("kind") or "")]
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
