"""NetBIOS name lookup: ask a Windows PC or Samba box for its own computer name.

One standard "node status" query (RFC 1002, section 4.2.17) per device, unicast to UDP 137, read-only.
This is what ``nbtstat -A <ip>`` does. Nothing is changed on the device.
"""

from __future__ import annotations

import os
import socket
import struct

# "*" padded to 16 bytes and first-level encoded (RFC 1001, section 14.1).
_WILDCARD = b"CK" + b"A" * 30
NBSTAT, IN_CLASS = 0x21, 0x01
GROUP_FLAG = 0x8000


def build_query(txid: int | None = None) -> bytes:
    txid = os.getpid() & 0xFFFF if txid is None else txid
    header = struct.pack("!HHHHHH", txid, 0, 1, 0, 0, 0)
    return header + bytes([32]) + _WILDCARD + b"\x00" + struct.pack("!HH", NBSTAT, IN_CLASS)


def parse_node_status(data: bytes) -> str:
    """Return the machine name (unique name with suffix 0x00) from a node status response, or ""."""
    try:
        _txid, flags, _qd, ancount, _ns, _ar = struct.unpack_from("!HHHHHH", data, 0)
        if not flags & 0x8000 or ancount < 1:
            return ""
        off = 12
        while True:  # the answer's RR_NAME: plain labels, or a compression pointer
            length = data[off]
            if length == 0:
                off += 1
                break
            if length & 0xC0 == 0xC0:
                off += 2
                break
            off += 1 + length
        rtype, _rclass, _ttl, rdlen = struct.unpack_from("!HHIH", data, off)
        off += 10
        if rtype != NBSTAT or rdlen < 1:
            return ""
        count = data[off]
        off += 1
        names = []
        for _ in range(count):
            raw = data[off : off + 15]
            suffix = data[off + 15]
            (nflags,) = struct.unpack_from("!H", data, off + 16)
            off += 18
            if len(raw) < 15:
                break
            names.append((raw.decode("ascii", "replace").rstrip(" \x00"), suffix, nflags))
    except (IndexError, struct.error):
        return ""
    for name, suffix, nflags in names:
        if suffix == 0x00 and not nflags & GROUP_FLAG and name and name.isprintable():
            return name
    return ""


def lookup(ip: str, timeout_s: float = 0.8) -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(timeout_s)
    try:
        s.sendto(build_query(), (ip, 137))
        data, addr = s.recvfrom(2048)
        return parse_node_status(data) if addr[0] == ip else ""
    except OSError:
        return ""
    finally:
        s.close()
