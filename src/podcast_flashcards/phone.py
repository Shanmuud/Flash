"""Read your decks on your phone over home Wi-Fi: `podcast-flashcards phone`.

Serves the library folder read-only on this computer's local network address, behind a secret
link (http://<lan-ip>:<port>/<secret>/), and prints that link as a QR code. Nothing leaves the
house: the phone talks straight to this computer, and only while this command runs.

Safety:
- Only deck pages, their images/exports, the library page and its shared static files are served.
  profile.json, cookie files, deck backups and hidden files never are.
- Every request must start with the secret; anything else is a plain 404, so other devices on the
  Wi-Fi can't browse the library. The secret is kept in <library>/.phone-link so bookmarks keep
  working; `--new-link` makes a fresh one.
- Read-only: GET and HEAD only, no directory listings.
"""

from __future__ import annotations

import http.server
import os
import secrets
import socket
import sys
from functools import partial
from pathlib import Path
from urllib.parse import unquote, urlsplit

from . import profile as profmod

DEFAULT_PORT = 8765
LINK_FILE = ".phone-link"
# Under decks/<slug>/ only these are served (plus anything in assets/).
DECK_FILES = {"index.html", "how.html", "flashcards.apkg", "flashcards.md", "transcript.md"}
NEVER = ("profile.json", "cookies", ".phone-link")


def lan_ip() -> str:
    """This computer's address on the local network (no packet is sent; UDP connect only picks a route)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
    except OSError:
        ip = "127.0.0.1"
    finally:
        s.close()
    return ip


def link_secret(home: Path, new: bool = False) -> str:
    f = home / LINK_FILE
    if not new and f.is_file():
        tok = f.read_text(encoding="utf-8").strip()
        if 16 <= len(tok) <= 64 and tok.replace("-", "").replace("_", "").isalnum():
            return tok
    tok = secrets.token_urlsafe(18)
    f.write_text(tok, encoding="utf-8")
    return tok


def allowed(home: Path, rel: str) -> Path | None:
    """The file a request may read, or None. `rel` is the path after the secret, e.g. 'decks/x/index.html'."""
    rel = rel.lstrip("/") or "index.html"
    parts = [p for p in rel.split("/") if p]
    if any(p.startswith(".") or p in ("..",) for p in parts) or any(n in rel.lower() for n in NEVER):
        return None
    target = (home / Path(*parts)).resolve() if parts else (home / "index.html").resolve()
    try:
        target.relative_to(home.resolve())
    except ValueError:
        return None
    if target.is_dir():
        target = target / "index.html"
    if not target.is_file():
        return None
    first = parts[0] if parts else "index.html"
    if first == "index.html" and len(parts) <= 1:
        return target
    if first == "static":
        return target
    if first == "decks" and len(parts) >= 3:
        inner = parts[2:]
        if inner[0] == "assets" and len(inner) == 2:
            return target
        if len(inner) == 1 and inner[0] in DECK_FILES:
            return target
        if len(inner) == 1 and inner[0].startswith("static"):
            return None
        if inner[0] == "static":
            return target
    return None


class _Handler(http.server.SimpleHTTPRequestHandler):
    server_version = "flash"
    sys_version = ""

    def __init__(self, *a, home: Path, secret: str, **kw):
        self.home, self.secret = home, secret
        super().__init__(*a, directory=str(home), **kw)

    def _target(self) -> Path | None:
        path = unquote(urlsplit(self.path).path)
        prefix = f"/{self.secret}"
        if path == prefix:
            self.send_response(301)
            self.send_header("Location", prefix + "/")
            self.end_headers()
            return None
        if not path.startswith(prefix + "/"):
            self.send_error(404)
            return None
        t = allowed(self.home, path[len(prefix) + 1:])
        if t is None:
            self.send_error(404)
        return t

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        t = self._target()
        if t is None:
            return
        self.path = "/" + t.relative_to(self.home.resolve()).as_posix()
        super().do_GET()

    def do_HEAD(self):
        t = self._target()
        if t is None:
            return
        self.path = "/" + t.relative_to(self.home.resolve()).as_posix()
        super().do_HEAD()

    def list_directory(self, path):  # never list folders
        self.send_error(404)
        return None

    def log_message(self, fmt, *args):  # quiet: the terminal shows the QR code, not request logs
        pass


def make_server(home: Path, secret: str, host: str, port: int) -> http.server.ThreadingHTTPServer:
    handler = partial(_Handler, home=home.resolve(), secret=secret)
    last = None
    for p in range(port, port + 20):
        try:
            return http.server.ThreadingHTTPServer((host, p), handler)
        except OSError as e:  # port busy: try the next one
            last = e
    raise OSError(f"no free port from {port} to {port + 19}: {last}")


def qr_text(url: str) -> str:
    try:
        import segno
    except ImportError:
        return ""
    import io
    buf = io.StringIO()
    segno.make(url, error="m").terminal(out=buf, compact=True, border=2)
    return buf.getvalue()


def run(port: int = DEFAULT_PORT, new_link: bool = False, home: str | os.PathLike | None = None) -> int:
    lib = Path(home or profmod.home_dir())
    if not (lib / "decks").is_dir():
        print("No decks yet. Make one first: tell your agent 'make flashcards from <youtube link>'.")
        return 1
    from .render import render_index
    render_index(lib)                        # make sure the library page is current
    ip = lan_ip()
    if ip.startswith("127."):
        print("This computer isn't on a local network, so a phone can't reach it. Connect to Wi-Fi and try again.")
        return 1
    secret = link_secret(lib, new=new_link)
    httpd = make_server(lib, secret, ip, port)
    url = f"http://{ip}:{httpd.server_address[1]}/{secret}/"
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except (OSError, ValueError):
            pass
    print("\nflash on your phone\n")
    qr = qr_text(url)
    if qr:
        print(qr)
    print(f"Scan the code, or open this link on your phone:\n  {url}\n")
    print("Your phone must be on the same Wi-Fi as this computer. The link is private: keep it to yourself.")
    print("If Windows asks whether to allow Python on private networks, choose Allow.")
    print("Press Ctrl+C to stop.\n")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("Stopped. Your decks are no longer on the network.")
    finally:
        httpd.server_close()
    return 0
