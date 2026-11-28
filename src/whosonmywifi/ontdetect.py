"""Which box is it? A read-only guess at the brand, model and firmware of the router and the ISP's modem/ONT.

It only uses what a device shows anyone on the network without signing in:

- the ``Server`` header and ``<title>`` of its web page on port 80 (one GET of ``/``, at most two redirects back to
  the same address, the first 64 KB only);
- what the scan already knows about it: its UPnP description (manufacturer and model), its mDNS/NetBIOS name and the
  vendor registered for its MAC address.

It never sends a user name or password, never submits a form, never guesses default passwords and never tries
other ports or paths. Only private addresses are looked at. When nothing matches it says so.

The patterns below match brand names and the usual model-number shapes. They have not been checked against every
firmware's real pages: the result always carries where it came from and how sure it is.
"""

from __future__ import annotations

import http.client
import ipaddress
import re
import socket
import threading
import time
from dataclasses import asdict, dataclass, field
from html import unescape
from urllib.parse import urlsplit

from . import __version__
from .models import safe_text

MAX_PAGE = 64 * 1024
MAX_REDIRECTS = 2
HTTP_PORT = 80
TIMEOUT = 2.5
DEADLINE = 6.0  # whole fetch, redirects included: a box that drips bytes slowly is cut off
PRIVATE = tuple(ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))


@dataclass
class Identity:
    brand: str = ""
    model: str = ""
    firmware: str = ""
    confidence: str = ""  # high | medium | low | "" (not detected)
    sources: list[str] = field(default_factory=list)  # http_server | http_title | http_page | upnp | name | oui

    @property
    def detected(self) -> bool:
        return bool(self.brand or self.model)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["detected"] = self.detected
        return d


# brand -> (words that name it, model-number pattern). Model patterns need the brand to be known first, so a lone
# "F609" in some unrelated page isn't taken for a ZTE.
BRANDS: dict[str, tuple[tuple[str, ...], str]] = {
    "ZTE": (("zte", "zxhn"), r"\b(?:ZXHN\s*)?(F\d{3,4}[A-Z0-9]{0,4}(?:\s?V\d)?|H\d{3,4}[A-Z]?)\b"),
    "Huawei": (("huawei", "echolife"), r"\b((?:HG|EG|HS|HN)\d{4}[A-Z0-9]{0,4})\b"),
    "FiberHome": (("fiberhome", "fiber home"), r"\b(HG\d{4}[A-Z]{0,2}|AN\d{4}-\d{2}-[A-Z0-9]+)\b"),
    "Nokia": (("nokia", "alcatel", "alcatel-lucent"), r"\b(G-\d{3,4}[A-Z]{0,2}-[A-Z0-9]{1,3})\b"),
    "TP-Link": (("tp-link", "tplink", "tp link"), r"\b((?:Archer\s)?[A-Z]{1,3}\d{2,4}[A-Z]?(?:-G\d)?(?:\s?v\d)?)\b"),
    "MikroTik": (("mikrotik", "routeros", "routerboard"), r"\b(hAP\s?\w*|RB\d{3,4}\w*|CCR\d{4}\w*|hEX\s?\w*)\b"),
    "Ubiquiti": (("ubiquiti", "unifi", "edgeos", "airos"), r"\b(U\d-[A-Za-z0-9-]+|ER-X|EdgeRouter\s?\w*)\b"),
    "Tenda": (("tenda",), r"\b([A-Z]{1,2}\d{1,3}[A-Z]?(?:\s?V\d)?)\b"),
    "C-Data": (("c-data", "cdata"), r"\b(FD\d{3,4}[A-Z0-9-]*)\b"),
    "Sagemcom": (("sagemcom", "sagem"), r"\b(F@st\s?\d{3,4}\w*)\b"),
    "Netgear": (("netgear",), r"\b([A-Z]{1,3}\d{3,4}[A-Z]?)\b"),
    "D-Link": (("d-link", "dlink"), r"\b((?:DIR|DSL|COVR)-\d{3,4}\w*)\b"),
    "Xiaomi": (("xiaomi", "miwifi", "mi router"), r"\b((?:AX|AC|R)\d{3,4}\w*)\b"),
    "ASUS": (("asus",), r"\b((?:RT|GT)-[A-Z0-9]+)\b"),
    "Linksys": (("linksys",), r"\b((?:EA|MR|WRT)\d{3,4}\w*)\b"),
    "Cisco": (("cisco",), r"\b((?:RV|ISR)\d{3,4}\w*)\b"),
}
# Server headers that name the maker without saying it outright. Only ones that are specific to one maker.
SERVER_HINTS = (
    (re.compile(r"ZTE corp", re.I), "ZTE"),
    (re.compile(r"HuaweiHomeGateway|Huawei", re.I), "Huawei"),
    (re.compile(r"MikroTik|RouterOS", re.I), "MikroTik"),
    (re.compile(r"TP-?LINK", re.I), "TP-Link"),
)
# Model numbers that only one maker uses, for pages whose title is just the model ("F609").
MODEL_ONLY = (
    (re.compile(r"\b(F6\d{2}[A-Z]?(?:\s?V\d)?|F4\d{2}[A-Z]?V?\d?)\b"), "ZTE"),
    (re.compile(r"\b((?:HG|EG)8\d{3}[A-Z0-9]{0,4})\b"), "Huawei"),
    (re.compile(r"\b(HG6\d{3}[A-Z]{0,2})\b"), "FiberHome"),
    (re.compile(r"\b(G-\d{3,4}W?-[A-Z0-9]{1,2})\b"), "Nokia"),
)
FIRMWARE = re.compile(
    r"(?:firmware|software)\s{0,3}(?:version|ver\.?)?\s{0,3}[:=]?\s{0,3}(?:</?[a-z][^>]{0,40}>\s{0,20}){0,4}"
    r"([Vv]?\d[A-Za-z0-9._-]{2,39})",
    re.I,
)
_TITLE = re.compile(r"<title[^>]{0,200}>(.{0,400}?)</title>", re.I | re.S)  # bounded: a page can't make this slow


def is_private(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return isinstance(addr, ipaddress.IPv4Address) and any(addr in n for n in PRIVATE)


def _brand_in(text: str) -> str:
    low = text.lower()
    for brand, (words, _) in BRANDS.items():
        if any(re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", low) for w in words):
            return brand
    return ""


def _model_in(brand: str, text: str) -> str:
    if brand not in BRANDS:
        return ""
    m = re.search(BRANDS[brand][1], text)
    return safe_text(m.group(1), 40) if m else ""


def page_facts(server: str, html: str) -> dict:
    """The parts of a web page that say what the box is: Server header, title, a firmware version shown in the clear."""
    m = _TITLE.search(html)
    title = safe_text(unescape(re.sub(r"<[^>]+>", " ", m.group(1))), 120) if m else ""
    fw = FIRMWARE.search(html)
    return {"server": safe_text(server, 120), "title": title, "firmware": safe_text(fw.group(1), 40) if fw else ""}


def _model_alone(text: str) -> tuple[str, str]:
    """A model number that by itself names its maker (common ISP ONTs). ("", "") when none."""
    for rx, brand in MODEL_ONLY:
        m = rx.search(text)
        if m:
            return brand, safe_text(m.group(1), 40)
    return "", ""


def identify(facts: dict, vendor: str = "", name: str = "", upnp: str = "") -> Identity:
    """Combine what's known into one guess. ``facts``: page_facts() or {}. ``upnp``: "manufacturer model" from the
    device's own UPnP description. ``vendor``: the MAC's registered maker. ``name``: its mDNS/NetBIOS name."""
    server, title, fw = facts.get("server", ""), facts.get("title", ""), facts.get("firmware", "")
    texts = [  # strongest first
        ("upnp", safe_text(upnp, 120)),
        ("http_title", title),
        ("http_server", server),
        ("name", safe_text(name, 80)),
    ]
    out = Identity()
    # The brand: the first source that names one, the MAC's registered maker last.
    for src, text in texts:
        b = _brand_in(text) or next((brand for rx, brand in SERVER_HINTS if src == "http_server" and rx.search(text)), "")
        if b:
            out.brand = b
            break
    vb = _brand_in(safe_text(vendor, 80))
    if not out.brand and vb:
        out.brand = vb
    # The model: from the same sources, in the same order, in that brand's model-number shape.
    used = set()
    for src, text in texts:
        if not text:
            continue
        if out.brand and _brand_in(text) in ("", out.brand) and (m := _model_in(out.brand, text)):
            out.model = out.model or m
            used.add(src)
        elif not out.brand or out.brand == _model_alone(text)[0]:
            b, m = _model_alone(text)
            if b:
                out.brand, out.model = b, out.model or m
                used.add(src)
        b = _brand_in(text) or next((brand for rx, brand in SERVER_HINTS if src == "http_server" and rx.search(text)), "")
        if b and b == out.brand:
            used.add(src)
    if vb and vb == out.brand:
        used.add("oui")
    if not out.detected:
        return out
    if fw:
        out.firmware = fw
        used.add("http_page")
    out.sources = [s for s in ("upnp", "http_title", "http_server", "name", "oui", "http_page") if s in used]
    direct = {"upnp", "http_title", "http_server"} & used
    if out.model and direct and len(used - {"http_page"}) >= 2:
        out.confidence = "high"
    elif out.model or (direct and "oui" in used):
        out.confidence = "medium"
    else:
        out.confidence = "low"
    return out


def _cut(sock: socket.socket) -> None:
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


def boxes(hops: list[dict]) -> list[dict]:
    """The hops worth identifying: your router, and the one private box right after it (the ISP's modem/ONT in
    router mode). Private hops further out usually belong to the ISP, so they're left alone."""
    out = []
    for i, h in enumerate(hops):
        if h.get("kind") == "router" and h.get("ip"):
            out.append(h)
            nxt = hops[i + 1] if i + 1 < len(hops) else None
            if nxt and nxt.get("kind") == "lan" and nxt.get("ip"):
                out.append(nxt)
            break
    return out


def fetch_page(ip: str, timeout: float = TIMEOUT) -> tuple[str, str]:
    """(Server header, first 64 KB of HTML) of http://ip/. Follows at most two redirects that stay on the same
    address over http. Sends no credentials or cookies. ("", "") when there's no web page."""
    if not is_private(ip):
        return "", ""
    path, server = "/", ""
    end = time.monotonic() + DEADLINE
    for _ in range(MAX_REDIRECTS + 1):
        left = end - time.monotonic()
        if left <= 0:
            return server, ""
        conn = http.client.HTTPConnection(ip, HTTP_PORT, timeout=min(timeout, left))
        watchdog = None
        try:
            conn.connect()
            # http.client drops conn.sock once a reply says it will close, so keep our own handle to cut it off.
            watchdog = threading.Timer(max(0.0, end - time.monotonic()), _cut, (conn.sock,))
            watchdog.daemon = True
            watchdog.start()
            conn.request("GET", path, headers={"User-Agent": f"whos-on-my-wifi/{__version__}", "Accept": "text/html"})
            r = conn.getresponse()
            server = server or (r.getheader("Server") or "")
            if r.status in (301, 302, 303, 307, 308):
                loc = urlsplit(r.getheader("Location") or "")
                if (loc.scheme not in ("", "http")) or (loc.hostname not in (None, ip)) or (loc.port not in (None, HTTP_PORT)):
                    return server, ""
                path = (loc.path or "/") + ("?" + loc.query if loc.query else "")
                if not path.startswith("/"):
                    path = "/" + path
                continue
            body = r.read(MAX_PAGE)
            return server, body.decode("utf-8", "replace") if r.status < 500 else ""
        except (OSError, http.client.HTTPException, ValueError, AttributeError):
            return server, ""
        finally:
            if watchdog is not None:
                watchdog.cancel()
            conn.close()
    return server, ""


def detect(ip: str, vendor: str = "", name: str = "", upnp: str = "", timeout: float = TIMEOUT) -> Identity:
    """Look at one box. Private addresses only; anything else comes back not detected without a request."""
    if not is_private(ip):
        return Identity()
    server, html = fetch_page(ip, timeout)
    return identify(page_facts(server, html), vendor=vendor, name=name, upnp=upnp)
