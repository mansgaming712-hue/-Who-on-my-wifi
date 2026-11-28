"""MikroTik RouterOS API plugin (read-only).

Reads:
  * /ip/dhcp-server/lease  -> hostnames and MACs
  * /ip/arp                -> MACs for static/non-DHCP devices
  * /queue/simple          -> per-device traffic, if you have one queue per device
  * /tool/torch            -> otherwise, a short live traffic sample per device

Never writes anything to the router. Create a dedicated user with the
``read,api,test`` policies (``test`` is only needed for torch). See
docs/MIKROTIK.md.
"""

from __future__ import annotations

import hashlib
import ipaddress
import socket
import ssl
from collections import defaultdict

from ..oui import is_valid_mac, normalize_mac
from .base import HostInfo, RouterData, RouterSource


class RouterOSError(Exception):
    pass


# --- wire protocol -------------------------------------------------------


def encode_length(n: int) -> bytes:
    if n < 0x80:
        return bytes([n])
    if n < 0x4000:
        return (n | 0x8000).to_bytes(2, "big")
    if n < 0x200000:
        return (n | 0xC00000).to_bytes(3, "big")
    if n < 0x10000000:
        return (n | 0xE0000000).to_bytes(4, "big")
    return b"\xf0" + n.to_bytes(4, "big")


def encode_word(word: str) -> bytes:
    raw = word.encode("utf-8")
    return encode_length(len(raw)) + raw


def encode_sentence(words: list[str]) -> bytes:
    return b"".join(encode_word(w) for w in words) + b"\x00"


class _Reader:
    def __init__(self, recv):
        self._recv = recv

    def _exact(self, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            chunk = self._recv(n - len(buf))
            if not chunk:
                raise RouterOSError("connection closed by router")
            buf += chunk
        return buf

    def read_length(self) -> int:
        b0 = self._exact(1)[0]
        if b0 < 0x80:
            return b0
        if b0 < 0xC0:
            return ((b0 & 0x3F) << 8) | self._exact(1)[0]
        if b0 < 0xE0:
            return ((b0 & 0x1F) << 16) | int.from_bytes(self._exact(2), "big")
        if b0 < 0xF0:
            return ((b0 & 0x0F) << 24) | int.from_bytes(self._exact(3), "big")
        return int.from_bytes(self._exact(4), "big")

    def read_sentence(self) -> list[str]:
        words: list[str] = []
        while True:
            n = self.read_length()
            if n == 0:
                return words
            words.append(self._exact(n).decode("utf-8", errors="replace"))


def parse_sentence(words: list[str]) -> tuple[str, dict[str, str]]:
    kind = words[0] if words else ""
    attrs: dict[str, str] = {}
    for w in words[1:]:
        if w.startswith("="):
            key, _, val = w[1:].partition("=")
            attrs[key] = val
        elif w.startswith(".tag="):
            attrs[".tag"] = w[5:]
    return kind, attrs


class RouterOSClient:
    def __init__(self, host: str, port: int | None = None, use_ssl: bool = False, verify_tls: bool = True, timeout: float = 10.0):
        self.host = host
        self.port = port or (8729 if use_ssl else 8728)
        sock = socket.create_connection((host, self.port), timeout=timeout)
        if use_ssl:
            ctx = ssl.create_default_context()
            if not verify_tls:
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
            sock = ctx.wrap_socket(sock, server_hostname=host)
        self.sock = sock
        self.reader = _Reader(sock.recv)

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def talk(self, words: list[str]) -> list[dict[str, str]]:
        self.sock.sendall(encode_sentence(words))
        rows: list[dict[str, str]] = []
        while True:
            kind, attrs = parse_sentence(self.reader.read_sentence())
            if kind == "!re":
                rows.append(attrs)
            elif kind == "!done":
                if attrs:
                    rows.append({"!done": "1", **attrs})
                return rows
            elif kind == "!trap":
                # keep reading until !done, then raise
                msg = attrs.get("message", "error")
                while kind != "!done":
                    kind, _ = parse_sentence(self.reader.read_sentence())
                raise RouterOSError(msg)
            elif kind == "!fatal":
                raise RouterOSError(" ".join(attrs.values()) or "fatal")

    def login(self, user: str, password: str) -> None:
        rows = self.talk(["/login", f"=name={user}", f"=password={password}"])
        ret = next((r.get("ret") for r in rows if r.get("ret")), None)
        if ret:  # RouterOS < 6.43 challenge/response
            digest = hashlib.md5(b"\x00" + password.encode() + bytes.fromhex(ret)).hexdigest()  # noqa: S324 (RouterOS protocol)
            self.talk(["/login", f"=name={user}", f"=response=00{digest}"])


# --- data helpers --------------------------------------------------------


def _split_pair(val: str) -> tuple[float | None, float | None]:
    """RouterOS simple queue fields look like "upload/download"."""
    try:
        up, down = val.split("/")
        return float(up), float(down)
    except (ValueError, AttributeError):
        return None, None


def parse_queues(rows: list[dict[str, str]]) -> dict[str, HostInfo]:
    out: dict[str, HostInfo] = {}
    for r in rows:
        if r.get("disabled") == "true":
            continue
        target = r.get("target", "")
        ips = [t.split("/")[0] for t in target.split(",") if t.endswith("/32")]
        if len(ips) != 1:
            continue  # only per-device queues say anything about one device
        up_rate, down_rate = _split_pair(r.get("rate", ""))
        up_bytes, down_bytes = _split_pair(r.get("bytes", ""))
        out[ips[0]] = HostInfo(
            tx_bps=up_rate,
            rx_bps=down_rate,
            tx_bytes=int(up_bytes) if up_bytes is not None else None,
            rx_bytes=int(down_bytes) if down_bytes is not None else None,
        )
    return out


def aggregate_torch(rows: list[dict[str, str]], lan: ipaddress.IPv4Network) -> dict[str, HostInfo]:
    """Average per-device rates over torch sections.

    Torch on the LAN-side interface: ``tx`` = router -> device (download),
    ``rx`` = device -> router (upload). Rates are bits per second.
    """
    per_section: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0]))
    for r in rows:
        if "!done" in r:
            continue
        section = r.get(".section", "0")
        for key in ("src-address", "dst-address"):
            addr = r.get(key, "")
            try:
                if ipaddress.IPv4Address(addr) in lan:
                    acc = per_section[section][addr]
                    acc[0] += float(r.get("tx", 0) or 0)
                    acc[1] += float(r.get("rx", 0) or 0)
                    break
            except ValueError:
                continue
    sums: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])
    n = max(1, len(per_section))
    for sec in per_section.values():
        for ip, (tx, rx) in sec.items():
            sums[ip][0] += tx
            sums[ip][1] += rx
    return {ip: HostInfo(rx_bps=tx / n, tx_bps=rx / n) for ip, (tx, rx) in sums.items()}


class MikroTikSource(RouterSource):
    """MikroTik RouterOS API (DHCP leases, ARP, per-device traffic). Read-only."""

    name = "mikrotik"

    def collect(self, sample_seconds: int = 3) -> RouterData:
        opts = self.options
        data = RouterData()
        lan = opts.get("lan")
        with RouterOSClient(
            self.host,
            port=opts.get("port"),
            use_ssl=bool(opts.get("ssl")),
            verify_tls=not opts.get("insecure"),
        ) as api:
            api.login(self.user, self.password)

            for r in api.talk(["/ip/dhcp-server/lease/print"]):
                ip = r.get("active-address") or r.get("address", "")
                mac = r.get("active-mac-address") or r.get("mac-address", "")
                if not ip:
                    continue
                info = data.hosts.setdefault(ip, HostInfo())
                if is_valid_mac(mac):
                    info.mac = normalize_mac(mac)
                if r.get("host-name"):
                    info.hostname, info.name_from = r["host-name"], "dhcp"
                elif r.get("comment"):
                    info.hostname, info.name_from = r["comment"], "comment"
                if r.get("class-id"):
                    info.vendor_class = r["class-id"]

            for r in api.talk(["/ip/arp/print"]):
                ip, mac = r.get("address", ""), r.get("mac-address", "")
                if ip and is_valid_mac(mac):
                    data.hosts.setdefault(ip, HostInfo()).mac = normalize_mac(mac)

            queues: dict[str, HostInfo] = {}
            for cmd in (["/queue/simple/print", "=stats="], ["/queue/simple/print"]):
                try:
                    queues = parse_queues(api.talk(cmd))
                    break
                except RouterOSError:
                    continue
            if queues:
                data.bandwidth_source = "queue"
                for ip, q in queues.items():
                    h = data.hosts.setdefault(ip, HostInfo())
                    h.rx_bps, h.tx_bps, h.rx_bytes, h.tx_bytes = q.rx_bps, q.tx_bps, q.rx_bytes, q.tx_bytes
            elif sample_seconds > 0 and lan is not None:
                iface = opts.get("interface") or self._guess_interface(api, lan)
                try:
                    rows = api.talk(
                        [
                            "/tool/torch",
                            f"=interface={iface}",
                            "=src-address=0.0.0.0/0",
                            "=dst-address=0.0.0.0/0",
                            f"=duration={int(sample_seconds)}s",
                        ]
                    )
                    for ip, t in aggregate_torch(rows, lan).items():
                        h = data.hosts.setdefault(ip, HostInfo())
                        h.rx_bps, h.tx_bps = t.rx_bps, t.tx_bps
                    data.bandwidth_source = f"torch:{iface}"
                    data.bandwidth_seconds = int(sample_seconds)
                except RouterOSError as exc:
                    data.notes.append(
                        f"torch unavailable ({exc}); give the API user the 'test' policy (some RouterOS versions also want 'sniff')"
                    )
        return data

    @staticmethod
    def _guess_interface(api: RouterOSClient, lan: ipaddress.IPv4Network) -> str:
        try:
            for r in api.talk(["/ip/address/print"]):
                addr = r.get("address", "")
                if addr and ipaddress.IPv4Interface(addr).ip in lan:
                    return r.get("interface", "bridge")
        except Exception:
            pass
        return "bridge"
