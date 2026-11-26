"""Card illustrations: the agent describes a diagram as data, this draws it as inline SVG.

Data, not markup, so any model can write one, nothing unsafe reaches the page, and every
deck's drawings match. Drawn 360 units wide so labels stay readable on a phone. Elements
carry `data-step` so the page can reveal a diagram one move at a time.
"""

from __future__ import annotations

import html
import textwrap
from typing import Any, List

TYPES = ("flow", "sequence", "split", "compare", "hub")
W = 360
INK, MUTED, LINE, ACC, FILL = "#1b2430", "#5d6672", "#b9c0c8", "#1f5f8b", "#eef3f6"
SHADES = ("#1f5f8b", "#d98e32", "#5f8f6b", "#8a6a9c", "#9aa3ad", "#b65c4e")
FONT = 'font-family="Georgia, serif"'


def _str(v: Any, limit: int) -> bool:
    return isinstance(v, str) and 0 < len(v.strip()) <= limit


def validate_figure(f: Any) -> List[str]:
    """Problems with a card's `figure`; empty if it can be drawn."""
    if not isinstance(f, dict) or f.get("type") not in TYPES:
        return [f"type must be one of {' | '.join(TYPES)}"]
    t, e = f["type"], []
    if not _str(f.get("caption"), 160):
        e.append("caption: required, at most 160 characters")
    if t == "flow":
        s = f.get("steps")
        if not isinstance(s, list) or not 2 <= len(s) <= 7 or not all(_str(x, 90) for x in s):
            e.append("steps: 2-7 strings of at most 90 characters")
    elif t == "sequence":
        a, m = f.get("actors"), f.get("messages")
        if not isinstance(a, list) or not 2 <= len(a) <= 5 or not all(_str(x, 24) for x in a) or len(set(a)) != len(a):
            return e + ["actors: 2-5 different names of at most 24 characters"]
        if not isinstance(m, list) or not 1 <= len(m) <= 9:
            return e + ["messages: 1-9 items"]
        for x in m:
            if (not isinstance(x, list) or len(x) != 3 or x[0] not in a or x[1] not in a or x[0] == x[1]
                    or not _str(x[2], 60)):
                e.append("messages: each is [from actor, to another actor, label of at most 60 characters]")
                break
    elif t == "split":
        p = f.get("parts")
        if (not isinstance(p, list) or not 2 <= len(p) <= 6 or not all(
                isinstance(x, list) and len(x) == 2 and _str(x[0], 48) and isinstance(x[1], (int, float))
                and not isinstance(x[1], bool) and 0 < x[1] < 1e12 for x in p)):
            e.append("parts: 2-6 items of [label, positive number]")
        if not isinstance(f.get("unit", ""), str) or len(f.get("unit", "")) > 8:
            e.append("unit: a short string")
    elif t == "compare":
        c = f.get("columns")
        if (not isinstance(c, list) or len(c) != 2 or not all(
                isinstance(x, dict) and _str(x.get("title"), 30) and isinstance(x.get("items"), list)
                and 1 <= len(x["items"]) <= 5 and all(_str(i, 70) for i in x["items"]) for x in c)):
            e.append("columns: exactly 2 of {title, items: 1-5 strings of at most 70 characters}")
    elif t == "hub":
        n = f.get("n")
        if not isinstance(n, int) or isinstance(n, bool) or not 3 <= n <= 10:
            e.append("n: 3-10")
        if not _str(f.get("hub"), 10):
            e.append("hub: the hub's name, at most 10 characters")
    return e


def _text(x: float, y: float, lines: List[str], size=13, fill=INK, anchor="middle", weight="") -> str:
    w = f' font-weight="{weight}"' if weight else ""
    return "".join(f'<text x="{x:.1f}" y="{y + i * (size + 3):.1f}" font-size="{size}" fill="{fill}" '
                   f'text-anchor="{anchor}" {FONT}{w}>{html.escape(l)}</text>' for i, l in enumerate(lines))


def _wrap(s: str, n: int) -> List[str]:
    return textwrap.wrap(s.strip(), n) or [""]


def _arrow(x1, y1, x2, y2) -> str:
    if x1 == x2:
        head = f"{x2 - 4},{y2 - 7} {x2 + 4},{y2 - 7} {x2},{y2}"
    else:
        d = 1 if x2 > x1 else -1
        head = f"{x2 - 7 * d},{y2 - 4} {x2 - 7 * d},{y2 + 4} {x2},{y2}"
    return (f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{ACC}" stroke-width="1.5"/>'
            f'<polygon points="{head}" fill="{ACC}"/>')


def _step(i: int, body: str) -> str:
    return f'<g data-step="{i}">{body}</g>'


def _flow(f):
    y, out = 2, []
    for i, s in enumerate(f["steps"]):
        lines = _wrap(s, 42)
        h = 18 + 17 * len(lines)
        g = _arrow(W / 2, y - 20, W / 2, y - 1) if i else ""
        g += f'<rect x="20" y="{y}" width="{W - 40}" height="{h}" rx="4" fill="{FILL}" stroke="{LINE}"/>'
        out.append(_step(i, g + _text(W / 2, y + 22, lines, 14)))
        y += h + 21
    return "".join(out), y - 18


def _sequence(f):
    a = f["actors"]
    col = W / len(a)
    xs = {n: round(col * (i + .5), 1) for i, n in enumerate(a)}
    names = [_wrap(n, max(7, int(col / 7))) for n in a]
    top = 14 * max(map(len, names)) + 14
    body, y = "", top + 8
    for i, (s, t, label) in enumerate(f["messages"]):
        x1, x2 = xs[s], xs[t]
        span = max(abs(x2 - x1), 150)
        lines = _wrap(label, int(span / 6.3))
        y += 15 * len(lines) + 8
        half = max(len(l) for l in lines) * 3.2
        mid = min(max((x1 + x2) / 2, half + 2), W - half - 2)
        ty = y - 15 * (len(lines) - 1) - 6
        bg = f'<rect x="{mid - half - 2:.1f}" y="{ty - 11}" width="{2 * half + 4:.1f}" height="{15 * len(lines)}" fill="#fff"/>'
        body += _step(i, bg + _text(mid, ty, lines, 12) + _arrow(x1, y, x2, y))
        y += 10
    h = y + 10
    head = "".join(f'<line x1="{xs[n]}" y1="{top}" x2="{xs[n]}" y2="{h}" stroke="{LINE}" stroke-dasharray="2 4"/>'
                   + _text(xs[n], 13, lines, 12, INK, weight="bold") for n, lines in zip(a, names))
    return head + body, h


def _split(f):
    total = sum(p[1] for p in f["parts"])
    unit, x, bar, rows, y = f.get("unit", ""), 0.0, "", "", 62
    for i, (label, v) in enumerate(f["parts"]):
        w, c = W * v / total, SHADES[i % len(SHADES)]
        row = f'<rect x="{x:.1f}" y="4" width="{max(w - 1.5, 1):.1f}" height="34" fill="{c}"/>'
        row += f'<rect x="0" y="{y - 10}" width="11" height="11" fill="{c}"/>' + _text(20, y, [label], 14, anchor="start")
        row += _text(W, y, [f"{v:g}{unit}"], 14, anchor="end", weight="bold")
        bar += _step(i, row)
        x += w
        y += 24
    return bar, y - 10


def _compare(f):
    cw, out, hs = (W - 16) / 2, "", []
    for i, c in enumerate(f["columns"]):
        x0, y = i * (cw + 16), 40
        g = _text(x0, 16, _wrap(c["title"], 22)[:1], 14, ACC, "start", "bold")
        g += f'<line x1="{x0}" y1="24" x2="{x0 + cw}" y2="24" stroke="{ACC}" stroke-width="1.5"/>'
        for it in c["items"]:
            lines = _wrap(it, 23)
            g += _text(x0, y + 5, lines, 13, anchor="start")
            y += 16 * len(lines) + 12
        out += _step(i, g)
        hs.append(y)
    return out, max(hs)


def _hub(f):
    import math
    n, out = f["n"], ""
    for side, cx in ((0, 85), (1, 275)):
        pts = [(cx + 66 * math.cos(2 * math.pi * k / n - math.pi / 2), 80 + 66 * math.sin(2 * math.pi * k / n - math.pi / 2)) for k in range(n)]
        g = ""
        if side == 0:
            for i in range(n):
                for j in range(i + 1, n):
                    g += f'<line x1="{pts[i][0]:.1f}" y1="{pts[i][1]:.1f}" x2="{pts[j][0]:.1f}" y2="{pts[j][1]:.1f}" stroke="{LINE}"/>'
            cap = f"{n * (n - 1) // 2} links"
        else:
            for x, y in pts:
                g += f'<line x1="{cx}" y1="80" x2="{x:.1f}" y2="{y:.1f}" stroke="{ACC}" stroke-width="1.5"/>'
            g += f'<circle cx="{cx}" cy="80" r="24" fill="{ACC}"/>' + _text(cx, 84, [f["hub"]], 11, "#fff", weight="bold")
            cap = f"{n} links"
        g += "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="6" fill="{INK}"/>' for x, y in pts)
        out += _step(side, g + _text(cx, 174, [cap], 14))
    return out, 182


def figure_html(f: Any) -> str:
    """A <figure> with inline SVG, or "" if the figure is missing or can't be drawn."""
    if not f or validate_figure(f):
        return ""
    body, h = {"flow": _flow, "sequence": _sequence, "split": _split, "compare": _compare, "hub": _hub}[f["type"]](f)
    cap = html.escape(f["caption"].strip())
    return (f'<figure class="fig"><svg viewBox="0 0 {W} {h:.0f}" width="100%" role="img" aria-label="{cap}" '
            f'style="max-width:460px">{body}</svg><figcaption>{cap}</figcaption></figure>')
