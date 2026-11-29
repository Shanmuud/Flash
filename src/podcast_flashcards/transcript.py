"""Fetch a YouTube video's metadata, chapters and English captions with yt-dlp,
clean the captions, and split them into sections.

Pure functions (parse_vtt, dedupe, sectionize, build_result) do all the work and
are tested offline; fetch() is the thin network wrapper around yt-dlp.
"""

from __future__ import annotations

import html
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from .deck import fmt_ts, slugify, youtube_id
from .profile import cookies_file_path, cookies_from_browser_name

FETCH_FALLBACK_HINT = (
    "Pass transcript_text or subtitle_path (.vtt/.srt) to fetch_video, "
    "set PODCAST_FLASHCARDS_COOKIES_FILE or PODCAST_FLASHCARDS_COOKIES_BROWSER "
    "(or profile cookies_file / cookies_from_browser), or retry later."
)
_RATE_LIMIT_BACKOFF_S = (5, 20, 60)

CHUNK_S = 600          # section length when the video has no chapters
PARAGRAPH_S = 60       # one [mm:ss] paragraph per ~minute of speech
DEFAULT_MAX_CHARS = 12000


class TranscriptError(RuntimeError):
    """The video has no usable captions, or yt-dlp failed."""


@dataclass
class Cue:
    start: float
    end: float
    lines: list[str]


@dataclass
class Segment:
    start: float
    text: str


# ---------------------------------------------------------------- VTT parsing
_TS = r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{3})"
_CUE_RE = re.compile(rf"^\s*{_TS}\s*-->\s*{_TS}")
_TAG_RE = re.compile(r"<[^>]*>")
_NOISE_RE = re.compile(r"^\s*[\[(]\s*(music|applause|laughter|laughs|silence|inaudible|cheering)\s*[\])]\s*$",
                       re.IGNORECASE)


def _secs(h, m, s, ms) -> float:
    return int(h or 0) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def clean_line(line: str) -> str:
    """Strip inline timing/style tags (<00:00:01.000>, <c>), entities and extra spaces."""
    line = _TAG_RE.sub("", line)
    line = html.unescape(line).replace("​", "")
    line = re.sub(r"\s+", " ", line).strip()
    line = re.sub(r"^>>\s*", "", line)  # YouTube's speaker-change marker
    return line


def parse_vtt(text: str) -> list[Cue]:
    """Parse WebVTT into cues with cleaned, non-empty lines. Skips the header,
    NOTE/STYLE/REGION blocks and cue identifiers."""
    cues: list[Cue] = []
    # Cues end at a truly empty line. Whitespace-only lines (" ") belong to the
    # cue: YouTube auto-captions put one before the text.
    blocks = re.split(r"\r?\n\r?\n", text.replace("﻿", ""))
    for block in blocks:
        rows = block.strip("\r\n").splitlines()
        if not rows:
            continue
        idx = next((k for k, r in enumerate(rows) if _CUE_RE.match(r)), None)
        if idx is None:
            head = rows[0].strip()
            if cues and not head.startswith(("WEBVTT", "NOTE", "STYLE", "REGION")):
                # Text separated from its timing line by an empty line (seen when
                # the " " spacer line is lost): it belongs to the previous cue.
                more = [clean_line(r) for r in rows]
                cues[-1].lines += [ln for ln in more if ln and not _NOISE_RE.match(ln)]
            continue  # WEBVTT header, NOTE, STYLE, REGION
        m = _CUE_RE.match(rows[idx])
        start, end = _secs(*m.groups()[:4]), _secs(*m.groups()[4:])
        lines = [clean_line(r) for r in rows[idx + 1:]]
        lines = [ln for ln in lines if ln and not _NOISE_RE.match(ln)]
        cues.append(Cue(start, end, lines))
    return [c for c in cues if c.lines]


def dedupe(cues: Iterable[Cue]) -> list[Segment]:
    """Collapse YouTube's rolling auto-captions into a clean list of lines.

    Auto-captions repeat each line: a cue shows the previous line plus the new
    one, and 10 ms "flash" cues repeat the text again. Emitting each line only
    when it differs from the last two emitted lines removes those repeats, and is
    a no-op for normal (manual) captions.
    """
    out: list[Segment] = []
    recent: list[str] = []
    for cue in cues:
        for line in cue.lines:
            key = line.lower()
            if key in recent:
                continue
            out.append(Segment(cue.start, line))
            recent = (recent + [key])[-2:]
    return out


# --------------------------------------------------------------- sectioning
def paragraphs(segments: list[Segment], every_s: float = PARAGRAPH_S) -> list[tuple[float, str]]:
    """Group lines into ~1-minute paragraphs: [(start_s, text)]."""
    paras: list[tuple[float, str]] = []
    cur: list[str] = []
    cur_start = None
    for seg in segments:
        if cur_start is None:
            cur_start = seg.start
        elif seg.start - cur_start >= every_s:
            paras.append((cur_start, " ".join(cur)))
            cur, cur_start = [], seg.start
        cur.append(seg.text)
    if cur:
        paras.append((cur_start, " ".join(cur)))
    return paras


def _format(paras: list[tuple[float, str]]) -> str:
    return "\n\n".join(f"[{fmt_ts(t)}] {txt}" for t, txt in paras)


def _split_long(title: str, start: float, end: float, paras: list[tuple[float, str]],
                max_chars: int) -> list[dict]:
    """One section, or several '(part k/n)' sections if the text exceeds max_chars."""
    chunks: list[list[tuple[float, str]]] = [[]]
    size = 0
    for p in paras:
        add = len(p[1]) + 10
        if chunks[-1] and size + add > max_chars:
            chunks.append([])
            size = 0
        chunks[-1].append(p)
        size += add
    out = []
    n = len(chunks)
    for k, chunk in enumerate(chunks):
        s = start if k == 0 else chunk[0][0]
        e = end if k == n - 1 else chunks[k + 1][0][0]
        text = _format(chunk)
        if len(text) > max_chars:  # a single giant paragraph
            text = text[:max_chars].rsplit(" ", 1)[0] + " [...]"
        out.append({"title": title if n == 1 else f"{title} (part {k + 1}/{n})",
                    "start_s": int(s), "end_s": int(e), "transcript": text})
    return out


def sectionize(segments: list[Segment], chapters: list[dict] | None = None,
               duration_s: float | None = None, chunk_s: float = CHUNK_S,
               max_chars: int = DEFAULT_MAX_CHARS) -> list[dict]:
    """Split the transcript into sections: [{title, start_s, end_s, transcript}].

    Uses YouTube chapters ({start_time, end_time, title}) when there are any;
    otherwise ~10-minute parts. Sections with no speech are dropped. Sections
    longer than max_chars are split into parts.
    """
    last = segments[-1].start if segments else 0
    total = float(duration_s or 0) or (last + 1)
    bounds: list[tuple[str, float, float]] = []
    if chapters:
        chs = sorted((c for c in chapters if c.get("start_time") is not None),
                     key=lambda c: c["start_time"])
        for k, c in enumerate(chs):
            st = float(c["start_time"])
            en = float(c.get("end_time") or (chs[k + 1]["start_time"] if k + 1 < len(chs) else total))
            bounds.append(((c.get("title") or f"Chapter {k + 1}").strip(), st, en))
        if bounds and bounds[0][1] > 0:  # speech before the first chapter
            bounds.insert(0, ("Intro", 0.0, bounds[0][1]))
    else:
        t, k = 0.0, 1
        end_all = max(total, last + 1)
        while t < end_all:
            en = min(t + chunk_s, end_all)
            bounds.append((f"Part {k} ({fmt_ts(t)}–{fmt_ts(en)})", t, en))
            t, k = en, k + 1

    sections: list[dict] = []
    for i, (title, st, en) in enumerate(bounds):
        is_last = i == len(bounds) - 1
        segs = [s for s in segments if st <= s.start < en or (is_last and s.start >= st)]
        if not segs:
            continue
        sections.extend(_split_long(title, st, en, paragraphs(segs), max_chars))
    return sections


# -------------------------------------------------------------- yt-dlp glue
def pick_track(info: dict, langs: tuple[str, ...] = ("en",)) -> dict | None:
    """Best caption track: manual subtitles before auto-captions; exact language
    before regional variants (en-US); the original ASR ('en-orig') before
    machine-translated auto tracks. Returns {lang, auto, url} or None."""
    for auto, pool in ((False, info.get("subtitles") or {}), (True, info.get("automatic_captions") or {})):
        for lang in langs:
            keys = [k for k in pool if k == f"{lang}-orig"] + [k for k in pool if k == lang] + \
                   sorted(k for k in pool if k.startswith(lang + "-") and k != f"{lang}-orig")
            for key in keys:
                for fmt in pool.get(key) or []:
                    if fmt.get("ext") == "vtt" and fmt.get("url"):
                        return {"lang": key, "auto": auto, "url": fmt["url"]}
    return None


def video_meta(info: dict, url: str = "") -> dict:
    vid = info.get("id") or youtube_id(url) or ""
    return {
        "url": f"https://www.youtube.com/watch?v={vid}" if vid else (info.get("webpage_url") or url),
        "id": vid,
        "channel": info.get("channel") or info.get("uploader") or "",
        "duration_s": int(info.get("duration") or 0),
        "thumbnail": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg" if vid else (info.get("thumbnail") or ""),
    }


def build_result(info: dict, vtt_text: str, url: str = "", max_chars: int = DEFAULT_MAX_CHARS,
                 track: dict | None = None) -> dict:
    """Turn yt-dlp info + caption VTT into the fetch_video payload (minus transcript_path)."""
    segments = dedupe(parse_vtt(vtt_text))
    if not segments:
        raise TranscriptError("the caption track is empty")
    title = (info.get("title") or "Untitled video").strip()
    video = video_meta(info, url)
    sections = sectionize(segments, info.get("chapters"), video["duration_s"], max_chars=max_chars)
    return {
        "slug": slugify(title),
        "title": title,
        "video": video,
        "captions": {"lang": (track or {}).get("lang", "en"), "auto": bool((track or {}).get("auto", True)),
                     "chapters": bool(info.get("chapters"))},
        "sections": sections,
        "youtube_categories": [str(c) for c in (info.get("categories") or []) if c],
        "youtube_tags": [str(t) for t in (info.get("tags") or [])[:30] if t],
        "youtube_description": (str(info.get("description") or ""))[:800],
    }


def transcript_markdown(result: dict) -> str:
    """The cached transcript.md: title, link, then each section with a timestamp link."""
    from .deck import timestamp_url

    v = result["video"]
    lines = [f"# {result['title']}", "",
             f"Video: {v['url']}" + (f" ({v['channel']})" if v.get("channel") else ""), ""]
    if result.get("captions", {}).get("auto", True):
        lines += ["_Auto-generated captions: names and terms may be misspelled._", ""]
    for s in result["sections"]:
        lines += [f"## {s['title']}", "",
                  f"[{fmt_ts(s['start_s'])}]({timestamp_url(v['url'], s['start_s'])})", "",
                  s["transcript"], ""]
    return "\n".join(lines)


def _ydl_opts() -> dict[str, Any]:
    opts: dict[str, Any] = {"quiet": True, "no_warnings": True, "skip_download": True, "noplaylist": True}
    cookie_file = cookies_file_path()
    if cookie_file and Path(cookie_file).is_file():
        # yt-dlp saves its cookie jar back to `cookiefile` on exit. Hand it a private copy so the
        # configured path (which an agent can set) is only ever read, never overwritten.
        import shutil
        import tempfile
        fd, tmp = tempfile.mkstemp(prefix="flash-cookies-", suffix=".txt")
        os.close(fd)
        shutil.copyfile(cookie_file, tmp)
        opts["cookiefile"] = tmp
        return opts
    browser = cookies_from_browser_name()
    if browser:
        opts["cookiesfrombrowser"] = (browser.split(":")[0],)
    return opts


def _is_rate_limited(exc: BaseException) -> bool:
    msg = str(exc).lower()
    return "429" in msg or "too many requests" in msg


def _classify_yt_error(exc: BaseException) -> TranscriptError | None:
    msg = str(exc).lower()
    if "private" in msg or "age" in msg and "restrict" in msg:
        return TranscriptError(
            "This video is private or age-restricted; paste transcript_text or subtitle_path if you have access."
        )
    if "sign in" in msg or "login" in msg:
        return TranscriptError(
            "YouTube requires sign-in for this video; use transcript_text or subtitle_path."
        )
    if "unavailable" in msg and "live" in msg:
        return TranscriptError("This video is unavailable (may still be live or removed).")
    return None


def _check_live_status(info: dict) -> None:
    status = str(info.get("live_status") or "")
    if status == "is_live":
        raise TranscriptError("This is a live stream; wait until it ends and captions are available.")
    if status == "is_upcoming":
        raise TranscriptError("This video is upcoming / not released yet.")


def _drop_cookie_copy(opts: dict) -> None:
    """Delete the private cookie copy made by _ydl_opts (it holds session cookies)."""
    tmp = opts.get("cookiefile")
    if tmp and Path(tmp).name.startswith("flash-cookies-"):
        try:
            Path(tmp).unlink()
        except OSError:
            pass


def _youtube_host(url: str) -> bool:
    """Network fetches go to YouTube only (bare video ids count): never an arbitrary site."""
    from urllib.parse import urlparse
    u = (url or "").strip()
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", u):
        return True
    host = (urlparse(u if "://" in u else "https://" + u).hostname or "").lower()
    return host in ("youtu.be", "youtube.com", "youtube-nocookie.com") or host.endswith((".youtube.com", ".youtube-nocookie.com"))


def extract_info(url: str, langs: tuple[str, ...] = ("en",)) -> tuple[dict, dict, str]:
    """yt-dlp metadata + best caption track body, with retries on rate limits."""
    if not _youtube_host(url):
        raise TranscriptError("flash fetches YouTube links; for anything else, paste the transcript or give a subtitle file")
    try:
        import yt_dlp
    except ImportError as e:  # pragma: no cover
        raise TranscriptError("yt-dlp is not installed (pip install yt-dlp)") from e

    last_err: Exception | None = None
    attempts = len(_RATE_LIMIT_BACKOFF_S) + 1
    for attempt in range(attempts):
        opts = _ydl_opts()
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
                if info.get("_type") == "playlist":
                    raise TranscriptError("that URL is a playlist; pass a single video URL")
                _check_live_status(info)
                track = pick_track(info, langs)
                if track is None:
                    raise TranscriptError(
                        f"no {'/'.join(langs)} captions (manual or automatic) for this video")
                vtt = ydl.urlopen(track["url"]).read().decode("utf-8", "replace")
                return info, track, vtt
        except TranscriptError:
            raise
        except Exception as e:
            last_err = e
            mapped = _classify_yt_error(e)
            if mapped:
                raise mapped from e
            if _is_rate_limited(e) and attempt < len(_RATE_LIMIT_BACKOFF_S):
                time.sleep(_RATE_LIMIT_BACKOFF_S[attempt])
                continue
            raise TranscriptError(
                f"yt-dlp failed: {e}. Wait a minute and call fetch_video again. {FETCH_FALLBACK_HINT}"
            ) from e
        finally:
            _drop_cookie_copy(opts)
    raise TranscriptError(
        f"yt-dlp failed after retries: {last_err}. Wait a minute and call fetch_video again. "
        f"{FETCH_FALLBACK_HINT}"
    ) from last_err


def metadata_only(url: str) -> dict:
    """Title and duration when captions come from a file."""
    try:
        info, _, _ = extract_info(url)
        return info
    except TranscriptError:
        vid = youtube_id(url) or ""
        return {
            "title": "Untitled video",
            "id": vid,
            "duration": 0,
            "webpage_url": url,
        }


def parse_srt(text: str) -> list[Cue]:
    """Minimal SRT → cues (same shape as parse_vtt output)."""
    cues: list[Cue] = []
    blocks = re.split(r"\r?\n\r?\n", text.replace("\ufeff", "").strip())
    ts_re = re.compile(
        r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*"
        r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{3})"
    )
    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if len(lines) < 2:
            continue
        idx = 0
        if lines[0].isdigit():
            idx = 1
        if idx >= len(lines):
            continue
        m = ts_re.match(lines[idx])
        if not m:
            continue
        start = _secs(m.group(1), m.group(2), m.group(3), m.group(4))
        end = _secs(m.group(5), m.group(6), m.group(7), m.group(8))
        body = [clean_line(ln) for ln in lines[idx + 1 :]]
        body = [ln for ln in body if ln]
        if body:
            cues.append(Cue(start, end, body))
    return cues


def fetch_from_subtitle(url: str, subtitle_path: str | Path, max_chars: int = DEFAULT_MAX_CHARS) -> dict:
    """Build fetch_video payload from a local caption file + metadata when possible."""
    path = Path(subtitle_path)
    if path.suffix.lower() not in (".vtt", ".srt"):
        raise TranscriptError("subtitle_path must be a .vtt or .srt caption file")
    if not path.is_file():
        raise TranscriptError(f"subtitle_path not found: {path}")
    if path.stat().st_size > 10_000_000:
        raise TranscriptError("subtitle file is larger than 10 MB")
    raw = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() == ".srt":
        segments = dedupe(parse_srt(raw))
    else:
        segments = dedupe(parse_vtt(raw))
    if not segments:
        raise TranscriptError("subtitle file has no parseable captions")
    info = metadata_only(url)
    vtt_for_build = raw if path.suffix.lower() != ".srt" else _segments_to_vtt(segments)
    track = {"lang": "en", "auto": path.suffix.lower() != ".vtt"}
    return build_result(info, vtt_for_build, url, max_chars, track)


def _vtt_clock(seconds: float) -> str:
    s = max(0, int(seconds))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{sec:02d}"


def _segments_to_vtt(segments: list[Segment]) -> str:
    lines = ["WEBVTT", ""]
    for seg in segments:
        end = seg.start + 2.0
        lines.append(f"{_vtt_clock(seg.start)}.000 --> {_vtt_clock(end)}.000")
        lines.append(seg.text)
        lines.append("")
    return "\n".join(lines)


def fetch_from_transcript_text(
    url: str,
    transcript_text: str,
    max_chars: int = DEFAULT_MAX_CHARS,
) -> dict:
    """Use agent-supplied transcript text (e.g. pasted captions) when YouTube fetch fails."""
    text = (transcript_text or "").strip()
    if not text:
        raise TranscriptError("transcript_text is empty")
    info = metadata_only(url)
    segments: list[Segment] = []
    for i, line in enumerate(text.splitlines()):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        ts_m = re.match(r"^\[(\d+):(\d{2})(?::(\d{2}))?\]", line)
        if ts_m:
            h, m, s = int(ts_m.group(1) or 0), int(ts_m.group(2)), int(ts_m.group(3) or 0)
            if ts_m.group(3) is None and h > 60:
                s, m, h = h % 60, h // 60, 0
            body = line[ts_m.end() :].strip()
            body = re.sub(r"^\[[^\]]+\]\s*", "", body).strip()
            if body:
                segments.append(Segment(h * 3600 + m * 60 + s, body))
        else:
            segments.append(Segment(float(i), line))
    if not segments:
        raise TranscriptError("transcript_text has no usable lines")
    duration = int(info.get("duration") or 0)
    sections = sectionize(segments, info.get("chapters"), duration or int(segments[-1].start), max_chars=max_chars)
    title = (info.get("title") or "Untitled video").strip()
    video = video_meta(info, url)
    return {
        "slug": slugify(title),
        "title": title,
        "video": video,
        "captions": {"lang": "en", "auto": True, "chapters": bool(info.get("chapters"))},
        "sections": sections,
    }


def fetch(url: str, max_chars: int = DEFAULT_MAX_CHARS, langs: tuple[str, ...] = ("en",)) -> dict:
    """Network: download metadata + the best English caption track, then build_result()."""
    info, track, vtt = extract_info(url, langs)
    return build_result(info, vtt, url, max_chars, track)
