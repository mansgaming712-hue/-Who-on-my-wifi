"""Find devices on the local network without root.

1. "Wake up" every address in our own subnet: one ICMP ping plus one tiny UDP
   packet to the discard port. Either makes the OS do an ARP lookup.
2. Read the OS neighbour (ARP) table: that's the list of devices that answered.
3. Optionally: reverse DNS, mDNS names and a handful of common TCP ports.

Nothing here sends anything outside the local subnet, and nothing tries to log
in, intercept traffic or disrupt a device.
"""

from __future__ import annotations

import ipaddress
import re
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from .oui import is_valid_mac, normalize_mac

# Small, telling set of ports for guessing the device type. TCP connect only.
COMMON_PORTS = [22, 53, 80, 443, 445, 548, 554, 631, 1883, 5000, 7000, 8008, 8009, 8080, 8291, 8728, 9100, 62078]


# --- ARP / neighbour table parsers ---------------------------------------


def parse_proc_net_arp(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in text.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 4 and parts[2] != "0x0" and is_valid_mac(parts[3]):
            out[parts[0]] = normalize_mac(parts[3])
    return out


def parse_ip_neigh(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in text.splitlines():
        m = re.match(r"^(\d+\.\d+\.\d+\.\d+)\s.*lladdr\s+([0-9a-fA-F:]{11,17})\s+(\S+)", line)
        if m and m.group(3).upper() not in ("FAILED", "INCOMPLETE") and is_valid_mac(m.group(2)):
            out[m.group(1)] = normalize_mac(m.group(2))
    return out


def parse_arp_a(text: str) -> dict[str, str]:
    """macOS/BSD ``arp -an`` and Windows ``arp -a`` (any language)."""
    out: dict[str, str] = {}
    for line in text.splitlines():
        ipm = re.search(r"\(?(\d+\.\d+\.\d+\.\d+)\)?", line)
        macm = re.search(r"\b([0-9a-fA-F]{1,2}(?:[:\-][0-9a-fA-F]{1,2}){5})\b", line)
        if ipm and macm and is_valid_mac(macm.group(1)):
            out[ipm.group(1)] = normalize_mac(macm.group(1))
    return out


NEIGH_GONE = ("FAILED", "INCOMPLETE")
NEIGH_UNSURE = ("STALE", "DELAY", "PROBE")


def parse_neigh_states(text: str) -> dict[str, str]:
    """``ip -4 neigh show`` -> {ip: STATE}, including FAILED/INCOMPLETE entries that have no MAC."""
    out: dict[str, str] = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 2 and re.match(r"^\d+\.\d+\.\d+\.\d+$", parts[0]):
            out[parts[0]] = parts[-1].upper()
    return out


def unconfirmed_neighbors(ips: set[str], wait_s: float = 3.0, poll_s: float = 0.5) -> set[str]:
    """Linux only: a cached ARP entry can belong to a device that already left. Poke each IP that didn't answer
    ping, then watch the kernel's own neighbour state for a few seconds. Returns the IPs that turned out to be gone
    (FAILED/INCOMPLETE), so they aren't listed as online."""
    if not ips or not sys.platform.startswith("linux"):
        return set()
    for ip in ips:
        udp_poke(ip)
    deadline = time.monotonic() + wait_s
    states: dict[str, str] = {}
    while True:
        states = parse_neigh_states(_run(["ip", "-4", "neigh", "show"]))
        if not any(states.get(ip, "") in NEIGH_UNSURE for ip in ips) or time.monotonic() >= deadline:
            break
        time.sleep(poll_s)
    return {ip for ip in ips if states.get(ip, "") in NEIGH_GONE}


def read_arp_table() -> dict[str, str]:
    table: dict[str, str] = {}
    if sys.platform.startswith("linux"):
        try:
            with open("/proc/net/arp") as f:
                table.update(parse_proc_net_arp(f.read()))
        except OSError:
            pass
        table.update(parse_ip_neigh(_run(["ip", "-4", "neigh", "show"])))
    else:
        table.update(parse_arp_a(_run(["arp", "-an"] if sys.platform != "win32" else ["arp", "-a"])))
    # Drop multicast/broadcast MACs
    return {ip: mac for ip, mac in table.items() if not int(mac[:2], 16) & 0x01}


def _run(cmd: list[str], timeout: float = 5.0) -> str:
    try:
        flags = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, errors="replace", creationflags=flags)
        return out.stdout or ""
    except (OSError, subprocess.SubprocessError):
        return ""


# --- waking hosts --------------------------------------------------------


def ping_cmd(ip: str, timeout_s: float = 1.0) -> list[str]:
    if sys.platform == "win32":
        return ["ping", "-n", "1", "-w", str(int(timeout_s * 1000)), ip]
    if sys.platform == "darwin":
        return ["ping", "-c", "1", "-W", str(int(timeout_s * 1000)), ip]
    return ["ping", "-c", "1", "-W", str(max(1, int(timeout_s))), ip]


_RTT_RE = re.compile(r"(?:time|zeit|tempo|temps|tiempo|waktu)\s*[=<]\s*([0-9]+(?:[.,][0-9]+)?)\s*ms", re.I)


def parse_ping_rtt(text: str) -> float | None:
    """Round-trip time in milliseconds from one ``ping`` reply, or None if there was no reply line.

    Linux/macOS print ``time=1.23 ms``; Windows prints ``time=1ms`` or ``time<1ms`` (counted as 1 ms there, since
    Windows doesn't measure below one millisecond)."""
    m = _RTT_RE.search(text or "")
    if not m:
        return None
    try:
        v = float(m.group(1).replace(",", "."))
    except ValueError:
        return None
    if "<" in m.group(0):
        v = max(v, 1.0)
    return round(v, 2) if 0 <= v < 60_000 else None


def ping_rtt(ip: str, timeout_s: float = 1.0) -> tuple[bool, float | None]:
    """(answered, round-trip ms). The time is None when the reply didn't include one."""
    try:
        flags = 0x08000000 if sys.platform == "win32" else 0
        r = subprocess.run(
            ping_cmd(ip, timeout_s), capture_output=True, text=True, errors="replace", timeout=timeout_s + 2, creationflags=flags
        )
    except (OSError, subprocess.SubprocessError):
        return False, None
    if r.returncode != 0:
        return False, None
    return True, parse_ping_rtt(r.stdout)


def ping(ip: str, timeout_s: float = 1.0) -> bool:
    return ping_rtt(ip, timeout_s)[0]


def udp_poke(ip: str) -> None:
    """Send one empty UDP datagram to the discard port. Its only purpose is to
    make the OS resolve the MAC (ARP) for devices that ignore ping."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.sendto(b"", (ip, 9))
    except OSError:
        pass
    finally:
        s.close()


def sweep(network: ipaddress.IPv4Network, workers: int = 128, timeout_s: float = 1.0) -> dict[str, float | None]:
    """Wake every host in ``network``. Returns the IPs that answered ping, each with its measured round-trip time
    in ms (None when the reply had no time)."""
    hosts = [str(h) for h in network.hosts()]
    for ip in hosts:
        udp_poke(ip)
    alive: dict[str, float | None] = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for ip, (ok, rtt) in zip(hosts, pool.map(lambda h: ping_rtt(h, timeout_s), hosts)):
            if ok:
                alive[ip] = rtt
    return alive


# --- extra details -------------------------------------------------------


def reverse_dns(ip: str, timeout_s: float = 1.0) -> str:
    with ThreadPoolExecutor(max_workers=1) as pool:
        fut = pool.submit(socket.gethostbyaddr, ip)
        try:
            name = fut.result(timeout=timeout_s)[0]
        except Exception:
            return ""
    if not name or name == ip:
        return ""
    for suffix in (".lan", ".local", ".home", ".localdomain", ".home.arpa", ".router", ".domain"):
        if name.lower().endswith(suffix):
            name = name[: -len(suffix)]
    return name


def open_ports(ip: str, ports: list[int] | None = None, timeout_s: float = 0.35) -> list[int]:
    found = []
    for port in ports or COMMON_PORTS:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(timeout_s)
        try:
            if s.connect_ex((ip, port)) == 0:
                found.append(port)
        except OSError:
            pass
        finally:
            s.close()
    return found
