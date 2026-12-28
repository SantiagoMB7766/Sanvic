"""Loopback-only review session. No directory serving, CORS or request logging."""
from collections.abc import Callable
import hmac
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
from pathlib import Path
import re
import secrets
from socketserver import TCPServer
import threading
import time

from .campaign import Campaign, Engine, Gate, encode, exclusive, load_json
from .review import InvalidReview, ReviewBook


_TYPES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}
_JSON = "application/json; charset=utf-8"
_POLICY = (
    "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src blob:; connect-src 'self'; base-uri 'none'; form-action 'none'; "
    "frame-ancestors 'none'; object-src 'none'"
)


class Session:
    """Owns the single browser lease; saves also require the exact row revision."""

    def __init__(self, book: ReviewBook, expires: int,
                 visible: Callable[[], None] | None = None) -> None:
        self.book = book
        self.expires = expires
        self.start = time.time()
        self.deadline = time.monotonic() + expires - self.start
        self.stop = threading.Event()
        self.exported = False
        self.tab = ""
        self.last = time.monotonic()
        self.key = secrets.token_urlsafe(32)
        self.visible = visible
        self.retry: Callable[[int], None] | None = None
        base = Path(__file__).parent
        self.assets = {url: ((base/name).read_bytes(), mime) for url, (name, mime) in _TYPES.items()}

    def check(self) -> None:
        if (self.stop.is_set() or not self.start <= time.time() < self.expires
                or time.monotonic() >= self.deadline):
            raise PermissionError
        try:
            self.book.c.check()
        except Exception as exc:
            self.stop.set()
            raise PermissionError from exc

    def dispatch(self, tab: str, message: dict) -> dict | bytes:
        self.check()
        now = time.monotonic()
        op = message["op"]
        if self.tab != tab:
            if op != "status" or (self.tab and now-self.last < 12):
                raise InvalidReview("Ya hay otra pestaña activa. Ciérrala y vuelve a abrir en 12 s.")
            self.tab = tab
        self.last = now
        book = self.book
        if op == "status":
            return book.status(self.expires)
        if op == "visible":
            if self.visible:
                self.visible()
                self.visible = None
            return {"ok": True}
        if op == "load":
            return book.load(message["i"])
        if op == "retry":
            i = message["i"]
            if not self.retry or book.c.status(i) != "error":
                raise InvalidReview("No hay un error de inferencia que se pueda reintentar.")
            self.retry(i)
            return {"ok": True}
        if op == "photo":
            return book.c.photo(message["i"])
        if op == "save":
            return book.save(message["i"], message["rev"], message["row"],
                             message["action"], message["active_ms"])
        if op == "hold":
            book.hold(message["i"])
        elif op == "export":
            book.export()
            self.exported = True
        elif op != "quit":
            raise InvalidReview("Operación desconocida.")
        self.stop.set()
        book.c.cancel.set()
        return {"ok": True}


def _handler(session: Session) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args) -> None:
            pass

        def setup(self) -> None:
            super().setup()
            self.connection.settimeout(4)

        def _one(self, header: str) -> str:
            values = self.headers.get_all(header, [])
            return values[0] if len(values) == 1 else ""

        def _host(self) -> str:
            return f"127.0.0.1:{self.server.server_port}"

        def _send(self, code: int, data: bytes, mime: str = _JSON) -> None:
            self.send_response(code)
            for name, value in {
                "Content-Type": mime, "Content-Length": str(len(data)),
                "Cache-Control": "no-store", "Content-Security-Policy": _POLICY,
                "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
                "Cross-Origin-Resource-Policy": "same-origin", "Referrer-Policy": "no-referrer",
                "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
            }.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            if self._one("Host") != self._host() or self.path not in session.assets:
                self._send(404, b"")
                return
            self._send(200, *session.assets[self.path])

        def do_POST(self) -> None:
            key, tab = self._one("X-Session"), self._one("X-Tab")
            if (self.path != "/api" or self._one("Host") != self._host()
                    or self._one("Origin") != "http://" + self._host()
                    or not key.isascii() or not hmac.compare_digest(key, session.key)
                    or not re.fullmatch(r"[a-zA-Z0-9-]{16,80}", tab)):
                self._send(403, encode({"error": "Acceso local no válido."}))
                return
            try:
                length = self._one("Content-Length")
                if (self._one("Content-Type").split(";")[0] != "application/json"
                        or "Transfer-Encoding" in self.headers
                        or not re.fullmatch(r"[1-9][0-9]{0,6}", length)
                        or int(length) > 4 * 2**20):
                    raise ValueError
                data = self.rfile.read(int(length))
                if len(data) != int(length):
                    raise ValueError
                msg = load_json(data)
                result = session.dispatch(tab, msg)
                if not session.stop.is_set():
                    session.check()
            except PermissionError:
                self._send(410, encode({"error": "Acceso vencido o retenido."}))
            except InvalidReview as exc:
                self._send(409, encode({"error": str(exc)}))
            except (TypeError, ValueError, KeyError, RecursionError, OverflowError):
                self._send(400, encode({"error": "Datos incompatibles. Conserva la última revisión."}))
            except Exception:
                self._send(503, encode({"error": "No se pudo completar. Comprueba la custodia local."}))
            else:
                if isinstance(result, bytes):
                    self._send(200, result, "image/png")
                else:
                    self._send(200, encode(result))

    return Handler


class _Server(HTTPServer):
    def server_bind(self) -> None:
        # HTTPServer normally resolves a host name even for numeric loopback.
        # No DNS, mDNS or configured host name is needed for this private UI.
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def handle_error(self, request, client_address) -> None:
        # Client disconnects must not spill request data to stderr.
        pass


def serve(campaign: Campaign, expires: int, ready: Callable[[str], None], *,
          factory: Callable[[Gate], Engine] | None = None,
          visible: Callable[[], None] | None = None,
          finished: Callable[[], None] | None = None) -> None:
    """Start an authenticated session for one campaign; acquire the writer lock first."""
    campaign.restrict_until(expires)
    with exclusive(campaign.path / ".editor.lock"):
        campaign.check()
        book = ReviewBook(campaign)
        if os.path.lexists(book.seal):
            if finished:
                finished()
            raise InvalidReview("Ya se verificó la entrega de este lote.")
        session = Session(book, expires, visible)
        session.check()
        worker = None

        def infer(retry: int | None) -> None:
            try:
                campaign.run(factory, lambda *_: None, retry=retry)
            except (BlockingIOError, InterruptedError):
                return
            except Exception:
                session.stop.set()

        def start(retry: int | None) -> None:
            nonlocal worker
            if worker and worker.is_alive():
                raise InvalidReview("La cola sigue activa. Reintenta al terminar las demás fotos.")
            worker = threading.Thread(target=infer, args=(retry,), daemon=True)
            worker.start()

        with _Server(("127.0.0.1", 0), _handler(session)) as server:
            server.timeout = 1.0
            try:
                if factory and any(campaign.prediction(i) is None for i in range(campaign.size)):
                    session.retry = start
                    start(None)
                ready(f"http://127.0.0.1:{server.server_port}/#{session.key}")
                while not session.stop.is_set():
                    session.check()
                    if time.monotonic()-session.last > 1200:
                        break
                    server.handle_request()
            finally:
                campaign.cancel.set()
                if worker:
                    worker.join(timeout=8)
                if finished and session.exported:
                    finished()
