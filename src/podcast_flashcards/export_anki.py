"""deck.json -> Anki package (.apkg) with genanki.

- Ids are stable: the deck id is derived from the slug, so re-importing an updated
  deck updates it in place; note GUIDs come from (slug, card id), so edited cards
  update instead of duplicating. The note type (model) id is derived from a fixed
  name, so every deck shares one "Podcast flashcards" note type instead of adding
  a new note type to the user's collection per video.
- Card Markdown is converted to HTML; LaTeX uses MathJax delimiters \\( \\) and
  \\[ \\], which Anki renders natively.
- Tags: the section's slug plus the card's own tags.
"""

from __future__ import annotations

import hashlib
import html
import re
from pathlib import Path

import genanki

from .figures import figure_html
from .images import image_html
from .deck import FORMAT_LABELS, KIND_LABELS, card_format, fmt_ts, lens, slugify, timestamp_url

MODEL_NAME = "Podcast flashcards (v1)"

CSS = """\
.card { font-family: -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
        font-size: 19px; line-height: 1.5; text-align: left; color: #1d1d1b;
        background: #fcfcfb; max-width: 680px; margin: 0 auto; padding: 8px 4px; }
.nightMode.card, .night_mode .card { color: #ecebe6; background: #1c1c1a; }
.q { font-weight: 600; }
.a { margin-top: 4px; }
.format-label { font-size: 12px; letter-spacing: 0.04em; text-transform: uppercase; color: #7a7974; margin-bottom: 6px; }
.meta { margin-top: 18px; font-size: 13px; color: #7a7974; }
.meta a { color: inherit; }
hr#answer { border: 0; border-top: 1px solid #c3c2b7; margin: 14px 0; }
code { font-size: 0.9em; background: rgba(127,127,127,0.15); padding: 0 3px; border-radius: 3px; }
pre { white-space: pre-wrap; background: rgba(127,127,127,0.12); padding: 8px; border-radius: 6px; }
ul, ol { padding-left: 1.3em; margin: 4px 0; }
p { margin: 0 0 8px; }
"""

FRONT = '<div class="q">{{Question}}</div>'
BACK = ('{{FrontSide}}<hr id="answer"><div class="a">{{Answer}}</div>'
        '<div class="meta">{{Section}}{{#Source}} · {{Source}}{{/Source}}</div>')


def stable_id(text: str) -> int:
    """A deterministic id in genanki's recommended range [2^30, 2^31)."""
    h = int(hashlib.sha1(text.encode("utf-8"), usedforsecurity=False).hexdigest()[:12], 16)
    return (1 << 30) + h % (1 << 30)


def make_model() -> genanki.Model:
    return genanki.Model(
        stable_id("podcast-flashcards:model:" + MODEL_NAME),
        MODEL_NAME,
        fields=[{"name": "Question"}, {"name": "Answer"}, {"name": "Section"},
                {"name": "Source"}, {"name": "Kind"}, {"name": "CardId"}],
        templates=[{"name": "Card 1", "qfmt": FRONT, "afmt": BACK}],
        css=CSS,
        sort_field_index=0,
    )


# ------------------------------------------------------ Markdown -> HTML (small)
_DISPLAY_MATH = re.compile(r"\$\$(.+?)\$\$", re.DOTALL)
# $...$ with no space just inside the dollars and no digit right after the closing
# one, so prices like "$5 and $10" stay as text.
_INLINE_MATH = re.compile(r"(?<![\\$])\$(?=[^\s$])(.+?)(?<=[^\s\\$])\$(?![\d$])")
_LIST_ITEM = re.compile(r"^\s*(\d+[.)]|[-*+])\s+(.*)$")


def _inline(text: str) -> str:
    """Escape HTML, then apply `code`, [links](url), **bold**, *italic*."""
    codes: list[str] = []

    def keep_code(m):
        codes.append(f"<code>{html.escape(m.group(1))}</code>")
        return f"\x01{len(codes) - 1}\x01"

    text = re.sub(r"`([^`]+)`", keep_code, text)
    text = html.escape(text, quote=False)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)",
                  lambda m: f'<a href="{m.group(2).replace(chr(34), "&quot;")}">{m.group(1)}</a>', text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"__(.+?)__", r"<b>\1</b>", text)
    text = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", text)
    text = re.sub(r"(?<![\w_])_(?!\s)(.+?)(?<!\s)_(?![\w_])", r"<i>\1</i>", text)
    return re.sub(r"\x01(\d+)\x01", lambda m: codes[int(m.group(1))], text)


def markdown_to_html(md: str) -> str:
    """Enough Markdown for flashcards: paragraphs, line breaks, lists, code,
    bold/italic, links, and LaTeX ($...$ -> \\(...\\), $$...$$ -> \\[...\\])."""
    maths: list[str] = []

    def keep(m, display):
        body = html.escape(m.group(1).strip(), quote=False)
        maths.append(f"\\[{body}\\]" if display else f"\\({body}\\)")
        return f"\x02{len(maths) - 1}\x02"

    md = _DISPLAY_MATH.sub(lambda m: keep(m, True), md or "")
    md = _INLINE_MATH.sub(lambda m: keep(m, False), md)

    out: list[str] = []
    # fenced code blocks first
    parts = re.split(r"^```[^\n]*\n(.*?)^```\s*$", md, flags=re.DOTALL | re.MULTILINE)
    for k, part in enumerate(parts):
        if k % 2 == 1:
            out.append(f"<pre><code>{html.escape(part.rstrip())}</code></pre>")
            continue
        for block in re.split(r"\n\s*\n", part.strip("\n")):
            lines = [ln for ln in block.splitlines() if ln.strip()]
            if not lines:
                continue
            if _LIST_ITEM.match(lines[0]):
                items: list[str] = []
                ordered = lines[0].strip()[0].isdigit()
                for ln in lines:
                    m = _LIST_ITEM.match(ln)
                    if m:
                        items.append(m.group(2).strip())
                    else:
                        items[-1] += " " + ln.strip()
                tag = "ol" if ordered else "ul"
                out.append(f"<{tag}>" + "".join(f"<li>{_inline(i)}</li>" for i in items) + f"</{tag}>")
            elif re.match(r"^#{1,6}\s", lines[0]) and len(lines) == 1:
                out.append(f"<p><b>{_inline(lines[0].lstrip('#').strip())}</b></p>")
            else:
                out.append("<p>" + "<br>".join(_inline(ln.strip()) for ln in lines) + "</p>")
    result = "".join(out)
    if len(out) == 1 and result.startswith("<p>") and result.endswith("</p>"):
        result = result[3:-4]  # a single paragraph needs no wrapper
    return re.sub(r"\x02(\d+)\x02", lambda m: maths[int(m.group(1))], result)


# ----------------------------------------------------------------- export
def build_package(deck: dict, out_dir: Path | None = None) -> genanki.Package:
    slug = deck["slug"]
    model = make_model()
    adeck = genanki.Deck(stable_id("podcast-flashcards:deck:" + slug),
                         f"Podcast flashcards::{deck['title']}")
    video_url = (deck.get("video") or {}).get("url", "")
    media: list[str] = []
    base = Path(out_dir) if out_dir else None
    for sec in deck["sections"]:
        sec_tag = slugify(sec["title"], max_len=40)
        for card in sec["cards"]:
            t = card.get("t_s")
            t = sec.get("start_s", 0) if t is None else t
            source = (f'<a href="{html.escape(timestamp_url(video_url, t))}">▶ {fmt_ts(t)}</a>'
                      if video_url else "")
            tags = [sec_tag] + [slugify(x, max_len=40) for x in card.get("tags") or []]
            back = markdown_to_html(card["a"]) + figure_html(card.get("figure"))
            img = card.get("image")
            if isinstance(img, dict) and img.get("local") and base is not None:
                path = base / str(img["local"])
                if path.is_file():
                    media.append(str(path))
                    back += image_html({**img, "local": path.name})
                else:
                    back += image_html(img)
            else:
                back += image_html(img)
            fmt_label = FORMAT_LABELS.get(card_format(card), "")
            front = markdown_to_html(card["q"])
            if fmt_label:
                front = f'<div class="format-label">{html.escape(fmt_label)}</div>' + front
            note = genanki.Note(
                model=model,
                fields=[front + (f'<p class="cue"><i>{html.escape(card["cue"])}</i></p>' if card.get("cue") else ""),
                        back,
                        html.escape(sec["title"]), source, KIND_LABELS.get(lens(card.get("kind") or ""), card["kind"]), card["id"]],
                tags=list(dict.fromkeys(tags)),
                guid=genanki.guid_for(slug, card["id"]),
            )
            adeck.add_note(note)
    pkg = genanki.Package(adeck)
    pkg.media_files = list(dict.fromkeys(media))
    return pkg


def export_anki(deck: dict, out_path: str | Path) -> Path:
    """Write the deck as an .apkg file and return its path."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    build_package(deck, out_dir=out.parent).write_to_file(str(out))
    return out
