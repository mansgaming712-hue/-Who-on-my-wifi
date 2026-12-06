"""Monitor events for a SIEM: JSON lines, CEF and RFC 5424 syslog, plus a syslog alert channel. Standard library only.

The formats are machine formats, so their field names stay the same in every language. Every value is cleaned
first (no control characters, bounded length) and then escaped the way each format needs, so a device name like
``x] [evil="1"`` or ``a|b=c`` can't forge fields in the SIEM.

The syslog channel sends to the collector named in ``[syslog]``. Plain UDP or TCP is only allowed to a private
address, because events carry MACs and IPs: anything else needs ``protocol = tls`` (certificate and host name always
checked). It only ever sends; it never reads anything from the collector.
"""

from __future__ import annotations

import ipaddress
import json
import socket
import ssl
import time
from datetime import datetime, timezone

from . import __version__, netinfo
from .alerts import AlertError, Channel
from .models import safe_text

VENDOR = "WhosOnMyWiFi"
PRODUCT = "whos-on-my-wifi"
APP = "whosonmywifi"
# 32473 is the Private Enterprise Number that RFC 5612 reserves for examples. The project has no PEN of its own,
# so structured data uses it; collectors match on the SD-ID "wifiwho@32473".
SD_ID = "wifiwho@32473"
FACILITY = 16  # local0
NAMES = {
    "new": "New device",
    "offline": "Device offline",
    "online": "Device back online",
    "back": "Device back after a long time",
    "sensor": "Sensor status changed",
    "test": "Test message",
}
# syslog severity (RFC 5424) and CEF severity (0-10) per event kind
SEVERITY = {"new": (4, 6), "back": (5, 4), "offline": (5, 3), "online": (6, 1), "sensor": (4, 5), "test": (6, 0)}
FORMATS = ("json", "cef", "rfc5424")
PROTOCOLS = ("udp", "tcp", "tls")
UDP_MAX = 2048  # bytes; longer datagrams are cut at a character boundary
TIMEOUT = 5.0


def _clean(value: object, limit: int = 200) -> str:
    return safe_text(value if value is not None else "", limit)


def _fields(ev: dict) -> dict:
    """The event's fields, cleaned. Works on ``Event.to_dict()`` and on a history row alike."""
    kind = _clean(ev.get("kind"), 20)
    return {
        "ts": float(ev.get("ts") or 0.0),
        "site": _clean(ev.get("site"), 60),
        "kind": kind if kind in NAMES else "other",
        "mac": _clean(ev.get("mac"), 40).lower(),
        "ip": _clean(ev.get("ip"), 45),
        "name": _clean(ev.get("name"), 120),
        "detail": _clean(ev.get("detail"), 200),
    }


def iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def to_json(ev: dict, demo: bool = False) -> str:
    f = _fields(ev)
    out = {"time": iso(f["ts"]), "product": PRODUCT, "version": __version__, "event": f["kind"], **f}
    out.pop("ts")
    out.pop("kind")
    if demo:
        out["demo"] = True
    return json.dumps(out, ensure_ascii=False, separators=(",", ":"))


def _cef_header(value: str) -> str:
    return value.replace("\\", "\\\\").replace("|", "\\|")


def _cef_ext(value: str) -> str:
    return value.replace("\\", "\\\\").replace("=", "\\=")


def to_cef(ev: dict, demo: bool = False) -> str:
    f = _fields(ev)
    kind = f["kind"]
    sev = SEVERITY.get(kind, (6, 1))[1]
    name = NAMES.get(kind, "Event") + (" (demo)" if demo else "")
    head = "|".join(_cef_header(x) for x in ("CEF:0", VENDOR, PRODUCT, __version__, kind, name, str(sev)))
    ext = {"rt": str(int(f["ts"] * 1000)), "cs1Label": "site", "cs1": f["site"]}
    if f["ip"]:
        ext["src"] = f["ip"]
    if f["mac"] and ":" in f["mac"]:
        ext["smac"] = f["mac"]
    if f["name"]:
        ext["shost"] = f["name"]
    if f["detail"]:
        ext["msg"] = f["detail"]
    return head + "|" + " ".join(f"{k}={_cef_ext(v)}" for k, v in ext.items())


def _sd(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("]", "\\]")


def _hostname() -> str:
    """This computer's name as RFC 5424 wants it: printable ASCII, no spaces, at most 255, or "-"."""
    name = "".join(c for c in socket.gethostname() if 33 <= ord(c) <= 126)[:255]
    return name or "-"


def to_syslog(ev: dict, fmt: str = "rfc5424", demo: bool = False, host: str | None = None) -> str:
    """One RFC 5424 line. With fmt "rfc5424" the fields go in structured data; with "cef" or "json" the message
    part is that format instead (what most SIEMs expect when they read CEF or JSON over syslog)."""
    if fmt not in FORMATS:
        raise ValueError(f"unknown format {fmt!r}")
    f = _fields(ev)
    pri = FACILITY * 8 + SEVERITY.get(f["kind"], (6, 1))[0]
    head = f"<{pri}>1 {iso(f['ts'])} {host or _hostname()} {APP} - {f['kind']}"
    if fmt == "cef":
        return f"{head} - {to_cef(ev, demo)}"
    if fmt == "json":
        return f"{head} - {to_json(ev, demo)}"
    params = {k: f[k] for k in ("site", "ip", "mac", "name", "detail") if f[k]}
    if demo:
        params["demo"] = "yes"
    sd = "[" + SD_ID + "".join(f' {k}="{_sd(v)}"' for k, v in params.items()) + "]"
    return f"{head} {sd} {NAMES.get(f['kind'], 'Event')}"


def export_lines(events: list[dict], fmt: str, demo: bool = False) -> list[str]:
    """Lines for ``wifiwho export``: oldest first, so a SIEM reads them in order."""
    rows = sorted(events, key=lambda e: (float(e.get("ts") or 0), e.get("id") or 0))
    if fmt == "json":
        return [to_json(e, demo) for e in rows]
    if fmt == "cef":
        return [to_cef(e, demo) for e in rows]
    return [to_syslog(e, "rfc5424", demo) for e in rows]


def _ok(a: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    # Python's is_private also counts documentation ranges, so check the LAN ranges themselves.
    if a.is_loopback:
        return True
    if isinstance(a, ipaddress.IPv4Address):
        return netinfo.is_home_range(ipaddress.IPv4Network(f"{a}/32"))
    return a in ipaddress.IPv6Network("fc00::/7")


def _private_addrs(host: str, port: int, kind: int) -> list[tuple]:
    """Addresses for ``host``, resolved once; empty unless every one is on the LAN. The caller connects to these
    exact addresses, so a name can't pass the check and then resolve somewhere else (DNS rebinding)."""
    try:
        infos = socket.getaddrinfo(host, port, type=kind)
    except (OSError, UnicodeError):
        return []
    addrs = [ipaddress.ip_address(str(i[4][0]).split("%")[0]) for i in infos]
    return infos if addrs and all(_ok(a) for a in addrs) else []


def _private(host: str) -> bool:
    return bool(_private_addrs(host, 0, socket.SOCK_STREAM))


class Syslog(Channel):
    """Sends each event as one syslog message. TCP and TLS use octet counting (RFC 6587 / RFC 5425)."""

    name = "syslog"

    def __init__(self, host: str, port: int = 514, protocol: str = "udp", fmt: str = "rfc5424", ca: str = ""):
        if protocol not in PROTOCOLS:
            raise ValueError("protocol")
        if fmt not in FORMATS:
            raise ValueError("format")
        self.host, self.port, self.protocol, self.fmt = host, port, protocol, fmt
        self.ctx = ssl.create_default_context(cafile=ca or None) if protocol == "tls" else None
        if self.ctx is not None:
            self.ctx.minimum_version = ssl.TLSVersion.TLSv1_2

    def frames(self, payload: dict) -> list[bytes]:
        demo = bool(payload.get("demo"))
        events = payload.get("events") or []
        if payload.get("test"):
            events = [{"ts": time.time(), "kind": "test", "site": payload.get("site", "")}]
        out = []
        for ev in events:
            msg = to_syslog(ev, self.fmt, demo).encode("utf-8")
            if self.protocol == "udp":
                msg = msg[:UDP_MAX].decode("utf-8", "ignore").encode("utf-8")
                out.append(msg)
            else:
                out.append(str(len(msg)).encode() + b" " + msg)
        return out

    def send(self, subject: str, text: str, payload: dict) -> None:
        frames = self.frames(payload)
        if not frames:
            return
        kind = socket.SOCK_DGRAM if self.protocol == "udp" else socket.SOCK_STREAM
        infos = _private_addrs(self.host, self.port, kind) if self.protocol != "tls" else []
        if self.protocol != "tls" and not infos:
            raise AlertError("plain syslog only goes to a private address; use protocol = tls")
        try:
            if self.protocol == "udp":
                fam = infos[0]
                with socket.socket(fam[0], socket.SOCK_DGRAM) as s:
                    s.settimeout(TIMEOUT)
                    for fr in frames:
                        s.sendto(fr, fam[4])
                return
            if self.ctx is None:
                fam = infos[0]
                with socket.socket(fam[0], socket.SOCK_STREAM) as raw:
                    raw.settimeout(TIMEOUT)
                    raw.connect(fam[4])
                    raw.sendall(b"".join(frames))
                return
            with socket.create_connection((self.host, self.port), timeout=TIMEOUT) as raw:
                with self.ctx.wrap_socket(raw, server_hostname=self.host) as s:
                    s.sendall(b"".join(frames))
        except ssl.SSLError as exc:
            raise AlertError(f"TLS: {exc.reason or 'handshake failed'}") from None
        except OSError as exc:
            raise AlertError(str(exc.strerror or exc)) from None
