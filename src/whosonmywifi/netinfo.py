"""Find the network this computer is on right now (IP, prefix, gateway).

Standard library only. Works on Linux, macOS and Windows by reading the
usual system commands. The scan target is *always* derived from here:
there is deliberately no option to scan an arbitrary range.
"""

from __future__ import annotations

import ipaddress
import re
import socket
import subprocess
import sys
from dataclasses import dataclass

MAX_HOSTS = 1024  # bigger than a /22 gets clamped to the /24 around us


@dataclass
class LocalNet:
    ip: str
    network: ipaddress.IPv4Network
    gateway: str = ""
    clamped_from: str = ""

    @property
    def cidr(self) -> str:
        return str(self.network)


def _run(cmd: list[str], timeout: float = 5.0) -> str:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, errors="replace")
        return out.stdout or ""
    except (OSError, subprocess.SubprocessError):
        return ""


def local_ip() -> str:
    """IP of the interface used for the default route. Sends no packet."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))  # TEST-NET-1, never routed; connect() on UDP sends nothing
        return s.getsockname()[0]
    except OSError:
        return ""
    finally:
        s.close()


# --- prefix length -------------------------------------------------------


def parse_ip_addr(output: str, ip: str) -> int | None:
    """Linux ``ip -o -4 addr show`` -> prefix length for ``ip``."""
    m = re.search(rf"inet {re.escape(ip)}/(\d+)", output)
    return int(m.group(1)) if m else None


def parse_ifconfig(output: str, ip: str) -> int | None:
    """macOS/BSD ``ifconfig`` -> prefix length (netmask can be hex or dotted)."""
    m = re.search(rf"inet {re.escape(ip)}\s+netmask\s+(\S+)", output)
    if not m:
        return None
    mask = m.group(1)
    try:
        if mask.startswith("0x"):
            return bin(int(mask, 16)).count("1")
        return ipaddress.IPv4Network(f"0.0.0.0/{mask}").prefixlen
    except ValueError:
        return None


def parse_ipconfig(output: str, ip: str) -> int | None:
    """Windows ``ipconfig`` -> prefix length. Language-agnostic: finds the first
    dotted mask after the line holding our IP."""
    lines = output.splitlines()
    for i, line in enumerate(lines):
        if ip in line:
            for nxt in lines[i + 1 : i + 4]:
                m = re.search(r"(255\.\d+\.\d+\.\d+)", nxt)
                if m:
                    try:
                        return ipaddress.IPv4Network(f"0.0.0.0/{m.group(1)}").prefixlen
                    except ValueError:
                        return None
    return None


def prefix_len(ip: str) -> int | None:
    if sys.platform.startswith("linux"):
        return parse_ip_addr(_run(["ip", "-o", "-4", "addr", "show"]), ip)
    if sys.platform == "darwin" or "bsd" in sys.platform:
        return parse_ifconfig(_run(["ifconfig"]), ip)
    if sys.platform == "win32":
        return parse_ipconfig(_run(["ipconfig"]), ip)
    return None


# --- default gateway -----------------------------------------------------


def parse_proc_route(text: str) -> str:
    for line in text.splitlines()[1:]:
        parts = line.split()
        if len(parts) > 2 and parts[1] == "00000000":
            try:
                return socket.inet_ntoa(bytes.fromhex(parts[2])[::-1])
            except (ValueError, OSError):
                continue
    return ""


def parse_route_get(output: str) -> str:
    m = re.search(r"gateway:\s*(\d+\.\d+\.\d+\.\d+)", output)
    return m.group(1) if m else ""


def parse_route_print(output: str) -> str:
    m = re.search(r"^\s*0\.0\.0\.0\s+0\.0\.0\.0\s+(\d+\.\d+\.\d+\.\d+)", output, re.M)
    return m.group(1) if m else ""


def default_gateway() -> str:
    if sys.platform.startswith("linux"):
        try:
            with open("/proc/net/route") as f:
                gw = parse_proc_route(f.read())
            if gw:
                return gw
        except OSError:
            pass
        m = re.search(r"default via (\d+\.\d+\.\d+\.\d+)", _run(["ip", "route"]))
        return m.group(1) if m else ""
    if sys.platform == "darwin" or "bsd" in sys.platform:
        return parse_route_get(_run(["route", "-n", "get", "default"]))
    if sys.platform == "win32":
        return parse_route_print(_run(["route", "print", "-4"]))
    return ""


# --- putting it together -------------------------------------------------

HOME_RANGES = [ipaddress.IPv4Network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10")]


def is_home_range(net: ipaddress.IPv4Network) -> bool:
    """Private LAN ranges only: RFC 1918, plus CGNAT 100.64/10 that some ISP modems hand out."""
    return any(net.subnet_of(r) for r in HOME_RANGES)


def build_localnet(ip: str, prefix: int | None, gateway: str = "") -> LocalNet:
    if prefix is None or prefix < 8 or prefix > 30:
        prefix = 24
    network = ipaddress.IPv4Network(f"{ip}/{prefix}", strict=False)
    clamped = ""
    if network.num_addresses > MAX_HOSTS:
        clamped = str(network)
        network = ipaddress.IPv4Network(f"{ip}/24", strict=False)
    return LocalNet(ip=ip, network=network, gateway=gateway, clamped_from=clamped)


def detect() -> LocalNet | None:
    ip = local_ip()
    if not ip or ip.startswith("127."):
        return None
    return build_localnet(ip, prefix_len(ip), default_gateway())
