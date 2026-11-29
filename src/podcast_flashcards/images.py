"""Public illustrations on cards (`image`), fetched into the deck folder for offline use."""

from __future__ import annotations

import hashlib
import ipaddress
import socket
import html
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, List, Mapping

_IMAGE_KEYS = ("url", "alt", "credit", "license", "source_page")
_LOCAL_RE = re.compile(r"^assets/[A-Za-z0-9_-]{1,80}\.(?:png|jpe?g|webp|gif|svg)$")
_MAX_IMAGE_BYTES = 12_000_000
_USER_AGENT = (
    "podcast-flashcards/0.1 (flashcard deck tool; "
    "https://www.mediawiki.org/wiki/API:Etiquette#The_user-agent_header)"
)
_GENERIC_CREDIT = re.compile(
    r"wikipedia contributors|wikimedia commons|via contributor|unknown author|\(via ",
    re.I,
)
_BRAND_MARK = re.compile(r"\b(logo|brand)\b", re.I)
_MAX_ALT = 240
_MAX_CREDIT = 400
_MAX_LICENSE = 120
_MAX_SOURCE = 500


def _str(v: Any, limit: int) -> bool:
    return isinstance(v, str) and 0 < len(v.strip()) <= limit


def validate_image(img: Any) -> List[str]:
    """Hard validation errors for a card `image` object."""
    if not isinstance(img, dict):
        return ["must be an object with url, alt, credit, license, source_page"]
    errs = []
    if not _str(img.get("url"), 2000):
        errs.append("url: required, a non-empty https URL")
    elif not str(img.get("url", "")).strip().lower().startswith(("http://", "https://")):
        errs.append("url: must start with http:// or https://")
    if not _str(img.get("alt"), _MAX_ALT):
        errs.append(f"alt: required, at most {_MAX_ALT} characters")
    limits = {"credit": _MAX_CREDIT, "license": _MAX_LICENSE, "source_page": _MAX_SOURCE}
    for key, limit in limits.items():
        if key in img and img[key] is not None and not _str(img[key], limit):
            errs.append(f"{key}: at most {limit} characters")
    sp = img.get("source_page")
    if isinstance(sp, str) and sp.strip() and not sp.strip().lower().startswith(("http://", "https://")):
        errs.append("source_page: must start with http:// or https://")
    if "local" in img and img["local"] is not None:
        if not isinstance(img["local"], str) or (img["local"] and not _LOCAL_RE.match(img["local"])):
            errs.append("local: set by save_deck, must look like assets/<name>.png")
    extra = set(img) - set(_IMAGE_KEYS) - {"local"}
    if extra:
        errs.append(f"unknown fields: {', '.join(sorted(extra))}")
    return errs


def image_credit_missing(img: Mapping[str, Any]) -> bool:
    if not isinstance(img, dict):
        return False
    return not _str(img.get("credit"), _MAX_CREDIT) or not _str(img.get("license"), _MAX_LICENSE)


def image_credit_generic(img: Mapping[str, Any]) -> bool:
    if not isinstance(img, dict) or not _str(img.get("credit"), _MAX_CREDIT):
        return False
    return bool(_GENERIC_CREDIT.search(str(img["credit"]))) or str(img["credit"]).strip().lower() in {
        "wikipedia", "wikimedia",
    }


def image_looks_like_brand_mark(img: Mapping[str, Any]) -> bool:
    """True when url, alt, local path or filename suggests a logo or brand asset."""
    if not isinstance(img, dict):
        return False
    parts = [str(img.get(k) or "") for k in ("url", "alt", "local", "source_page")]
    url = str(img.get("url") or "").strip()
    if url:
        parts.append(Path(urllib.parse.urlparse(url).path).name)
    return bool(_BRAND_MARK.search(" ".join(parts)))


def _public_http_url(url: str) -> bool:
    """http(s) to a host that resolves only to public addresses: card images never reach this
    machine, the local network or cloud metadata endpoints (169.254.169.254)."""
    try:
        p = urllib.parse.urlparse(url)
        if p.scheme not in ("http", "https") or not p.hostname:
            return False
        infos = socket.getaddrinfo(p.hostname, p.port or (443 if p.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
    except (OSError, ValueError, UnicodeError):
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if not ip.is_global or ip.is_multicast:
            return False
    return bool(infos)


class _PublicRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _public_http_url(newurl):
            raise urllib.error.URLError(f"redirect to a non-public address refused: {newurl[:80]}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_PublicRedirects)


def _valid_image_bytes(data: bytes) -> bool:
    if not data or data[:20].lstrip().startswith(b"<!DOCTYPE") or b"<html" in data[:256].lower():
        return False
    return True


def _file_path_url(img: Mapping[str, Any]) -> str | None:
    sp = str(img.get("source_page") or "").strip()
    if "/wiki/File:" not in sp:
        return None
    name = sp.rsplit("/", 1)[-1]
    return f"https://commons.wikimedia.org/wiki/Special:FilePath/{urllib.parse.quote(name)}"


def _guess_ext(url: str, content_type: str | None) -> str:
    path = urllib.parse.urlparse(url).path.lower()
    for ext in (".svg", ".png", ".jpg", ".jpeg", ".webp", ".gif"):
        if path.endswith(ext):
            return ext.lstrip(".")
    if content_type:
        ct = content_type.split(";")[0].strip().lower()
        mapping = {"image/svg+xml": "svg", "image/png": "png", "image/jpeg": "jpg",
                   "image/webp": "webp", "image/gif": "gif"}
        if ct in mapping:
            return mapping[ct]
    return "png"


def _asset_name(card_id: str, url: str, ext: str) -> str:
    digest = hashlib.sha1(url.encode("utf-8"), usedforsecurity=False).hexdigest()[:10]
    safe = re.sub(r"[^a-zA-Z0-9_-]+", "-", card_id or "card").strip("-")[:40] or "card"
    return f"{safe}-{digest}.{ext}"


def materialize_images(deck: dict, out_dir: Path) -> List[str]:
    """Download card images into `<out_dir>/assets/`. Mutates `deck` in place."""
    warnings: List[str] = []
    assets = Path(out_dir) / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    for sec in deck.get("sections") or []:
        for card in sec.get("cards") or []:
            img = card.get("image")
            if not isinstance(img, dict) or validate_image(img):
                continue
            url = _file_path_url(img) or str(img["url"]).strip()
            loc = Path(out_dir) / str(img.get("local") or "")
            if img.get("local") and loc.is_file() and _valid_image_bytes(loc.read_bytes()):
                continue
            if not _public_http_url(url):
                warnings.append(f"image for card {card.get('id')} skipped: not a public http(s) address")
                continue
            try:
                data = None
                ext = "png"
                for attempt in range(5):
                    req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})  # noqa: S310 - checked by _public_http_url
                    try:
                        with _OPENER.open(req, timeout=90) as resp:  # noqa: S310 - public http(s) only, see _public_http_url
                            data = resp.read(_MAX_IMAGE_BYTES + 1)  # never buffer more than the cap
                            if len(data) > _MAX_IMAGE_BYTES:
                                raise ValueError("image larger than 12 MB")
                            ext = _guess_ext(url, resp.headers.get("Content-Type"))
                        break
                    except urllib.error.HTTPError as e:
                        if e.code == 429 and attempt < 4:
                            time.sleep(5 * (2 ** attempt))
                            continue
                        raise
                if data is None or not _valid_image_bytes(data):
                    raise ValueError("server returned HTML, not an image")
                time.sleep(1.2)
            except (urllib.error.URLError, TimeoutError, ValueError) as e:
                warnings.append(f"image download failed for card {card.get('id')}: {e}; using remote URL")
                continue
            name = _asset_name(str(card.get("id") or ""), url, ext)
            rel = f"assets/{name}"
            (Path(out_dir) / rel).write_bytes(data)
            img["local"] = rel
    return warnings


def image_src(img: Mapping[str, Any]) -> str:
    local = img.get("local") if isinstance(img, dict) else None
    if isinstance(local, str) and local.strip():
        return local.strip()
    return str((img or {}).get("url") or "").strip()


def credit_line(img: Mapping[str, Any]) -> str:
    if not isinstance(img, dict):
        return ""
    parts = []
    if _str(img.get("credit"), _MAX_CREDIT):
        parts.append(str(img["credit"]).strip())
    if _str(img.get("license"), _MAX_LICENSE):
        parts.append(str(img["license"]).strip())
    return " · ".join(parts)


def image_html(img: Any) -> str:
    """A <figure class=\"card-img\"> with optional credit under the photo."""
    if not img or validate_image(img):
        return ""
    src = html.escape(image_src(img), quote=True)
    alt = html.escape(str(img.get("alt") or ""), quote=True)
    cap = html.escape(credit_line(img))
    source = ""
    if _str(img.get("source_page"), _MAX_SOURCE) and str(img["source_page"]).strip().lower().startswith(("http://", "https://")):
        sp = html.escape(str(img["source_page"]), quote=True)
        source = f' <a class="img-src" href="{sp}" rel="noopener">source</a>'
    credit = f'<p class="img-credit">{cap}{source}</p>' if cap or source else ""
    return (f'<figure class="card-img"><img src="{src}" alt="{alt}" loading="lazy" '
            f'decoding="async">{credit}</figure>')