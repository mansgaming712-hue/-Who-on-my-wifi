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
from .auth import Session, Sessions, UserStore, audit
from .classify import ICONS
from .i18n import STRINGS, T
from .models import ScanResult, safe_text
from .oui import normalize_mac
from .report import report_svg
from .store import Store

ALLOWED_HOSTS = ("127.0.0.1", "localhost")
COOKIE = "wifiwho_sid"


class Dashboard:
    def __init__(
        self,
        scan_fn: Callable[[], ScanResult],
        store: Store | None,
        lang: str | None,
        interval: int = 60,
        on_new: Callable[[list], None] | None = None,
        users: UserStore | None = None,
    ):
        self.scan_fn = scan_fn
        self.store = store
        self.forced_lang = lang
        self.interval = interval
        self.on_new = on_new
        # Business mode: a UserStore means every page except the login needs a session. None = home mode, no login.
        self.users = users
        self.sessions = Sessions()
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
            "business": self.users is not None,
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

        def _json(self, obj, code=200, extra: dict | None = None):
            self._send(code, json.dumps(obj).encode(), "application/json; charset=utf-8", extra)

        def _client(self) -> str:
            return str(self.client_address[0])

        def _sid(self) -> str:
            for part in (self.headers.get("Cookie") or "").split(";"):
                k, _, v = part.strip().partition("=")
                if k == COOKIE:
                    return v
            return ""

        def _session(self) -> Session | None:
            if dash.users is None:
                return None
            s = dash.sessions.get(self._sid())
            if s is None:
                return None
            dash.users.refresh()
            role = dash.users.role_of(s.user, since=s.created)
            if not role:  # the account was removed or its password changed: its sessions end too
                dash.sessions.end(self._sid())
                return None
            s.role = role  # a role changed with `wifiwho users` applies at once
            return s

        def _allowed(self, role: str = "viewer") -> bool:
            """Home mode: always. Business mode: a live session, and admin for admin-only actions."""
            if dash.users is None:
                return True
            s = self._session()
            return bool(s and (role == "viewer" or s.role == "admin"))

        def _who(self) -> str:
            s = self._session()
            return s.user if s else ""

        def do_GET(self):
            if not self._host_ok():
                return self._send(403, b"forbidden", "text/plain")
            path = self.path.split("?")[0]
            if path in ("/", "/index.html"):
                html = page.replace("__TOKEN__", dash.token)
                return self._send(200, html.encode(), "text/html; charset=utf-8")
            if path == "/api/session":
                s = self._session()
                pre = {lg: {k: STRINGS[lg][k] for k in ("tagline", "ethics")} for lg in STRINGS}  # shown on the sign-in page
                return self._json(
                    {
                        "business": dash.users is not None,
                        "user": s.user if s else "",
                        "role": s.role if s else "",
                        "lang": dash.forced_lang,
                        "strings": pre,
                    }
                )
            if path in ("/api/state", "/api/report.svg") and not self._allowed():
                return self._json({"ok": False, "error": "login"}, 401)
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
            if path == "/api/login":
                return self._login(body)
            if path == "/api/logout":
                s = self._session()
                if s:
                    dash.sessions.end(self._sid())
                    audit("logout", s.user, self._client())
                return self._json({"ok": True}, extra={"Set-Cookie": f"{COOKIE}=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0"})
            if path in ("/api/scan", "/api/known") and not self._allowed("viewer"):
                return self._json({"ok": False, "error": "login"}, 401)
            if path == "/api/scan":
                dash.trigger()
                if dash.users is not None:
                    audit("scan_requested", self._who(), self._client())
                return self._json({"ok": True})
            if path == "/api/known":
                if not self._allowed("admin"):
                    if dash.users is not None:
                        audit("denied", self._who(), self._client(), action="label")
                    return self._json({"ok": False, "error": "admin only"}, 403)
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
                if dash.users is not None:
                    audit("label_set" if name else "label_removed", self._who(), self._client(), mac=mac, name=name)
                if dash.result:
                    for d in dash.result.devices:
                        if d.mac == mac:
                            d.label = name
                return self._json({"ok": True})
            self._send(404, b"not found", "text/plain")

        def _login(self, body: dict):
            if dash.users is None:
                return self._json({"ok": False, "error": "no login in home mode"}, 400)
            user = str(body.get("user", ""))[:64].strip().lower()
            password = str(body.get("password", ""))
            key = f"{self._client()}|{user}"
            wait = dash.sessions.locked(key)
            if wait:
                audit("login_locked", user, self._client())
                return self._json({"ok": False, "error": "locked", "retry": wait}, 429, {"Retry-After": str(wait)})
            dash.users.refresh()
            role = dash.users.check(user, password)
            if not role:
                dash.sessions.failed(key)
                audit("login_failed", user, self._client())
                return self._json({"ok": False, "error": "bad_login"}, 401)
            dash.sessions.succeeded(key)
            old = self._sid()
            if old:
                dash.sessions.end(old)
            sid = dash.sessions.create(user, role)
            audit("login", user, self._client(), role=role)
            cookie = f"{COOKIE}={sid}; HttpOnly; SameSite=Strict; Path=/; Max-Age=43200"
            return self._json({"ok": True, "user": user, "role": role}, extra={"Set-Cookie": cookie})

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
