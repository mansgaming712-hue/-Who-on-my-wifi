"""Sensors: small service checks the monitor runs on every cycle (ping, TCP port, HTTP(S), DNS). Standard library only.

Each sensor is one ``[sensor:Name]`` section in monitor.ini and checks exactly one target: one host, one port, one
URL or one name. There are no ranges and no sweeps, so a sensor can't be used to scan a network. A check only opens
a connection (TCP), asks for one page (HTTP, headers only, the body is not read) or asks one DNS question.

Status, like PRTG's:

- ``ok``: the check worked and, if a time was measured, it was at or under ``warn_ms``;
- ``warn``: the check worked but took longer than ``warn_ms``, or it failed fewer than ``down_after`` times in a row;
- ``down``: it failed ``down_after`` times in a row;
- ``unknown``: not checked yet.

A time is only ever what was measured. When a check fails, or ping printed no time, the latency is None, shown as
"unavailable", never a guess.
"""

from __future__ import annotations

import ipaddress
import random
import re
import socket
import ssl
import struct
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Callable

from . import __version__

KINDS = ("ping", "tcp", "http", "dns")
STATUSES = ("ok", "warn", "down", "unknown")
MAX_SENSORS = 50
_HOST_RE = re.compile(r"^(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,62})(?:\.[A-Za-z0-9-]{1,63})*\.?$")


class SensorError(ValueError):
    pass


@dataclass
class Sensor:
    name: str
    kind: str  # one of KINDS
    target: str  # host (ping, tcp), URL (http), name to look up (dns)
    port: int = 0  # tcp only
    server: str = ""  # dns only: ask this server instead of the system resolver
    warn_ms: float = 500.0
    down_after: int = 3
    timeout: float = 5.0

    def to_dict(self) -> dict:
        return {"name": self.name, "kind": self.kind, "target": self.describe()}

    def describe(self) -> str:
        if self.kind == "tcp":
            return f"{self.target}:{self.port}"
        if self.kind == "dns" and self.server:
            return f"{self.target} @{self.server}"
        return self.target


@dataclass
class Check:
    ok: bool
    latency_ms: float | None = None  # None: not measured
    detail: str = ""  # short reason: "HTTP 503", "timeout", "NXDOMAIN"...


# validation ----------------------------------------------------------------------------------------------------------
def check_host(host: str) -> str:
    """A single host name or IP address: no ranges, no CIDR, no options. Raises SensorError."""
    host = (host or "").strip()
    if host.startswith("[") and host.endswith("]"):
        host = host[1:-1]
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        last = host.rstrip(".").rsplit(".", 1)[-1]
        if not _HOST_RE.match(host) or not any(ch.isalpha() for ch in last):  # top-level names are never all digits
            raise SensorError(f"not a host name or IP address: {host!r}") from None
        return host.rstrip(".").lower()
    if (
        addr.is_multicast
        or addr.is_unspecified
        or (isinstance(addr, ipaddress.IPv4Address) and addr == ipaddress.IPv4Address("255.255.255.255"))
    ):
        raise SensorError(f"not a single host: {host}")
    return str(addr)


def check_url(url: str) -> str:
    url = (url or "").strip()
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise SensorError("must be an http:// or https:// URL")
    if parts.username or parts.password:
        raise SensorError("no user or password in the URL")
    check_host(parts.hostname)
    return url


def make(name: str, kind: str, target: str, port: int = 0, server: str = "", warn_ms: float = 500.0,
         down_after: int = 3, timeout: float = 5.0) -> Sensor:  # fmt: skip
    """A checked Sensor. Raises SensorError with a short reason."""
    kind = kind.strip().lower()
    if kind == "https":
        kind = "http"
    if kind not in KINDS:
        raise SensorError(f"type must be one of {', '.join(KINDS)}")
    if not target.strip():
        raise SensorError("target is empty")
    if kind == "http":
        target = check_url(target)
    else:
        target = check_host(target)
    if kind == "tcp" and not 1 <= port <= 65535:
        raise SensorError("tcp needs port = 1..65535")
    if kind != "tcp":
        port = 0
    server = check_host(server) if (kind == "dns" and server.strip()) else ""
    return Sensor(name, kind, target, port, server, float(warn_ms), int(down_after), float(timeout))


# the checks ----------------------------------------------------------------------------------------------------------
def _ms(start: float) -> float:
    return round((time.perf_counter() - start) * 1000, 2)


def check_ping(s: Sensor) -> Check:
    from .discover import ping_rtt

    answered, rtt = ping_rtt(s.target, s.timeout)
    return Check(True, rtt) if answered else Check(False, None, "no reply")


def check_tcp(s: Sensor) -> Check:
    try:
        infos = socket.getaddrinfo(s.target, s.port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError, OSError):
        return Check(False, None, "name not found")
    family, kind, proto, _, addr = infos[0]
    sock = socket.socket(family, kind, proto)
    sock.settimeout(s.timeout)
    start = time.perf_counter()
    try:
        sock.connect(addr)
        return Check(True, _ms(start))
    except socket.timeout:
        return Check(False, None, "timeout")
    except ConnectionRefusedError:
        return Check(False, None, "refused")
    except OSError as exc:
        return Check(False, None, type(exc).__name__)
    finally:
        sock.close()


class _Redirects(urllib.request.HTTPRedirectHandler):
    """At most 5 redirects, and only to http(s): never to ftp or anything else."""

    max_redirections = 5

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urllib.parse.urlsplit(newurl).scheme not in ("http", "https"):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def check_http(s: Sensor, opener: Callable | None = None) -> Check:
    """GET the URL, follow up to 5 redirects, and time it until the status line and headers arrive. The body isn't
    read. 2xx and 3xx count as working; 4xx and 5xx as failed."""
    headers = {"User-Agent": f"whos-on-my-wifi/{__version__} sensor"}
    req = urllib.request.Request(s.target, method="GET", headers=headers)  # noqa: S310 - check_url: http(s) only
    open_ = opener or urllib.request.build_opener(_Redirects).open
    start = time.perf_counter()
    try:
        with open_(req, timeout=s.timeout) as r:
            took = _ms(start)
            code = getattr(r, "status", 200)
    except urllib.error.HTTPError as exc:
        return Check(False, None, f"HTTP {exc.code}")
    except (urllib.error.URLError, OSError, ssl.SSLError, ValueError) as exc:
        reason = getattr(exc, "reason", exc)
        if isinstance(reason, (socket.timeout, TimeoutError)) or "timed out" in str(reason):
            return Check(False, None, "timeout")
        if isinstance(reason, ssl.SSLError) or "CERTIFICATE" in str(reason):
            return Check(False, None, "TLS error")
        return Check(False, None, type(reason).__name__ if not isinstance(reason, str) else reason[:60])
    if code >= 400:
        return Check(False, None, f"HTTP {code}")
    return Check(True, took, f"HTTP {code}")


# DNS: one A question over UDP, read as untrusted input.
RCODES = {1: "FORMERR", 2: "SERVFAIL", 3: "NXDOMAIN", 4: "NOTIMP", 5: "REFUSED"}


def dns_query(name: str, qid: int, qtype: int = 1) -> bytes:
    labels = name.rstrip(".").split(".")
    if any(not 0 < len(lb) < 64 for lb in labels):
        raise SensorError("bad name")
    qname = b"".join(bytes([len(lb)]) + lb.encode("ascii") for lb in labels) + b"\x00"
    return struct.pack(">HHHHHH", qid, 0x0100, 1, 0, 0, 0) + qname + struct.pack(">HH", qtype, 1)


def dns_answer(data: bytes, qid: int) -> tuple[int, int]:
    """(rcode, answer count) of a reply to ``qid``. Raises SensorError on anything that isn't one."""
    if len(data) < 12:
        raise SensorError("short reply")
    rid, flags, qd, an, _ns, _ar = struct.unpack(">HHHHHH", data[:12])
    if rid != qid or not flags & 0x8000:
        raise SensorError("not our reply")
    return flags & 0x000F, an


def check_dns(s: Sensor, sock_factory: Callable[[], socket.socket] | None = None) -> Check:
    if not s.server:
        start = time.perf_counter()
        box: dict = {}

        def look() -> None:
            try:
                box["r"] = socket.getaddrinfo(s.target, None)
            except (socket.gaierror, UnicodeError, OSError) as exc:
                box["e"] = exc

        th = threading.Thread(target=look, daemon=True)
        th.start()
        th.join(s.timeout)
        if th.is_alive():
            return Check(False, None, "timeout")
        if "e" in box:
            return Check(False, None, "name not found")
        return Check(True, _ms(start))
    qid = random.randint(0, 0xFFFF)
    try:
        packet = dns_query(s.target, qid)
    except (SensorError, UnicodeError):
        return Check(False, None, "bad name")
    family = socket.AF_INET6 if ":" in s.server else socket.AF_INET
    sock = sock_factory() if sock_factory else socket.socket(family, socket.SOCK_DGRAM)
    sock.settimeout(s.timeout)
    start = time.perf_counter()
    end = start + s.timeout
    try:
        sock.sendto(packet, (s.server, 53))
        while True:
            left = end - time.perf_counter()
            if left <= 0:
                return Check(False, None, "timeout")
            sock.settimeout(left)
            data, addr = sock.recvfrom(4096)
            if addr[0] != s.server:
                continue  # only the server we asked
            try:
                rcode, answers = dns_answer(data, qid)
            except SensorError:
                continue
            took = _ms(start)
            if rcode:
                return Check(False, None, RCODES.get(rcode, f"rcode {rcode}"))
            if not answers:
                return Check(False, None, "no answer")
            return Check(True, took)
    except socket.timeout:
        return Check(False, None, "timeout")
    except OSError as exc:
        return Check(False, None, type(exc).__name__)
    finally:
        sock.close()


CHECKS: dict[str, Callable[[Sensor], Check]] = {"ping": check_ping, "tcp": check_tcp, "http": check_http, "dns": check_dns}


def run_check(s: Sensor) -> Check:
    try:
        return CHECKS[s.kind](s)
    except Exception as exc:  # a broken check is a failed check, never a crash of the monitor
        return Check(False, None, type(exc).__name__)


# status ----------------------------------------------------------------------------------------------------------------
@dataclass
class State:
    status: str = "unknown"
    fails: int = 0
    latency_ms: float | None = None
    detail: str = ""
    at: float = 0.0


def next_state(s: Sensor, prev: State, c: Check, now: float) -> State:
    """The sensor's state after one check."""
    if c.ok:
        slow = c.latency_ms is not None and c.latency_ms > s.warn_ms
        return State("warn" if slow else "ok", 0, c.latency_ms, "slow" if slow else c.detail, now)
    fails = prev.fails + 1
    return State("down" if fails >= s.down_after else "warn", fails, None, c.detail or "failed", now)


def worth_alert(old: str, new: str) -> bool:
    """Alert on every change, except a sensor's first reading coming up OK."""
    return old != new and not (old == "unknown" and new == "ok")


def run_all(sensors: list[Sensor], check: Callable[[Sensor], Check] = run_check, workers: int = 8) -> list[Check]:
    """Run every sensor's check at once (at most ``workers`` at a time); results in the same order."""
    if not sensors:
        return []
    with ThreadPoolExecutor(max_workers=min(workers, len(sensors))) as pool:
        return list(pool.map(check, sensors))
