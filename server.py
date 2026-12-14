"""The Last Claim. Local and trusted-network play using only Python's standard library."""

from __future__ import annotations

import argparse
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import socket
import sqlite3
import sys
import tempfile
import threading
import time
import webbrowser
from contextlib import closing
from datetime import date
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from game import artwork, session, story

ROOT = Path(__file__).resolve().parent
WEB = (ROOT / "web").resolve()
MAX_ACTION = 64 * 1024
NETWORKS = tuple(
    map(
        ipaddress.ip_network,
        ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10"),
    )
)
TYPES = {
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".webp": "image/webp",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".ttf": "font/ttf",
    ".mp3": "audio/mpeg",
    ".ogg": "audio/ogg",
    ".wav": "audio/wav",
}


def _encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


class Store:
    """Each request loads a detached world. Only a successful action replaces the save."""

    def __init__(self, directory):
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = directory / "lastclaim.sqlite3"
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS save "
                "(id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL, session_key BLOB NOT NULL)"
            )
            db.execute(
                "INSERT OR IGNORE INTO save VALUES (1, '{}', ?)",
                (secrets.token_bytes(32),),
            )
            body, self.key = db.execute("SELECT body, session_key FROM save").fetchone()
            if not isinstance(json.loads(body), dict):
                raise sqlite3.DatabaseError("This save cannot be opened.")
            artwork.initialize(db)
        if body != "{}":
            self._backup(directory)

    def _backup(self, directory):
        """One consistent snapshot before the first launch of each day with existing data."""
        snapshots = directory / "backups"
        snapshots.mkdir(mode=0o700, exist_ok=True)
        path = snapshots / f"{date.today().isoformat()}.sqlite3"
        if path.exists():
            return
        temp = path.with_suffix(".tmp")
        with (
            closing(sqlite3.connect(self.path)) as db,
            closing(sqlite3.connect(temp)) as copy,
        ):
            db.backup(copy)
        temp.replace(path)
        for old in sorted(
            p
            for p in snapshots.iterdir()
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}\.sqlite3", p.name)
        )[:-7]:
            old.unlink()

    def issue_recovery(self):
        """Console only. The operator must already have direct access to the save."""
        with closing(sqlite3.connect(self.path)) as db:
            state = json.loads(db.execute("SELECT body FROM save").fetchone()[0])
        seats = []
        for owner, roster in state.get("roster", {}).items():
            for wid, hid in roster:
                world = state["worlds"][wid]
                label = f"{world['name']} ({wid[:6]}) / {world['heroes'][hid]['name']}"
                seats.append((owner, [wid, hid]))
                print(f"{len(seats)}. {label!a}")
        if not seats:
            print("No heroes in this save.")
            return
        answer = input(
            "Transfer one lost seat to a new browser. Enter a number, or press Enter to cancel: "
        )
        if not answer:
            return
        if not answer.isdecimal() or not 1 <= int(answer) <= len(seats):
            raise ValueError("Invalid seat number.")
        owner, seat = seats[int(answer) - 1]
        code = "R-" + secrets.token_hex(10).upper()
        dest = self.path.parent / "RECOVERY.txt"
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            state = json.loads(db.execute("SELECT body FROM save").fetchone()[0])
            if seat not in state["roster"].get(owner, []):
                raise ValueError("Ownership changed. Please try again.")
            state["_recovery"] = {
                "owner": owner,
                "seat": seat,
                "expires": time.time() + 900,
                "digest": hashlib.sha256(code.encode()).hexdigest(),
            }
            db.execute("UPDATE save SET body=?", (_encode(state),))
            with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as f:
                f.write(code.encode() + b"\n")
            Path(f.name).replace(dest)
        print(
            f"One-use code valid for 15 minutes. Read it in {dest} and give it only to the seat owner."
        )
        print(
            "Use Join in an empty browser profile. Delete the code file after copying."
        )

    @staticmethod
    def _redeem(state, pid, code):
        pending = state.get("_recovery")
        if (
            not pending
            or time.time() >= pending["expires"]
            or not hmac.compare_digest(
                pending["digest"], hashlib.sha256(code.encode()).hexdigest()
            )
        ):
            raise ValueError("This recovery code is invalid, used or expired.")
        if state["roster"].get(pid) or pid in state["active"]:
            raise ValueError(
                "Use a browser profile without a hero to restore this seat."
            )
        owner, seat = pending["owner"], pending["seat"]
        old = state["roster"][owner]
        old.remove(seat)
        if state["active"].get(owner) == seat:
            state["active"].pop(owner)
            if old:
                state["active"][owner] = old[0]
        if not old:
            state["roster"].pop(owner)
        state["active"][pid] = seat
        state["roster"][pid] = [seat]
        state.pop("_recovery")
        return "Hero restored. This browser now holds your seat."

    def edit_art(self, pid, host, action):
        # The picture, ownership entry and assignment must be committed together.
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            state = json.loads(db.execute("SELECT body FROM save").fetchone()[0])
            session.tick(state)
            feedback = artwork.apply(db, state, pid, host, action)
            view = session.view(state, pid, host)
            artwork.decorate(db, state, pid, host, view)
            result = _encode({**view, "feedback": feedback}).encode()
            db.execute("UPDATE save SET body=?", (_encode(state),))
            return result

    def read_art(self, pid, host, key):
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.execute("BEGIN")
            state = json.loads(db.execute("SELECT body FROM save").fetchone()[0])
            return artwork.fetch(db, state, pid, host, key)

    def transact(self, pid, host, action=None, reply=None, *, snapshot=False):
        # BEGIN IMMEDIATE serializes read-modify-write across browsers, even if a second
        # host instance accidentally points at this save. No network I/O under this lock.
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            db.execute("BEGIN IMMEDIATE")
            state = json.loads(db.execute("SELECT body FROM save").fetchone()[0])
            if session.tick(state):
                db.execute("UPDATE save SET body=?", (_encode(state),))
            if snapshot:
                db.commit()
                return state

            # A round timeout is independent of this request. Commit only that tick if
            # validation fails, even when game code had already changed its detached copy.
            try:
                if action is not None:
                    code = action.get("code")
                    if (
                        action["op"] == "join"
                        and isinstance(code, str)
                        and code.strip().upper().startswith("R-")
                    ):
                        feedback = self._redeem(state, pid, code.strip().upper())
                    else:
                        feedback = session.apply(state, pid, host, action, reply)
                view = session.view(state, pid, host)
                artwork.decorate(db, state, pid, host, view)
                if action is not None:
                    view = {**view, "feedback": feedback}
                result = _encode(view).encode()
                if action is not None:
                    db.execute("UPDATE save SET body=?", (_encode(state),))
            finally:
                db.commit()
            return result


class Server(ThreadingHTTPServer):
    request_queue_size = 32

    def __init__(self, address, directory):
        self._asking = set()
        self._lock = threading.Lock()
        super().__init__(address, Handler)
        try:
            self.store = Store(directory)
        except Exception:
            self.server_close()
            raise

    def ask(self, pid, host, action):
        with self._lock:
            if pid in self._asking:
                raise ValueError("Wait for your previous story request to finish.")
            if len(self._asking) >= 4:
                raise ValueError("The DM is busy. Try again shortly.")
            self._asking.add(pid)
        try:
            state = self.store.transact(pid, host, snapshot=True)
            return session.ask(state, pid, host, action)
        finally:
            with self._lock:
                self._asking.discard(pid)


def private(address):
    ip = ipaddress.ip_address(address)
    return any(ip in network for network in NETWORKS)


class Handler(BaseHTTPRequestHandler):
    server_version = "LastClaim"
    sys_version = ""
    timeout = 15
    cookie = None

    def log_message(self, *args):
        # No request targets, invite links or story text in the terminal.
        pass

    def _respond(
        self,
        status,
        body,
        mime="application/json; charset=utf-8",
        *,
        artwork_image=False,
    ):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        if artwork_image:
            self.send_header("Cache-Control", "private, max-age=31536000, immutable")
            self.send_header("Vary", "Cookie")
        else:
            self.send_header(
                "Cache-Control",
                "no-store" if mime.startswith("application/json") else "no-cache",
            )
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; "
            "form-action 'self'",
        )
        if self.cookie:
            self.send_header("Set-Cookie", self.cookie)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _error(self, status, text):
        self._respond(status, _encode({"error": text}).encode())

    def _allowed(self):
        peer = ipaddress.ip_address(self.client_address[0])
        self.host = peer.is_loopback
        if not self.host and not private(peer):
            return False
        # The numeric destination must be the interface this socket actually accepted
        # the connection on. Never trust DNS names or a proxy to identify a local host.
        local, port = self.connection.getsockname()[:2]
        allowed = {f"{local}:{port}"}
        if self.host:
            allowed.add(f"localhost:{port}")
        if port == 80:
            allowed |= {s.split(":")[0] for s in allowed}
        hosts = self.headers.get_all("Host", [])
        if len(hosts) != 1 or hosts[0].lower() not in allowed:
            return False
        if any(
            k.lower().startswith(("forwarded", "x-forwarded-", "x-real-ip"))
            for k in self.headers
        ):
            return False
        origins = self.headers.get_all("Origin", [])
        if origins and origins != ["http://" + hosts[0].lower()]:
            return False
        return not (
            self.path.startswith("/api/")
            and self.headers.get("Sec-Fetch-Site") in {"cross-site", "same-site"}
        )

    def _player(self):
        # The browser holds a random bearer token. The save uses only its keyed hash.
        name = f"lc_{self.server.server_port}"
        cookies = SimpleCookie()
        try:
            cookies.load(self.headers.get("Cookie", ""))
        except CookieError:
            pass
        token = cookies[name].value if name in cookies else ""
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
            token = secrets.token_urlsafe(32)
            self.cookie = f"{name}={token}; Path=/api; HttpOnly; SameSite=Strict; Max-Age=31536000"
        return hmac.new(
            self.server.store.key, token.encode(), hashlib.sha256
        ).hexdigest()

    def _static(self, path):
        if path == "/":
            path = "/index.html"
        parts = unquote(path).split("/")[1:]
        if any(
            not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_. -]*", part)
            or part.endswith((" ", "."))
            for part in parts
        ):
            return self._error(404, "File not found.")
        file = WEB.joinpath(*parts).resolve()
        mime = TYPES.get(file.suffix.lower())
        if not file.is_relative_to(WEB) or not mime or not file.is_file():
            return self._error(404, "File not found.")
        self._respond(200, file.read_bytes(), mime)

    def _action(self, limit=MAX_ACTION):
        if self.headers.get_content_type() != "application/json":
            raise ValueError("Expected JSON.")
        lengths = self.headers.get_all("Content-Length", [])
        if (
            "Transfer-Encoding" in self.headers
            or len(lengths) != 1
            or not re.fullmatch(r"[0-9]{1,6}", lengths[0])
        ):
            raise ValueError("Invalid request length.")
        size = int(lengths[0])
        if not 0 < size <= limit:
            raise ValueError("Invalid request length.")
        raw = self.rfile.read(size)
        try:
            if len(raw) != size:
                raise ValueError
            action = json.loads(raw.decode())
            _encode(
                action
            ).encode()  # Reject unpaired surrogates and non-finite numbers.
        except (RecursionError, ValueError):
            raise ValueError("Invalid JSON.") from None
        if not isinstance(action, dict) or not isinstance(action.get("op"), str):
            raise TypeError("Expected a game action.")
        return action

    def _route(self):
        if not self._allowed():
            return self._error(
                403, "Use the game's local or private network address directly."
            )
        path = urlsplit(self.path).path
        if not self.path.startswith("/"):
            return self._error(400, "Invalid path.")
        if self.command == "POST" and path == "/api/action":
            action = self._action()
            pid = self._player()
            reply = None
            if action["op"] in ("say", "generate"):
                reply = self.server.ask(pid, self.host, action)
            result = self.server.store.transact(pid, self.host, action, reply)
        elif self.command == "POST" and path == "/api/art":
            action = self._action(artwork.MAX_BODY)
            result = self.server.store.edit_art(self._player(), self.host, action)
        elif self.command == "GET" and path.startswith("/api/art/"):
            png = self.server.store.read_art(
                self._player(), self.host, path.removeprefix("/api/art/")
            )
            if png is None:
                return self._error(404, "Picture unavailable.")
            return self._respond(200, png, "image/png", artwork_image=True)
        elif self.command == "GET" and path == "/api/state":
            result = self.server.store.transact(self._player(), self.host)
        elif self.command == "GET" and path == "/api/models":
            if not self.host:
                return self._error(403, "Only the host can choose a model.")
            result = _encode({"models": story.models()}).encode()
        elif self.command in ("GET", "HEAD") and not path.startswith("/api/"):
            return self._static(path)
        else:
            return self._error(404, "Unknown game endpoint.")
        self._respond(200, result)

    def do_GET(self):
        try:
            self._route()
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            return
        except ValueError as exc:
            self._error(400, str(exc) or "That action is unavailable.")
        except (KeyError, TypeError, IndexError, OverflowError):
            self._error(400, "Invalid game action. Refresh the page and try again.")
        except Exception as exc:  # noqa: BLE001 - HTTP boundary, never log private game data.
            print(f"Game request failed ({type(exc).__name__}).", file=sys.stderr)
            self._error(
                500,
                "The game could not process that request. Check the host terminal and refresh.",
            )

    do_POST = do_HEAD = do_GET


def make_server(port=8787, *, host=False, directory=None):
    data = Path(
        directory or os.environ.get("LASTCLAIM_DATA") or ROOT / "data"
    ).resolve()
    if data.is_relative_to(WEB):
        raise ValueError("Choose a save location outside the web directory.")
    return Server(("0.0.0.0" if host else "127.0.0.1", port), data)


def main():
    parser = argparse.ArgumentParser(description="Play The Last Claim in your browser.")
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument(
        "--host",
        action="store_true",
        help="allow direct private LAN / Tailscale connections",
    )
    parser.add_argument(
        "--no-browser", action="store_true", help="do not open a browser window"
    )
    parser.add_argument(
        "--recover",
        action="store_true",
        help="issue a one-time code to recover a lost browser seat",
    )
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Choose a port between 1 and 65535.")
    try:
        if args.recover:
            directory = Path(
                os.environ.get("LASTCLAIM_DATA") or ROOT / "data"
            ).resolve()
            if (
                directory.is_relative_to(WEB)
                or not (directory / "lastclaim.sqlite3").is_file()
            ):
                raise ValueError("Could not find a saved game. Check LASTCLAIM_DATA.")
            Store(directory).issue_recovery()
            return
        server = make_server(args.port, host=args.host)
    except (OSError, sqlite3.Error, ValueError) as exc:
        parser.exit(
            1,
            f"Could not open the game: {exc}\nCheck the port and save directory. See docs/HOSTING.md.\n",
        )
    with server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"\nThe Last Claim\nOpen {url}\nSave: {server.store.path}")
        if args.host:
            print(
                "Private hosting on. Friends use your LAN or Tailscale IPv4 address and an invitation."
            )
            try:
                addresses = socket.gethostbyname_ex(socket.gethostname())[2]
            except OSError:
                addresses = []
            for ip in sorted(set(addresses)):
                if private(ip):
                    print(f"  http://{ip}:{server.server_port}/")
            print(
                "Use ipconfig to find additional addresses. Never forward this port to the internet."
            )
        print("Keep this terminal open. Press Ctrl+C to stop.", flush=True)
        if not args.no_browser:
            threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped. Completed turns are saved.")


if __name__ == "__main__":
    main()
