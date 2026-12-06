"""Web dashboard. Binds to 127.0.0.1 by default.

Opening it to other computers on the network is opt-in and only in business mode with HTTPS: ``lan_server()``
binds to this computer's own private LAN address with the TLS certificate and key the owner provides, and refuses
anything else (no login, no certificate, a public address). Everyone else reaches it through an SSH tunnel."""

from __future__ import annotations

import hmac
import ipaddress
import json
import secrets
import ssl
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from typing import Callable
from urllib.parse import unquote

from . import __version__
from .auth import Session, Sessions, UserStore, audit
from .classify import ICONS
from .i18n import STRINGS, T
from .models import Device, ScanResult, safe_text
from .oui import normalize_mac
from .pingwatch import PingWatch
from .report import report_svg
from .store import Store

ALLOWED_HOSTS = ("127.0.0.1", "localhost")
PRESETS = ("home", "kos", "office")
TRACE_GAP = 20.0
TOPOLOGY_GAP = 30.0  # the Topology view reads the switches at most this often
MAX_HISTORY_HOURS = 24 * 31
COOKIE = "wifiwho_sid"
# A TLS handshake or a request that stalls longer than this frees its thread (only matters when open to the LAN).
REQUEST_TIMEOUT = 30


class Dashboard:
    def __init__(
        self,
        scan_fn: Callable[[], ScanResult],
        store: Store | None,
        lang: str | None,
        interval: int = 60,
        on_new: Callable[[list], None] | None = None,
        users: UserStore | None = None,
        history_fn: Callable[[int, str], dict | None] | None = None,
        sites_fn: Callable[[int], list | None] | None = None,
        path_fn: Callable[[str], dict] | None = None,
        identify_fn: Callable[[str, Device | None], dict] | None = None,
        preset: str = "home",
        extra_rooms: tuple[str, ...] = (),
        ping: PingWatch | None = None,
        topology_fn: Callable[[], list[dict]] | None = None,
        topology_note: str = "",
        sensors_fn: Callable[[], list[dict] | None] | None = None,
        metrics_fn: Callable[[], tuple[list[dict], list[dict]] | None] | None = None,
        site_name: str = "local",
        metrics_token: str = "",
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
        # History view: hours -> overview dict, or None when no history has been recorded. None = not available.
        self.history_fn = history_fn
        # Sites view (multi-site): hours -> one row per site from the central history, or None. None = not available.
        self.sites_fn = sites_fn
        # Path view: runs only when someone presses "Trace the path"; at most one at a time, not more than every 20 s.
        self.path_fn = path_fn
        # After a trace: which box the router and the modem/ONT hops are (ontdetect, read-only, no login).
        self.identify_fn = identify_fn
        self.path: dict | None = None
        self.tracing = False
        self._last_trace = 0.0
        self.preset = preset if preset in PRESETS else "home"
        # Live ping in the Path view: a fixed list of services, one round per call to /api/ping, at most once a second.
        self.ping = ping
        self.extra_rooms = extra_rooms
        # Topology view: reads the configured switches (read-only SNMP) when asked, at most every 30 s, one at a time.
        # topology_note says why it's off ("not_configured", "no_community", "config_error") when topology_fn is None.
        self.topology_fn = topology_fn
        self.topology_note = topology_note
        # Sensors card: each sensor's latest check, read from the monitor's history. None = no history file.
        self.sensors_fn = sensors_fn
        # /metrics for Prometheus: this dashboard's scan as site_name, plus every site and sensor in the monitor's
        # history (metrics_fn: (latest_scans, latest_sensors) or None). In business mode it needs a session or
        # "Authorization: Bearer <metrics_token>" (WHOSONMYWIFI_METRICS_TOKEN); with no token, only a session.
        self.metrics_fn = metrics_fn
        self.site_name = site_name or "local"
        self.metrics_token = metrics_token
        self.topo_switches: list[dict] | None = None
        self.topo_at = 0.0
        self.topo_error = ""
        self.topo_reading = False
        self._last_topo = 0.0
        # Set by lan_server(): the LAN address the dashboard answers on, and HTTPS on (cookies get "Secure").
        self.hosts: tuple[str, ...] = ALLOWED_HOSTS
        self.secure = False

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

    def trace(self) -> bool:
        """Start one path trace in the background. False when one is running or the last one was under 20 s ago."""
        if self.path_fn is None:
            return False
        with self.lock:
            if self.tracing or time.time() - self._last_trace < TRACE_GAP:
                return False
            self.tracing, self._last_trace = True, time.time()
        gateway = self.result.gateway if self.result else ""
        known = {d.ip: d for d in self.result.devices} if self.result else {}
        fn, ident = self.path_fn, self.identify_fn

        def run() -> None:
            try:
                path = fn(gateway)
                if ident is not None:
                    from .ontdetect import boxes

                    for hop in boxes(path.get("hops", [])):
                        try:
                            hop["device"] = ident(hop["ip"], known.get(hop["ip"]))
                        except Exception:
                            hop["device"] = {"detected": False}
                self.path = path
            except Exception:
                self.path = {"hops": [], "tool": "", "error": "path_failed", "at": time.time()}
            finally:
                self.tracing = False

        threading.Thread(target=run, daemon=True).start()
        return True

    def read_topology(self) -> bool:
        """Read the switches in the background. False when not configured, already reading, or read under 30 s ago."""
        if self.topology_fn is None:
            return False
        with self.lock:
            if self.topo_reading or time.time() - self._last_topo < TOPOLOGY_GAP:
                return False
            self.topo_reading, self._last_topo = True, time.time()
        fn = self.topology_fn

        def run() -> None:
            try:
                self.topo_switches, self.topo_error = fn(), ""
                self.topo_at = time.time()
            except Exception:
                self.topo_error = "failed"
            finally:
                self.topo_reading = False

        threading.Thread(target=run, daemon=True).start()
        return True

    def topology(self) -> dict:
        from .topology import build

        res = self.result.to_dict() if self.result else None
        graph = None
        if self.topo_switches is not None:
            graph = build(self.topo_switches, res, demo=bool(res and res.get("demo")))
        return {
            "available": self.topology_fn is not None,
            "reason": "" if self.topology_fn is not None else self.topology_note,
            "reading": self.topo_reading,
            "at": self.topo_at or None,
            "error": self.topo_error,
            "graph": graph,
        }

    def rooms(self) -> list[str]:
        names = set(self.extra_rooms)
        if self.store is not None:
            names.update(self.store.rooms.values())
        if self.result:
            names.update(d.room for d in self.result.devices if d.room)
        return sorted(names, key=lambda r: (len(r), r.lower()))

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
            "preset": self.preset,
            "rooms": self.rooms(),
            "history": self.history_fn is not None,
            "sites": self.sites_fn is not None,
            "sensors": self.sensors_fn is not None,
            "path": self.path,
            "tracing": self.tracing,
            "can_trace": self.path_fn is not None,
            "can_ping": self.ping is not None,
            "ping_more": sum(1 for t in self.ping.targets if t.group == "more") if self.ping else 0,
        }


def make_handler(dash: Dashboard):
    page = (resources.files("whosonmywifi") / "static" / "index.html").read_text(encoding="utf-8")

    class Handler(BaseHTTPRequestHandler):
        server_version = "whos-on-my-wifi"

        timeout = REQUEST_TIMEOUT

        def log_message(self, *args):  # keep the terminal clean
            pass

        def _cookie(self, value: str, max_age: int) -> str:
            secure = "; Secure" if dash.secure else ""
            return f"{COOKIE}={value}; HttpOnly; SameSite=Strict; Path=/; Max-Age={max_age}{secure}"

        def _host_ok(self) -> bool:
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]")
            return host in dash.hosts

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

        def _metrics(self):
            from .metrics import CONTENT_TYPE, render

            if dash.users is not None and not self._allowed():
                auth = self.headers.get("Authorization") or ""
                given = auth[7:].strip() if auth[:7].lower() == "bearer " else ""
                if not (dash.metrics_token and given and hmac.compare_digest(given.encode(), dash.metrics_token.encode())):
                    return self._send(401, b"login or bearer token needed\n", "text/plain", {"WWW-Authenticate": "Bearer"})
            hist = dash.metrics_fn() if dash.metrics_fn else None
            scans, sensors = hist if hist is not None else ([], [])
            body = render(dash.site_name, dash.result, scans, sensors).encode()
            return self._send(200, body, CONTENT_TYPE)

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
            if path in ("/api/state", "/api/report.svg", "/api/history", "/api/sites", "/api/topology", "/api/sensors") and not self._allowed():  # fmt: skip
                return self._json({"ok": False, "error": "login"}, 401)
            if path == "/metrics":
                return self._metrics()
            if path == "/api/sensors":
                rows = dash.sensors_fn() if dash.sensors_fn else None
                return self._json({"available": rows is not None, "sensors": rows or []})
            if path == "/api/state":
                return self._json(dash.state())
            if path == "/api/topology":
                return self._json(dash.topology())
            if path in ("/api/history", "/api/sites"):
                hours, site = 24, ""
                for part in self.path.partition("?")[2].split("&"):
                    k, _, v = part.partition("=")
                    if k == "hours" and v.isdigit():
                        hours = min(MAX_HISTORY_HOURS, max(1, int(v[:5])))
                    elif k == "site":
                        site = safe_text(unquote(v), 60)
                if path == "/api/sites":
                    rows = dash.sites_fn(hours) if dash.sites_fn else None
                    return self._json({"available": rows is not None, "hours": hours, "sites": rows or []})
                data = dash.history_fn(hours, site) if dash.history_fn else None
                return self._json({"available": data is not None, "hours": hours, "site": site, **(data or {})})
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
                return self._json({"ok": True}, extra={"Set-Cookie": self._cookie("", 0)})
            if path in ("/api/scan", "/api/known", "/api/path", "/api/ping", "/api/room", "/api/topology") and not self._allowed(
                "viewer"
            ):
                return self._json({"ok": False, "error": "login"}, 401)
            if path == "/api/scan":
                dash.trigger()
                if dash.users is not None:
                    audit("scan_requested", self._who(), self._client())
                return self._json({"ok": True})
            if path == "/api/path":
                started = dash.trace()
                if started and dash.users is not None:
                    audit("path_traced", self._who(), self._client())
                return self._json({"ok": started, "error": "" if started else "busy"}, 200 if started else 429)
            if path == "/api/topology":
                started = dash.read_topology()
                if started and dash.users is not None:
                    audit("topology_read", self._who(), self._client())
                return self._json({"ok": started, "error": "" if started else "busy"}, 200 if started else 429)
            if path == "/api/ping":
                return self._ping(body)
            if path == "/api/room":
                return self._room(body)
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

        def _ping(self, body: dict):
            """One round of live ping (if it's due) and the latest numbers. Only the fixed services in pingwatch.TARGETS."""
            watch = dash.ping
            if watch is None:
                return self._json({"ok": False, "error": "not available"}, 404)
            more = body.get("more", False)
            if not isinstance(more, bool):
                return self._json({"ok": False, "error": "bad more"}, 400)
            if dash.users is not None and watch.idle_for() > 60:
                audit("ping_started", self._who(), self._client())
            watch.tick(("main", "more") if more else ("main",))
            return self._json(dict(watch.snapshot(), ok=True))

        def _room(self, body: dict):
            if not self._allowed("admin"):
                if dash.users is not None:
                    audit("denied", self._who(), self._client(), action="room")
                return self._json({"ok": False, "error": "admin only"}, 403)
            if dash.store is None:
                return self._json({"ok": False, "error": "demo mode"}, 400)
            try:
                mac = normalize_mac(str(body.get("mac", "")))
            except ValueError:
                return self._json({"ok": False, "error": "bad mac"}, 400)
            room = safe_text(body.get("room", ""), 40)
            dash.store.set_room(mac, room)
            dash.store.save()
            if dash.users is not None:
                audit("room_set" if room else "room_removed", self._who(), self._client(), mac=mac, room=room)
            if dash.result:
                for d in dash.result.devices:
                    if d.mac == mac:
                        d.room = room
            return self._json({"ok": True})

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
            return self._json({"ok": True, "user": user, "role": role}, extra={"Set-Cookie": self._cookie(sid, 43200)})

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


class _LanServer(ThreadingHTTPServer):
    # Open to the network, so cap how many connections are handled at once; more are closed straight away.
    _slots = threading.BoundedSemaphore(64)

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        super().process_request(request, client_address)

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()

    def handle_error(self, request, client_address):
        """A client that isn't speaking TLS, or drops the connection, is not worth a traceback in the terminal."""
        import sys

        if isinstance(sys.exc_info()[1], (ssl.SSLError, OSError)):
            return
        super().handle_error(request, client_address)


class LanError(ValueError):
    """Why the dashboard won't open to the LAN. ``args[0]`` is an i18n key."""


def tls_context(cert: str, key: str) -> ssl.SSLContext:
    """Server TLS from the owner's own certificate and key files (TLS 1.2 or newer). Raises LanError."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    try:
        ctx.load_cert_chain(certfile=cert, keyfile=key)
    except (OSError, ssl.SSLError, ValueError):
        raise LanError("lan_cert_bad") from None  # the message never includes file contents
    return ctx


def lan_address(ip: str) -> str:
    """The address to listen on: this computer's own address, and only a private (home/office) one."""
    try:
        addr = ipaddress.IPv4Address(ip)
    except ValueError:
        raise LanError("lan_no_address") from None
    from .netinfo import HOME_RANGES

    if not any(addr in net for net in HOME_RANGES):
        raise LanError("lan_not_private")
    return str(addr)


def lan_server(dash: Dashboard, ip: str, port: int, cert: str, key: str) -> tuple[ThreadingHTTPServer, str]:
    """Open the dashboard to the local network: business mode and HTTPS only. Raises LanError."""
    if dash.users is None:
        raise LanError("lan_needs_business")
    if not (cert and key):
        raise LanError("lan_needs_tls")
    host = lan_address(ip)
    ctx = tls_context(cert, key)
    httpd = _LanServer((host, port), make_handler(dash))
    # The handshake runs in each request's own thread (with REQUEST_TIMEOUT), so a client that stalls can't block others.
    httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True, do_handshake_on_connect=False)
    dash.hosts = (host,)
    dash.secure = True
    threading.Thread(target=dash.loop, daemon=True).start()
    return httpd, f"https://{host}:{httpd.server_address[1]}/"
