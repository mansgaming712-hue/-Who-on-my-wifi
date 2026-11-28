"""The way out to the internet: the first few hops after this computer, measured with the system's traceroute.

Opt-in only (the dashboard's "Trace the path" button or ``wifiwho path``): it runs once, sends the system
traceroute's own small probes, stops after ``MAX_HOPS`` hops and never touches the devices on the network. The
target is fixed. It only shows how far your router, an ISP modem/ONT in between and the ISP's first router are,
and how long each took to answer. A hop that doesn't answer is shown as not answering, never guessed.
"""

from __future__ import annotations

import ipaddress
import re
import shutil
import subprocess
import sys
import time
from dataclasses import asdict, dataclass

MAX_HOPS = 4
# A name, not an address: the IANA example domain, so nothing in here points at a particular company's server.
TARGET = "example.com"
_CGNAT = ipaddress.ip_network("100.64.0.0/10")
# Home/office ranges only. ipaddress' is_private also counts documentation and other reserved ranges, which a real
# ISP hop can't use but the demo path does, so the check is explicit.
_LAN = tuple(ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16"))


@dataclass
class Hop:
    n: int
    ip: str = ""  # "" when this hop didn't answer
    rtt_ms: float | None = None
    kind: str = ""  # router | lan | cgnat | isp | none

    def to_dict(self) -> dict:
        return asdict(self)


def hop_kind(ip: str, gateway: str = "") -> str:
    """What a hop's address says about where it is. ``lan``: another private-address box (often the ISP's
    modem/ONT in router mode); ``cgnat``: the ISP's shared address range; ``isp``: a public address."""
    if not ip:
        return "none"
    if gateway and ip == gateway:
        return "router"
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return "none"
    if isinstance(addr, ipaddress.IPv4Address) and addr in _CGNAT:
        return "cgnat"
    if any(addr in net for net in _LAN):
        return "lan"
    return "isp"


_NUM = r"([0-9]+(?:[.,][0-9]+)?)"
_IPV4 = r"(\d{1,3}(?:\.\d{1,3}){3})"
_UNIX_LINE = re.compile(r"^\s*(\d+)\s+(.*)$")
_WIN_LINE = re.compile(r"^\s*(\d+)\s+(.+)$")


def _ms(s: str) -> float | None:
    try:
        v = float(s.replace(",", "."))
    except ValueError:
        return None
    return round(v, 2) if 0 <= v < 60_000 else None


def _valid_ip(s: str) -> str:
    try:
        return str(ipaddress.IPv4Address(s))
    except ValueError:
        return ""


def parse_traceroute(text: str) -> list[Hop]:
    """Linux/macOS ``traceroute -n -q 1``: ``" 1  192.168.88.1  0.512 ms"`` or ``" 2  *"``."""
    hops: list[Hop] = []
    for line in (text or "").splitlines():
        m = _UNIX_LINE.match(line)
        if not m or line.lstrip().lower().startswith("traceroute"):
            continue
        n, rest = int(m.group(1)), m.group(2)
        ipm = re.search(_IPV4, rest)
        rtt = re.search(_NUM + r"\s*ms", rest)
        ip = _valid_ip(ipm.group(1)) if ipm else ""
        hops.append(Hop(n=n, ip=ip, rtt_ms=_ms(rtt.group(1)) if (rtt and ip) else None))
    return _clean(hops)


def parse_tracepath(text: str) -> list[Hop]:
    """Linux ``tracepath -n``: ``" 1:  192.168.88.1   0.420ms"``; ``" 2:  no reply"``. Several lines per hop
    can appear; the first answer counts."""
    hops: dict[int, Hop] = {}
    for line in (text or "").splitlines():
        m = re.match(r"^\s*(\d+)\??:\s+(.*)$", line)
        if not m:
            continue
        n, rest = int(m.group(1)), m.group(2)
        if n == 0 or "[LOCALHOST]" in rest:
            continue
        ipm = re.match(r"\s*" + _IPV4, rest)
        rtt = re.search(_NUM + r"\s*ms", rest)
        ip = _valid_ip(ipm.group(1)) if ipm else ""
        if n not in hops or (not hops[n].ip and ip):
            hops[n] = Hop(n=n, ip=ip, rtt_ms=_ms(rtt.group(1)) if (rtt and ip) else None)
    return _clean(list(hops.values()))


def parse_tracert(text: str) -> list[Hop]:
    """Windows ``tracert -d``: ``"  1    <1 ms    <1 ms    <1 ms  192.168.88.1"``; ``"  2     *        *  Request timed out."``.
    The lowest of the three times counts; ``<1 ms`` counts as 1 ms."""
    hops: list[Hop] = []
    for line in (text or "").splitlines():
        m = _WIN_LINE.match(line)
        if not m:
            continue
        rest = m.group(2)
        ipm = re.search(_IPV4 + r"\s*$", rest.strip())
        if not ipm and "*" not in rest:
            continue
        times = [_ms(x) for x in re.findall(r"<?\s*" + _NUM + r"\s*ms", rest)]
        if "<1" in rest.replace(" ", ""):
            times.append(1.0)
        known = [x for x in times if x is not None]
        ip = _valid_ip(ipm.group(1)) if ipm else ""
        hops.append(Hop(n=int(m.group(1)), ip=ip, rtt_ms=min(known) if (known and ip) else None))
    return _clean(hops)


def _clean(hops: list[Hop]) -> list[Hop]:
    seen: set[int] = set()
    out = []
    for h in sorted(hops, key=lambda h: h.n):
        if 1 <= h.n <= MAX_HOPS and h.n not in seen:
            seen.add(h.n)
            out.append(h)
    return out


def trace_command() -> tuple[list[str], str] | None:
    """(command, parser name) for this system, or None when no traceroute tool is installed."""
    if sys.platform == "win32":
        return ["tracert", "-d", "-h", str(MAX_HOPS), "-w", "1500", TARGET], "tracert"
    if shutil.which("traceroute"):
        return ["traceroute", "-n", "-q", "1", "-w", "2", "-m", str(MAX_HOPS), TARGET], "traceroute"
    if shutil.which("tracepath"):
        return ["tracepath", "-n", "-m", str(MAX_HOPS), TARGET], "tracepath"
    return None


PARSERS = {"traceroute": parse_traceroute, "tracepath": parse_tracepath, "tracert": parse_tracert}


@dataclass
class PathResult:
    hops: list[Hop]
    tool: str = ""  # which system command measured it; "" when none could run
    error: str = ""  # i18n key when it couldn't run: path_no_tool | path_failed
    at: float = 0.0

    def to_dict(self) -> dict:
        return {"hops": [h.to_dict() for h in self.hops], "tool": self.tool, "error": self.error, "at": self.at, "max": MAX_HOPS}


def trace(gateway: str = "", timeout_s: float = 30.0) -> PathResult:
    at = time.time()
    found = trace_command()
    if found is None:
        return PathResult([], "", "path_no_tool", at)
    cmd, name = found
    try:
        flags = 0x08000000 if sys.platform == "win32" else 0
        out = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout_s, creationflags=flags)
        text = out.stdout or ""
    except subprocess.TimeoutExpired as exc:
        text = exc.stdout.decode(errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
    except (OSError, subprocess.SubprocessError):
        return PathResult([], name, "path_failed", at)
    hops = PARSERS[name](text[:20_000])  # parsers keep only hop numbers, IPv4 addresses and times
    for h in hops:
        h.kind = hop_kind(h.ip, gateway)
    if not hops:
        return PathResult([], name, "path_failed", at)
    return PathResult(hops, name, "", at)
