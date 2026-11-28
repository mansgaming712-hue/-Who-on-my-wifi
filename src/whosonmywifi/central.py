"""Multi-site: each site's monitor (the agent) sends its scans to one central server.

- **Agent:** ``wifiwho monitor`` with a ``[central]`` section in its config. After every scan it sends that scan and its
  events over HTTPS, with a token from ``WHOSONMYWIFI_AGENT_TOKEN``. Scans the server didn't get are kept in memory
  (up to ``MAX_PENDING``) and sent with the next one. The agent only ever scans its own site's network.
- **Server:** ``wifiwho central serve``. Receives reports and writes them into its history database, which the
  dashboard's Sites and History views read. It never scans anything and never sends anything to the agents.

The server trusts nothing in a report: the site name comes from the token, not the body, and every field is checked
and cleaned (private IPv4 addresses only, valid MACs, known device types, finite numbers, limited sizes). Tokens are
random 256-bit values, shown once when made and stored only as SHA-256 hashes.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import math
import os
import secrets
import ssl
import tempfile
import threading
import time
import urllib.error
import urllib.request
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .classify import DEVICE_TYPES
from .history import EVENT_KINDS, Event, History
from .models import Device, ScanResult, safe_text
from .netinfo import HOME_RANGES, is_home_range
from .oui import normalize_mac
from .store import config_dir

AGENT_ENV = "WHOSONMYWIFI_AGENT_TOKEN"
MAX_BODY = 2_000_000
MAX_DEVICES = 4096
MAX_EVENTS = 500
MAX_PENDING = 50
MAX_SITE = 60
REPORT_PATH = "/api/agent/report"
FAIL_LIMIT = 20  # failed token checks per client address per FAIL_WINDOW before it gets 429
FAIL_WINDOW = 600.0
CONFIDENCE = ("high", "medium", "low", "")


class ReportError(ValueError):
    """A report the server won't accept. ``args[0]`` is a short reason sent back to the agent."""


# tokens --------------------------------------------------------------------------------------------------------------


def agents_path() -> Path:
    return config_dir() / "agents.json"


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8", "replace")).hexdigest()


def clean_site(name: str) -> str:
    return safe_text(" ".join(str(name or "").split()), MAX_SITE)


class AgentStore:
    """Site name -> hashed token, in ``agents.json`` (readable by the owner only). Re-read when the file changes."""

    def __init__(self, path: Path | None = None):
        self.path = path or agents_path()
        self.lock = threading.Lock()
        self.sites: dict[str, dict] = {}
        self._mtime = -1.0
        self.refresh()

    def refresh(self) -> None:
        try:
            mtime = self.path.stat().st_mtime
        except OSError:
            self.sites, self._mtime = {}, -1.0
            return
        if mtime == self._mtime:
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            sites = raw.get("sites") if isinstance(raw, dict) else None
            if not isinstance(sites, dict):
                raise ValueError("layout")
            clean = {}
            for name, rec in sites.items():
                h = rec.get("hash") if isinstance(rec, dict) else None
                if isinstance(h, str) and len(h) == 64 and clean_site(name):
                    clean[clean_site(name)] = {"hash": h, "created": float(rec.get("created") or 0)}
        except (OSError, ValueError, TypeError, AttributeError):
            clean = {}  # a damaged file lets no agent in, instead of letting every agent in
        with self.lock:
            self.sites, self._mtime = clean, mtime

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".agents.")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"sites": self.sites}, f, indent=1)
            os.replace(tmp, self.path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
        self._mtime = self.path.stat().st_mtime

    def add(self, site: str, replace: bool = False) -> str:
        """Make a new token for ``site`` and return it. It is never stored or shown again."""
        name = clean_site(site)
        if not name:
            raise ValueError("central_bad_site")
        if name in self.sites and not replace:
            raise ValueError("central_site_exists")
        token = secrets.token_urlsafe(32)
        self.sites[name] = {"hash": _hash(token), "created": time.time()}
        self.save()
        return token

    def remove(self, site: str) -> bool:
        name = clean_site(site)
        if name not in self.sites:
            return False
        del self.sites[name]
        self.save()
        return True

    def site_for(self, token: str) -> str:
        """The site this token belongs to, or "". Compares every stored hash in constant time."""
        if not token or len(token) > 200:
            return ""
        self.refresh()
        want = _hash(token)
        found = ""
        with self.lock:
            for name, rec in self.sites.items():
                if secrets.compare_digest(rec["hash"], want):
                    found = name
        return found


# the report ----------------------------------------------------------------------------------------------------------

_DEVICE_FIELDS = ("ip", "mac", "hostname", "label", "vendor", "device_type", "type_confidence", "rx_bps", "tx_bps", "rtt_ms")


def build_report(res: ScanResult, events: list[Event]) -> dict:
    """What an agent sends: the scan without evidence or anything the dashboard doesn't need. No site name; the server
    takes that from the token."""
    devices = []
    for d in res.devices[:MAX_DEVICES]:
        row = {k: getattr(d, k) for k in _DEVICE_FIELDS}
        row["is_gateway"], row["is_self"] = d.is_gateway, d.is_self
        devices.append(row)
    return {
        "v": 1,
        "network": res.network,
        "interface_ip": res.interface_ip,
        "gateway": res.gateway,
        "started_at": res.started_at,
        "duration": res.duration,
        "bandwidth_source": res.bandwidth_source,
        "demo": bool(res.demo),
        "devices": devices,
        "events": [{k: getattr(e, k) for k in ("kind", "mac", "ip", "name", "detail", "ts")} for e in events[:MAX_EVENTS]],
    }


def _lan_ip(value, required: bool = False) -> str:
    if value in (None, "") and not required:
        return ""
    try:
        ip = ipaddress.IPv4Address(str(value))
    except ValueError:
        raise ReportError("bad address") from None
    if not any(ip in net for net in HOME_RANGES):
        raise ReportError("public address")
    return str(ip)


def _num(value, hi: float = 1e13):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value < hi:
        raise ReportError("bad number")
    return float(value)


def _mac(value) -> str:
    if not value:
        return ""
    try:
        return normalize_mac(str(value)[:40])
    except ValueError:
        raise ReportError("bad mac") from None


def parse_report(body: object, now: float | None = None) -> tuple[ScanResult, list[Event]]:
    """Check and clean a report. Raises ReportError with a short reason."""
    if not isinstance(body, dict) or body.get("v") != 1:
        raise ReportError("bad report")
    now = now or time.time()
    try:
        net = ipaddress.IPv4Network(str(body.get("network", "")), strict=False)
    except ValueError:
        raise ReportError("bad network") from None
    if not is_home_range(net):
        raise ReportError("public network")
    started = _num(body.get("started_at"), 1e11)
    if started is None or not now - 7 * 86400 <= started <= now + 300:
        raise ReportError("bad time")
    duration = _num(body.get("duration"), 86400) or 0.0
    raw_devices, raw_events = body.get("devices"), body.get("events", [])
    if not isinstance(raw_devices, list) or not isinstance(raw_events, list):
        raise ReportError("bad report")
    if len(raw_devices) > MAX_DEVICES or len(raw_events) > MAX_EVENTS:
        raise ReportError("too large")
    devices = []
    for r in raw_devices:
        if not isinstance(r, dict):
            raise ReportError("bad device")
        mac = _mac(r.get("mac"))
        dtype = r.get("device_type") if r.get("device_type") in DEVICE_TYPES else "unknown"
        conf = r.get("type_confidence") if r.get("type_confidence") in CONFIDENCE else ""
        devices.append(
            Device(
                ip=_lan_ip(r.get("ip"), required=True),
                mac=mac,
                hostname=safe_text(r.get("hostname", ""), 80),
                label=safe_text(r.get("label", ""), 80),
                vendor=safe_text(r.get("vendor", ""), 80),
                device_type=str(dtype),
                type_confidence=str(conf),
                rx_bps=_num(r.get("rx_bps")),
                tx_bps=_num(r.get("tx_bps")),
                rtt_ms=_num(r.get("rtt_ms"), 600_000),
                is_gateway=r.get("is_gateway") is True,
                is_self=r.get("is_self") is True,
            )
        )
    events = []
    for e in raw_events:
        if not isinstance(e, dict) or e.get("kind") not in EVENT_KINDS:
            raise ReportError("bad event")
        ts = _num(e.get("ts"), 1e11) or started
        events.append(
            Event(
                kind=str(e["kind"]),
                mac=_mac(e.get("mac")),
                ip=_lan_ip(e.get("ip")),
                name=safe_text(e.get("name", ""), 80),
                detail=safe_text(e.get("detail", ""), 80),
                ts=ts,
            )
        )
    res = ScanResult(
        network=str(net),
        interface_ip=_lan_ip(body.get("interface_ip")),
        gateway=_lan_ip(body.get("gateway")),
        devices=devices,
        started_at=started,
        duration=duration,
        bandwidth_source=safe_text(body.get("bandwidth_source", ""), 40),
        demo=body.get("demo") is True,
    )
    return res, events


# agent side ----------------------------------------------------------------------------------------------------------


def check_url(url: str) -> str:
    """The server address: https, or http only to this computer (for an SSH tunnel). Raises ValueError."""
    parts = urlsplit(url.strip())
    if parts.scheme == "https" and parts.hostname:
        return url.strip().rstrip("/")
    if parts.scheme == "http" and parts.hostname in ("127.0.0.1", "localhost"):
        return url.strip().rstrip("/")
    raise ValueError("central_url_https")


class Reporter:
    """Sends reports to the central server. Reports that fail stay queued (newest ``MAX_PENDING``) and go first next time."""

    def __init__(self, url: str, token: str, ca: str = "", timeout: float = 15.0):
        self.url = check_url(url) + REPORT_PATH
        self.token = token
        self.timeout = timeout
        self.ctx = ssl.create_default_context(cafile=ca or None)  # certificate and host name are always checked
        self.pending: deque[dict] = deque(maxlen=MAX_PENDING)

    def _post(self, report: dict) -> None:
        data = json.dumps(report).encode()
        req = urllib.request.Request(  # noqa: S310 (https or local http, checked in check_url)
            self.url,
            data=data,
            method="POST",
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.token}"},
        )
        with urllib.request.urlopen(req, timeout=self.timeout, context=self.ctx) as r:  # noqa: S310 (scheme checked)
            r.read(4096)

    def send(self, report: dict) -> tuple[int, str]:
        """Queue ``report`` and send everything queued, oldest first. Returns (still queued, last error or "")."""
        self.pending.append(report)
        while self.pending:
            try:
                self._post(self.pending[0])
            except urllib.error.HTTPError as exc:
                if exc.code in (400, 413):  # the server will never take this one; don't keep it
                    self.pending.popleft()
                    return len(self.pending), f"HTTP {exc.code}"
                return len(self.pending), f"HTTP {exc.code}"
            except (OSError, ssl.SSLError, ValueError) as exc:
                reason = getattr(exc, "reason", exc)
                return len(self.pending), safe_text(type(reason).__name__ + ": " + str(reason), 120)
            self.pending.popleft()
        return 0, ""


# server side ---------------------------------------------------------------------------------------------------------


class Central:
    def __init__(self, history: History, agents: AgentStore, log=None):
        self.history = history
        self.agents = agents
        self.lock = threading.Lock()
        self.fails: dict[str, list[float]] = {}
        self.log = log or (lambda line: None)

    def failed(self, client: str) -> bool:
        """Record a failed token check. True when this client is over the limit."""
        now = time.time()
        with self.lock:
            if len(self.fails) > 10_000:
                self.fails.clear()
            hits = [t for t in self.fails.get(client, []) if now - t < FAIL_WINDOW]
            hits.append(now)
            self.fails[client] = hits
            return len(hits) > FAIL_LIMIT

    def blocked(self, client: str) -> bool:
        now = time.time()
        with self.lock:
            return len([t for t in self.fails.get(client, []) if now - t < FAIL_WINDOW]) > FAIL_LIMIT

    def accept(self, site: str, body: object) -> int:
        res, events = parse_report(body)
        with self.lock:
            scan_id = self.history.record_scan(site, res)
            for ev in events:
                ev.site = site
                self.history.add_event(ev)
        return scan_id


def make_central_handler(central: Central):
    from .auth import audit

    class Handler(BaseHTTPRequestHandler):
        server_version = "whos-on-my-wifi-central"
        timeout = 30

        def log_message(self, *args):
            pass

        def _json(self, code: int, obj: dict) -> None:
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self._json(404, {"ok": False})

        def do_POST(self):
            client = str(self.client_address[0])
            # No Host check here: agents may use a DNS name or come through a proxy, and every request needs a token.
            if self.path != REPORT_PATH:
                return self._json(404, {"ok": False})
            auth = self.headers.get("Authorization") or ""
            site = central.agents.site_for(auth[7:].strip()) if auth.startswith("Bearer ") else ""
            if not site:
                # A good token always gets in, so one noisy client behind the same proxy can't lock out real agents.
                if central.blocked(client):
                    return self._json(429, {"ok": False, "error": "too many tries"})
                if central.failed(client):
                    audit("agent_locked", client=client)
                return self._json(401, {"ok": False, "error": "token"})
            try:
                length = int(self.headers.get("Content-Length") or "")
            except ValueError:
                return self._json(411, {"ok": False, "error": "length"})
            if not 0 < length <= MAX_BODY:
                return self._json(413, {"ok": False, "error": "too large"})
            try:
                body = json.loads(self.rfile.read(length))
                scan_id = central.accept(site, body)
            except (ValueError, UnicodeDecodeError, RecursionError) as exc:
                reason = exc.args[0] if isinstance(exc, ReportError) else "bad json"
                audit("agent_report_refused", site, client, reason=str(reason))
                return self._json(400, {"ok": False, "error": str(reason)})
            central.log(site)
            return self._json(200, {"ok": True, "scan": scan_id})

    return Handler


def central_server(central: Central, port: int, ip: str = "", cert: str = "", key: str = "") -> tuple[ThreadingHTTPServer, str]:
    """Without ``ip``: 127.0.0.1 only, plain HTTP (put a TLS reverse proxy or an SSH tunnel in front). With ``ip``:
    this computer's private address, HTTPS with the owner's certificate. Raises web.LanError."""
    from .web import LanError, _LanServer, lan_address, tls_context

    if not ip:
        httpd = ThreadingHTTPServer(("127.0.0.1", port), make_central_handler(central))
        return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"
    if not (cert and key):
        raise LanError("lan_needs_tls")
    host = lan_address(ip)
    ctx = tls_context(cert, key)
    httpd = _LanServer((host, port), make_central_handler(central))
    httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True, do_handshake_on_connect=False)
    return httpd, f"https://{host}:{httpd.server_address[1]}"
