"""A web server for a page on this machine: the notes window here, and Titrate's dashboard. It listens on this machine
only, serves its own few files, and answers with JSON.

Any web page can send requests to a port on this machine, and so can other users of it. So every answer needs the token
that only the opened page has, and requests must name this server as their host and origin. The address given to the
browser holds a code and not the token, because other users can see a program's arguments. The code works once, for a short
time, and only over a connection of the user who started this.
"""

from __future__ import annotations

import contextlib
import hmac
import http.client
import json
import os
import secrets
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
import traceback
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from ..files import cache_dir, write_atomic
from .window import in_wsl

IDLE = 30 * 60       # an open page asks at least once a minute, so this long without one means that it was closed
CODE_SECONDS = 120
MAX_BODY = 512 * 1024
STATIC = Path(__file__).with_name("static")
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".svg": "image/svg+xml", ".woff2": "font/woff2"}
HEADERS = {
    "Content-Security-Policy": ("default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self'; "
                                "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cache-Control": "no-store",
}


@dataclass(frozen=True)
class Page:
    """What differs between the programs that show a page."""

    name: str        # as people know the program
    command: str     # what opens the page
    port: int        # always the same when it is free, so that the browser remembers the page's own choices
    record: str      # the file in the cache folder, where an uninstall always takes it along, that says how to reach it
    folders: tuple[Path, ...] = field(default=())   # its own files; they come before the shared ones


class Refused(Exception):
    """Something the page asked for that cannot be done, in words for the user."""

    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


def text(data: dict, name: str, most: int = 200) -> str:
    value = data.get(name, "")
    if not isinstance(value, str) or len(value) > most:
        raise Refused(f"{name} must be text of up to {most} characters")
    return value


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128   # a page asks for all its files at once, and the usual 5 would refuse some of them
    allow_reuse_address = os.name != "nt"   # on Windows it would let another program take over the port

    def __init__(self, page: Page, api, port: int | None = None) -> None:
        """api: has `routes`, {(method, path): what answers it}, and `warm`, run once in the background. Paths below /page/
        are this server's own."""
        self.page, self.api, self.token, self.codes, self.lock = page, api, secrets.token_urlsafe(32), {}, threading.Lock()
        self.last = time.monotonic()
        self.files = {"/" + p.name: (p.read_bytes(), TYPES[p.suffix]) for folder in (STATIC, *page.folders)
                      for p in folder.iterdir() if p.suffix in TYPES}
        self.files["/"] = self.files.pop("/index.html")
        super().__init__(("127.0.0.1", page.port if port is None else port), Handler)
        self.hosts = {f"{name}:{self.server_port}" for name in ("127.0.0.1", "localhost")}

    def server_bind(self) -> None:
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def handle_error(self, request, client_address) -> None:
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):   # a closed page is not a problem
            super().handle_error(request, client_address)

    def new_code(self) -> str:
        code, now = secrets.token_urlsafe(24), time.monotonic()
        with self.lock:
            self.codes = {c: end for c, end in self.codes.items() if end > now}
            self.codes[code] = now + CODE_SECONDS
        return code

    def use_code(self, code) -> bool:
        with self.lock:
            return isinstance(code, str) and self.codes.pop(code, 0) > time.monotonic()

    def address(self) -> str:
        return f"http://127.0.0.1:{self.server_port}/#enter={self.new_code()}"

    def stop_when_idle(self, idle: float = IDLE) -> None:
        step, seen = min(30.0, idle), time.monotonic()
        while time.monotonic() - self.last < idle:
            time.sleep(step)
            if time.monotonic() - seen > step + 60:   # the computer slept, and so did the page
                self.last = time.monotonic()
            seen = time.monotonic()
        self.shutdown()


def _owners(ip: str, port: int, to: int) -> set[int]:
    """The users with an open connection from this address to our port, as Linux lists them."""
    def end(address: str, number: int) -> str:
        return f"{struct.unpack('=I', socket.inet_aton(address))[0]:08X}:{number:04X}"

    found = set()
    for name in ("tcp", "tcp6"):   # a program may also reach us over an IPv6 socket
        with contextlib.suppress(OSError):
            for line in Path("/proc/net", name).read_text().splitlines()[1:]:
                part = line.split()
                if part[1].endswith(end(ip, port)) and part[2].endswith(end("127.0.0.1", to)) and part[3] == "01":
                    found.add(int(part[7]))
    return found


def same_user(ip: str, port: int, to: int) -> bool:
    """Whether the program that connected from this address belongs to the user who runs this server, or to root."""
    if os.name == "nt":   # Windows shows a program's arguments to its own user only
        return True
    if sys.platform == "linux":
        # the browser of Windows comes into WSL through a program of root, or straight from outside
        return _owners(ip, port, to) <= {os.getuid(), 0} if in_wsl() else bool(_owners(ip, port, to) & {os.getuid(), 0})
    lsof = shutil.which("lsof", path=f"{os.defpath}:/usr/sbin:/usr/bin")
    if lsof is None:
        return False
    try:
        done = subprocess.run([lsof, "-nP", "-a", "-u", str(os.getuid()), f"-iTCP:{port}", "-Fn"], capture_output=True, text=True,
                              timeout=10)
    except (OSError, subprocess.SubprocessError):
        return False
    return f"n{ip}:{port}->127.0.0.1:{to}" in done.stdout.splitlines()


class Handler(BaseHTTPRequestHandler):
    server: Server
    timeout = 15
    server_version, sys_version = "page", ""

    def log_message(self, format, *args) -> None:
        pass

    def _answer(self, status: int, body: bytes, kind: str = "application/json") -> None:
        self.send_response(status)
        for name, value in {**HEADERS, "Content-Type": kind, "Content-Length": str(len(body))}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, data) -> None:
        self._answer(status, json.dumps(data).encode())

    def _local(self) -> bool:
        """Whether the request names this server, as the page itself does. A name that someone else's DNS points at this
        machine is refused, and so is a request that another site's page makes."""
        origin = self.headers.get("Origin")
        return (self.headers.get("Host", "").lower() in self.server.hosts
                and (origin is None or urlsplit(origin).scheme == "http" and urlsplit(origin).netloc in self.server.hosts)
                and self.headers.get("Sec-Fetch-Site", "none") in ("none", "same-origin"))

    def _known(self) -> bool:
        return hmac.compare_digest(self.headers.get("X-Page-Token", "").encode(), self.server.token.encode())

    def do_GET(self) -> None:
        url = urlsplit(self.path)
        if not self._local():
            self._json(403, {"error": "This page can only be used from this machine."})
        elif url.path in self.server.files:
            self._answer(200, *self.server.files[url.path])
        elif url.path == "/favicon.ico":
            self._answer(200, *self.server.files["/logo.svg"])
        else:
            self._call("GET", url.path, dict(parse_qsl(url.query, keep_blank_values=True)))

    def do_POST(self) -> None:
        length = self.headers.get("Content-Length", "")
        # read first, whoever asks: Windows drops the connection, and the answer with it, when something is left unread
        size = int(length) if length.isdigit() else 0
        body, left = b"", min(size, 16 * MAX_BODY)
        while left and (part := self.rfile.read(min(left, MAX_BODY))):
            body, left = part, left - len(part)   # whole when it is short enough to be used
        if not self._local():
            return self._json(403, {"error": "This page can only be used from this machine."})
        if self.headers.get_content_type() != "application/json" or not length.isdigit():
            return self._json(415, {"error": "Send JSON."})
        if int(length) > MAX_BODY:
            return self._json(413, {"error": "That is too long to save."})
        try:
            data = json.loads(body)
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, dict):
            return self._json(400, {"error": "Send a JSON object."})
        path = urlsplit(self.path).path
        if path == "/page/enter":
            if not same_user(*self.client_address, self.server.server_port):   # and the code still works for its owner
                return self._json(403, {"error": f"Only the user who started {self.server.page.name} can open this."})
            ok = self.server.use_code(data.get("code"))
            return self._json(200, {"token": self.server.token}) if ok else self._json(403, {"error": "This link was used already."})
        if path == "/page/hello":   # asked before anyone trusts this port with the token, so without one
            return self._json(200, {"proof": proof(self.server.token, str(data.get("nonce", ""))[:100])})
        self._call("POST", path, data)

    def _call(self, method: str, path: str, data: dict) -> None:
        if not self._known():
            return self._json(401, {"error": f"Open this page with: {self.server.page.command}"})
        self.server.last = time.monotonic()
        if (method, path) == ("POST", "/page/code"):
            return self._json(200, {"code": self.server.new_code()})
        if (method, path) == ("POST", "/page/stop"):
            self._json(200, {})
            return threading.Thread(target=self.server.shutdown, daemon=True).start()
        work = self.server.api.routes.get((method, path))
        if work is None:
            return self._json(404, {"error": "There is nothing here."})
        try:
            self._json(200, work(data))
        except Refused as exc:
            self._json(exc.status, {"error": str(exc)})
        except ConnectionError:
            raise
        except Exception as exc:
            traceback.print_exc()
            self._json(500, {"error": f"{self.server.page.name} ran into a problem ({type(exc).__name__}). The terminal shows more."})


def _record(page: Page) -> Path:
    return cache_dir() / page.record


def proof(token: str, nonce: str) -> str:
    """What only a program that knows the token can answer."""
    return hmac.new(token.encode(), f"page {nonce}".encode(), "sha256").hexdigest()


def running(page: Page, state: str | None = None) -> str | None:
    """The address of this page when it is open already, with a new code in it. When it was started in another state than
    the one given, such as other settings, it is stopped, so that a new one can take its place."""
    try:
        known = json.loads(_record(page).read_text(encoding="utf-8"))
        base, token = f"http://127.0.0.1:{int(known['port'])}", str(known["token"])

        def ask(path: str, data: dict, **headers: str) -> dict:
            request = urllib.request.Request(base + path, json.dumps(data).encode(), {"Content-Type": "application/json", **headers})
            # no proxy: the token must not leave this machine
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=3) as answer:
                return json.loads(answer.read())

        nonce = secrets.token_urlsafe(24)
        if not hmac.compare_digest(str(ask("/page/hello", {"nonce": nonce})["proof"]).encode(), proof(token, nonce).encode()):
            return None   # the page has gone, and another program has its port now
        key = {"X-Page-Token": token}
        if state is not None and known.get("state") != state:
            ask("/page/stop", {}, **key)
            for _ in range(60):   # until its port is free again
                with socket.socket() as s:
                    s.settimeout(0.5)
                    if s.connect_ex(("127.0.0.1", int(known["port"]))):
                        break
                time.sleep(0.05)
            return None
        return f"{base}/#enter={ask('/page/code', {}, **key)['code']}"
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, AttributeError):   # also when another program has the port now
        return None


def start(page: Page, api, port: int | None = None) -> Server:
    """A server on the usual port, or on any free one when that is taken and no port was asked for."""
    try:
        return Server(page, api, port)
    except OSError:
        if port is not None:
            raise
        return Server(page, api, 0)


def serve(server: Server, ready: Callable[[], None] = lambda: None) -> None:
    """Answer until Ctrl+C, or until the page has been closed for a while. ready runs beside it: a browser in the terminal
    only returns when it is closed, and until then it wants answers."""
    record = json.dumps({"port": server.server_port, "token": server.token, "state": getattr(server.api, "state", None)})
    file = _record(server.page)
    file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    write_atomic(file, record)   # readable by this user only
    threading.Thread(target=server.stop_when_idle, name="page-idle", daemon=True).start()
    threading.Thread(target=server.api.warm, name="page-warm", daemon=True).start()
    threading.Thread(target=ready, name="page-ready", daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        with contextlib.suppress(OSError):
            if file.read_text(encoding="utf-8") == record:   # another one may have started since
                file.unlink()
