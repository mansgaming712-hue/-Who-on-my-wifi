"""Local web dashboard. Binds to 127.0.0.1 only."""

from __future__ import annotations

import hmac
import json
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from typing import Callable

from . import __version__
from .classify import ICONS
from .i18n import STRINGS, T
from .models import ScanResult, safe_text
from .oui import normalize_mac
from .report import report_svg
from .store import Store

ALLOWED_HOSTS = ("127.0.0.1", "localhost")


class Dashboard:
    def __init__(
        self,
        scan_fn: Callable[[], ScanResult],
        store: Store | None,
        lang: str | None,
        interval: int = 60,
        on_new: Callable[[list], None] | None = None,
    ):
        self.scan_fn = scan_fn
        self.store = store
        self.forced_lang = lang
        self.interval = interval
        self.on_new = on_new
        self.token = secrets.token_urlsafe(24)
        self.result: ScanResult | None = None
        self.error = ""
        self.scanning = False
        self.lock = threading.Lock()
        self._wake = threading.Event()

    # scanning ------------------------------------------------------------
    def scan_now(self) -> None:
        with self.lock:
            if self.scanning:
                return
            self.scanning = True
        try:
            res = self.scan_fn()
            new = [d for d in res.devices if d.is_new]
            self.result, self.error = res, ""
            if new and self.on_new:
                self.on_new(new)
        except Exception as exc:  # shown in the UI
            self.error = str(exc)
        finally:
            self.scanning = False

    def loop(self) -> None:
        while True:
            self.scan_now()
            self._wake.wait(self.interval if self.interval > 0 else None)
            self._wake.clear()

    def trigger(self) -> None:
        self._wake.set()

    # state ---------------------------------------------------------------
    def state(self) -> dict:
        return {
            "version": __version__,
            "lang": self.forced_lang,
            "scanning": self.scanning,
            "error": self.error,
            "interval": self.interval,
            "result": self.result.to_dict() if self.result else None,
            "strings": STRINGS,
            "icons": ICONS,
            "now": time.time(),
        }


def make_handler(dash: Dashboard):
    page = (resources.files("whosonmywifi") / "static" / "index.html").read_text(encoding="utf-8")

    class Handler(BaseHTTPRequestHandler):
        server_version = "whos-on-my-wifi"

        def log_message(self, *args):  # keep the terminal clean
            pass

        def _host_ok(self) -> bool:
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]")
            return host in ALLOWED_HOSTS

        def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; img-src 'self' data:;"
                " frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
            )
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code=200):
            self._send(code, json.dumps(obj).encode(), "application/json; charset=utf-8")

        def do_GET(self):
            if not self._host_ok():
                return self._send(403, b"forbidden", "text/plain")
            path = self.path.split("?")[0]
            if path in ("/", "/index.html"):
                html = page.replace("__TOKEN__", dash.token)
                return self._send(200, html.encode(), "text/html; charset=utf-8")
            if path == "/api/state":
                return self._json(dash.state())
            if path == "/api/report.svg":
                if not dash.result:
                    return self._send(404, b"no scan yet", "text/plain")
                lang = "id" if "lang=id" in self.path else "en"
                story = "story=1" in self.path
                svg = report_svg(dash.result, T(lang), story=story).encode()
                name = "wifi-report-story.svg" if story else "wifi-report-card.svg"
                return self._send(200, svg, "image/svg+xml", {"Content-Disposition": f'inline; filename="{name}"'})
            self._send(404, b"not found", "text/plain")

        def do_POST(self):
            token = self.headers.get("X-Token") or ""
            if not self._host_ok() or not hmac.compare_digest(token.encode(), dash.token.encode()):
                return self._send(403, b"forbidden", "text/plain")
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                return self._json({"ok": False, "error": "bad length"}, 400)
            if not 0 <= length <= 10_000:
                return self._json({"ok": False, "error": "too large"}, 413)
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
            except ValueError:
                return self._json({"ok": False, "error": "bad json"}, 400)
            if not isinstance(body, dict):
                return self._json({"ok": False, "error": "bad json"}, 400)
            path = self.path.split("?")[0]
            if path == "/api/scan":
                dash.trigger()
                return self._json({"ok": True})
            if path == "/api/known":
                if dash.store is None:
                    return self._json({"ok": False, "error": "demo mode"}, 400)
                try:
                    mac = normalize_mac(str(body.get("mac", "")))
                except ValueError:
                    return self._json({"ok": False, "error": "bad mac"}, 400)
                name = safe_text(body.get("name", ""), 60)
                if name:
                    dash.store.add_known(mac, name)
                else:
                    dash.store.remove_known(mac)
                dash.store.save()
                if dash.result:
                    for d in dash.result.devices:
                        if d.mac == mac:
                            d.label = name
                return self._json({"ok": True})
            self._send(404, b"not found", "text/plain")

    return Handler


def serve(dash: Dashboard, port: int = 8787, open_browser: bool = True) -> tuple[ThreadingHTTPServer, str]:
    httpd = ThreadingHTTPServer(("127.0.0.1", port), make_handler(dash))
    url = f"http://127.0.0.1:{httpd.server_address[1]}/"
    threading.Thread(target=dash.loop, daemon=True).start()
    if open_browser:
        try:
            import webbrowser

            webbrowser.open(url)
        except Exception:
            pass
    return httpd, url
