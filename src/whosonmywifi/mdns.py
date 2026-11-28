"""Minimal mDNS reverse lookup: ask a device directly for its own name.

Apple devices, many Android phones, Chromecasts, printers and Linux boxes with
Avahi answer ``<reversed-ip>.in-addr.arpa PTR`` on UDP 5353 with names like
``Budis-iPhone.local``. One query per device, unicast, read-only.
"""

from __future__ import annotations

import os
import socket
import struct


def build_query(ip: str, txid: int | None = None) -> bytes:
    txid = os.getpid() & 0xFFFF if txid is None else txid
    name = ".".join(reversed(ip.split("."))) + ".in-addr.arpa"
    qname = b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\x00"
    header = struct.pack("!HHHHHH", txid, 0, 1, 0, 0, 0)
    # QTYPE=PTR(12), QCLASS=IN with the "unicast response" bit set
    return header + qname + struct.pack("!HH", 12, 0x8001)


def _read_name(data: bytes, offset: int, depth: int = 0) -> tuple[str, int]:
    labels = []
    jumped_end = None
    while True:
        if offset >= len(data) or depth > 20:
            raise ValueError("bad name")
        length = data[offset]
        if length == 0:
            offset += 1
            break
        if length & 0xC0 == 0xC0:
            ptr = struct.unpack("!H", data[offset : offset + 2])[0] & 0x3FFF
            if jumped_end is None:
                jumped_end = offset + 2
            name, _ = _read_name(data, ptr, depth + 1)
            labels.append(name)
            offset = jumped_end
            return ".".join(x for x in labels if x), offset
        labels.append(data[offset + 1 : offset + 1 + length].decode("utf-8", errors="replace"))
        offset += 1 + length
    return ".".join(labels), (jumped_end if jumped_end is not None else offset)


def parse_ptr_response(data: bytes) -> str:
    if len(data) < 12:
        return ""
    _, flags, qd, an, ns, ar = struct.unpack("!HHHHHH", data[:12])
    if not flags & 0x8000:
        return ""
    off = 12
    for _ in range(qd):
        _, off = _read_name(data, off)
        off += 4
    for _ in range(an + ns + ar):
        _, off = _read_name(data, off)
        rtype, _rclass, _ttl, rdlen = struct.unpack("!HHIH", data[off : off + 10])
        off += 10
        if rtype == 12:
            name, _ = _read_name(data, off)
            return name
        off += rdlen
    return ""


def clean_name(name: str) -> str:
    name = name.rstrip(".")
    if name.lower().endswith(".local"):
        name = name[:-6]
    return name


def lookup(ip: str, timeout_s: float = 0.8) -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(timeout_s)
    try:
        s.sendto(build_query(ip), (ip, 5353))
        data, _ = s.recvfrom(4096)
        return clean_name(parse_ptr_response(data))
    except (OSError, ValueError, struct.error):
        return ""
    finally:
        s.close()
