"""Read-only SNMP v2c: a switch's name, its LLDP neighbours and which port each MAC was learned on. Standard library only.

Look, don't touch: this module can only build GetRequest, GetNextRequest and GetBulkRequest. There is no code that
builds a SetRequest, so it can't change anything on a switch. It only talks to private IPv4 addresses, and the
community string comes from ``WHOSONMYWIFI_SNMP_COMMUNITY`` (never guessed, never logged, never saved).

Limits: SNMP v2c sends the community in clear text, so use it on a management network you trust. SNMP v3 is not
supported yet (its encryption needs AES, which the standard library doesn't have).

The BER parser is written for untrusted input: every length is checked against the buffer, nesting is capped, and
a walk stops at a row limit, an overall deadline, or the first OID that doesn't move forward.
"""

from __future__ import annotations

import ipaddress
import os
import secrets
import socket
import time
from dataclasses import dataclass, field

from . import netinfo
from .models import safe_text

COMMUNITY_ENV = "WHOSONMYWIFI_SNMP_COMMUNITY"
PORT = 161
TIMEOUT = 2.0
RETRIES = 1
MAX_ROWS = 5000
DEADLINE = 30.0
MAX_DEPTH = 8
MAX_PACKET = 65507

GET, GETNEXT, RESPONSE, GETBULK = 0xA0, 0xA1, 0xA2, 0xA5
REQUESTS = (GET, GETNEXT, GETBULK)  # SetRequest (0xA3) is deliberately absent
END_OF_MIB, NO_SUCH = 0x82, (0x80, 0x81)

SYS_DESCR = "1.3.6.1.2.1.1.1.0"
SYS_UPTIME = "1.3.6.1.2.1.1.3.0"
SYS_NAME = "1.3.6.1.2.1.1.5.0"
IF_DESCR = "1.3.6.1.2.1.2.2.1.2"
IF_NAME = "1.3.6.1.2.1.31.1.1.1.1"
BASE_PORT_IFINDEX = "1.3.6.1.2.1.17.1.4.1.2"
FDB_PORT = "1.3.6.1.2.1.17.4.3.1.2"  # BRIDGE-MIB dot1dTpFdbPort.<mac>
QFDB_PORT = "1.3.6.1.2.1.17.7.1.2.2.1.2"  # Q-BRIDGE-MIB dot1qTpFdbPort.<fdb>.<mac>
LLDP_LOC_PORT_DESC = "1.0.8802.1.1.2.1.3.7.1.4"
LLDP_LOC_PORT_ID = "1.0.8802.1.1.2.1.3.7.1.3"
LLDP_REM_CHASSIS = "1.0.8802.1.1.2.1.4.1.1.5"
LLDP_REM_PORT_ID = "1.0.8802.1.1.2.1.4.1.1.7"
LLDP_REM_PORT_DESC = "1.0.8802.1.1.2.1.4.1.1.8"
LLDP_REM_SYS_NAME = "1.0.8802.1.1.2.1.4.1.1.9"
# lldpRemManAddrIfSubtype.<time>.<local port>.<index>.<addr subtype>.<addr length>.<addr bytes>: the neighbour's
# management address sits in the index, so walking this one column is enough to learn it.
LLDP_REM_MAN_ADDR_IF = "1.0.8802.1.1.2.1.4.2.1.3"


class SnmpError(RuntimeError):
    pass


# BER encoding ------------------------------------------------------------------------------------------------------
def _len(n: int) -> bytes:
    if n < 0x80:
        return bytes([n])
    out = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(out)]) + out


def _tlv(tag: int, body: bytes) -> bytes:
    return bytes([tag]) + _len(len(body)) + body


def _int(v: int) -> bytes:
    return _tlv(0x02, v.to_bytes(max(1, (v.bit_length() + 8) // 8), "big", signed=True))


def _oid(oid: str) -> bytes:
    parts = [int(x) for x in oid.strip(".").split(".")]
    if len(parts) < 2 or parts[0] > 2 or any(p < 0 for p in parts):
        raise ValueError(f"bad OID {oid!r}")
    out = bytearray([parts[0] * 40 + parts[1]])
    for p in parts[2:]:
        chunk = [p & 0x7F]
        p >>= 7
        while p:
            chunk.append(0x80 | (p & 0x7F))
            p >>= 7
        out += bytes(reversed(chunk))
    return _tlv(0x06, bytes(out))


def request(pdu: int, oids: list[str], community: str, request_id: int, max_repetitions: int = 25) -> bytes:
    """One SNMP v2c request packet. Only read requests can be built."""
    if pdu not in REQUESTS:
        raise ValueError("only Get, GetNext and GetBulk requests are allowed")
    binds = b"".join(_tlv(0x30, _oid(o) + b"\x05\x00") for o in oids)
    second, third = (0, max_repetitions) if pdu == GETBULK else (0, 0)
    body = _int(request_id) + _int(second) + _int(third) + _tlv(0x30, binds)
    return _tlv(0x30, _int(1) + _tlv(0x04, community.encode()) + _tlv(pdu, body))


# BER decoding (untrusted input) ------------------------------------------------------------------------------------
def _read(buf: bytes, pos: int, end: int) -> tuple[int, int, int]:
    """(tag, start of value, end of value) of the TLV at ``pos``; raises on anything out of bounds."""
    if pos + 2 > end:
        raise SnmpError("truncated")
    tag, first = buf[pos], buf[pos + 1]
    pos += 2
    if first & 0x80:
        n = first & 0x7F
        if n == 0 or n > 4 or pos + n > end:
            raise SnmpError("bad length")
        length = int.from_bytes(buf[pos : pos + n], "big")
        pos += n
    else:
        length = first
    if pos + length > end:
        raise SnmpError("length past end")
    return tag, pos, pos + length


def _decode_oid(raw: bytes) -> str:
    if not raw or len(raw) > 128:
        raise SnmpError("bad OID")
    first = raw[0]
    parts = [min(first // 40, 2), first - 40 * min(first // 40, 2)]
    val = 0
    for b in raw[1:]:
        val = (val << 7) | (b & 0x7F)
        if val > 0xFFFFFFFF:
            raise SnmpError("OID part too big")
        if not b & 0x80:
            parts.append(val)
            val = 0
    if raw[-1] & 0x80:
        raise SnmpError("bad OID")
    return ".".join(str(p) for p in parts)


def _value(tag: int, raw: bytes):
    if tag in (0x02, 0x41, 0x42, 0x43, 0x46) and len(raw) > 9:
        raise SnmpError("integer too long")  # 64-bit counters need 9 bytes at most
    if tag == 0x02:
        return int.from_bytes(raw, "big", signed=True) if raw else 0
    if tag in (0x41, 0x42, 0x43, 0x46):
        return int.from_bytes(raw, "big") if raw else 0
    if tag == 0x04:
        return bytes(raw)
    if tag == 0x40 and len(raw) == 4:
        return ".".join(str(b) for b in raw)
    if tag == 0x06:
        return _decode_oid(raw)
    if tag == END_OF_MIB:
        return EndOfMib
    if tag in NO_SUCH or tag == 0x05:
        return None
    return bytes(raw)


class _End:
    def __repr__(self) -> str:
        return "endOfMibView"


EndOfMib = _End()


def parse_response(buf: bytes, request_id: int | None = None) -> list[tuple[str, object]]:
    """Varbinds of a GetResponse, checked from the outside in. Raises SnmpError on anything unexpected."""
    if len(buf) > MAX_PACKET:
        raise SnmpError("packet too big")
    tag, s, e = _read(buf, 0, len(buf))
    if tag != 0x30:
        raise SnmpError("not an SNMP message")
    tag, vs, ve = _read(buf, s, e)
    if tag != 0x02 or _value(tag, buf[vs:ve]) != 1:
        raise SnmpError("not SNMP v2c")
    tag, cs, ce = _read(buf, ve, e)
    if tag != 0x04:
        raise SnmpError("no community")
    tag, ps, pe = _read(buf, ce, e)
    if tag != RESPONSE:
        raise SnmpError("not a response")
    fields = []
    pos = ps
    for _ in range(3):
        tag, a, b = _read(buf, pos, pe)
        if tag != 0x02 or b - a > 5:
            raise SnmpError("bad PDU header")
        fields.append(int.from_bytes(buf[a:b], "big", signed=True))
        pos = b
    rid, err, _idx = fields
    if request_id is not None and rid != request_id:
        raise SnmpError("request id mismatch")
    if err:
        raise SnmpError(f"device error {err}")
    tag, ls, le = _read(buf, pos, pe)
    if tag != 0x30:
        raise SnmpError("no varbind list")
    out: list[tuple[str, object]] = []
    pos = ls
    while pos < le:
        tag, bs, be = _read(buf, pos, le)
        if tag != 0x30:
            raise SnmpError("bad varbind")
        tag, os_, oe = _read(buf, bs, be)
        if tag != 0x06:
            raise SnmpError("varbind without OID")
        oid = _decode_oid(buf[os_:oe])
        vtag, va, vb = _read(buf, oe, be)
        out.append((oid, _value(vtag, buf[va:vb])))
        pos = be
        if len(out) > MAX_ROWS:
            raise SnmpError("too many varbinds")
    return out


# transport ---------------------------------------------------------------------------------------------------------
def check_host(host: str) -> str:
    """The switch must be a private IPv4 address (same ranges the scanner accepts)."""
    try:
        ip = ipaddress.IPv4Address(host.strip())
    except ValueError:
        raise SnmpError("not an IPv4 address") from None
    if not netinfo.is_home_range(ipaddress.IPv4Network(f"{ip}/32")):
        raise SnmpError("not a private address")
    return str(ip)


def community_from_env(env: dict[str, str] | None = None) -> str:
    value = (os.environ if env is None else env).get(COMMUNITY_ENV, "")
    if not value:
        raise SnmpError(f"set {COMMUNITY_ENV}")
    return value


@dataclass
class Client:
    host: str
    community: str
    port: int = PORT
    timeout: float = TIMEOUT
    deadline: float = field(default=0.0)

    def __post_init__(self) -> None:
        self.host = check_host(self.host)
        self.deadline = self.deadline or time.monotonic() + DEADLINE

    def _ask(self, pdu: int, oids: list[str]) -> list[tuple[str, object]]:
        rid = secrets.randbelow(2**31 - 1) + 1
        packet = request(pdu, oids, self.community, rid)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            for _ in range(RETRIES + 1):
                left = self.deadline - time.monotonic()
                if left <= 0:
                    raise SnmpError("timed out")
                s.settimeout(min(self.timeout, left))
                s.sendto(packet, (self.host, self.port))
                try:
                    while True:
                        left = self.deadline - time.monotonic()
                        if left <= 0:
                            raise SnmpError("timed out")  # stray packets can't keep us waiting past the deadline
                        s.settimeout(min(self.timeout, left))
                        data, addr = s.recvfrom(MAX_PACKET)
                        if addr[0] != self.host or addr[1] != self.port:
                            continue  # only the switch we asked may answer
                        try:
                            return parse_response(data, rid)
                        except SnmpError as exc:
                            if "mismatch" in str(exc):
                                continue  # a late answer to an earlier retry
                            raise
                except socket.timeout:
                    continue
        raise SnmpError("no answer (wrong community, SNMP off, or a firewall)")

    def get(self, oids: list[str]) -> dict[str, object]:
        return {o: v for o, v in self._ask(GET, oids) if v is not None and v is not EndOfMib}

    def walk(self, root: str) -> list[tuple[str, object]]:
        """Every row under ``root``, with GetBulk. Stops at the row limit, the deadline, or an OID that doesn't move on."""
        out: list[tuple[str, object]] = []
        prefix = root + "."
        last = root
        while len(out) < MAX_ROWS:
            rows = self._ask(GETBULK, [last])
            if not rows:
                break
            for oid, val in rows:
                if not oid.startswith(prefix) or val is EndOfMib:
                    return out
                if _key(oid) <= _key(last):
                    return out  # a device that doesn't move forward would loop forever
                out.append((oid, val))
                last = oid
        return out


def _key(oid: str) -> tuple[int, ...]:
    return tuple(int(x) for x in oid.split("."))


# reading a switch --------------------------------------------------------------------------------------------------
def _text(v: object, limit: int = 120) -> str:
    if isinstance(v, bytes):
        v = v.decode("utf-8", "replace")
    return safe_text(v if v is not None else "", limit)


def _mac_bytes(v: object) -> str:
    """Six raw bytes are a MAC unless they read as plain text (a port called "ether2" is also six bytes)."""
    if isinstance(v, bytes) and len(v) == 6 and not all(32 <= b < 127 for b in v):
        return ":".join(f"{b:02x}" for b in v)
    return _text(v, 60)


def _suffix(oid: str, root: str) -> list[int]:
    return [int(x) for x in oid[len(root) + 1 :].split(".")] if oid.startswith(root + ".") else []


def port_names(
    if_names: list[tuple[str, object]], if_descr: list[tuple[str, object]], base: list[tuple[str, object]]
) -> dict[int, str]:
    """Bridge port number -> interface name (ifName, else ifDescr, else "port N")."""
    by_if: dict[int, str] = {}
    for root, rows in ((IF_DESCR, if_descr), (IF_NAME, if_names)):
        for oid, val in rows:
            idx = _suffix(oid, root)
            if len(idx) == 1 and _text(val):
                by_if[idx[0]] = _text(val, 40)
    out = {}
    for oid, val in base:
        idx = _suffix(oid, BASE_PORT_IFINDEX)
        if len(idx) == 1 and isinstance(val, int):
            out[idx[0]] = by_if.get(val, f"port {idx[0]}")
    return out


def fdb(rows: list[tuple[str, object]], qrows: list[tuple[str, object]]) -> dict[str, int]:
    """MAC -> bridge port, from BRIDGE-MIB or (when that is empty, as on many VLAN-aware switches) Q-BRIDGE-MIB."""
    out: dict[str, int] = {}
    for root, data in ((FDB_PORT, rows), (QFDB_PORT, qrows)):
        for oid, val in data:
            idx = _suffix(oid, root)[-6:]
            if len(idx) == 6 and all(0 <= b <= 255 for b in idx) and isinstance(val, int) and val > 0:
                out.setdefault(":".join(f"{b:02x}" for b in idx), val)
    return out


def lldp_mgmt(rows: list[tuple[str, object]]) -> dict[tuple[int, int, int], str]:
    """Each LLDP neighbour's IPv4 management address, from the index of lldpRemManAddrTable. Others are ignored."""
    out: dict[tuple[int, int, int], str] = {}
    for oid, _ in rows:
        idx = _suffix(oid, LLDP_REM_MAN_ADDR_IF)
        # time, port, index, subtype 1 (IPv4), length 4, four bytes
        if len(idx) == 9 and idx[3] == 1 and idx[4] == 4 and all(0 <= b <= 255 for b in idx[5:]):
            out.setdefault((idx[0], idx[1], idx[2]), ".".join(str(b) for b in idx[5:]))
    return out


def lldp(rem_name, rem_port, rem_port_desc, rem_chassis, loc_desc, loc_id, man=()) -> list[dict]:
    """LLDP neighbours: local port, neighbour's system name, its port, chassis id and (if sent) management address."""
    local: dict[int, str] = {}
    for root, loc in ((LLDP_LOC_PORT_ID, loc_id), (LLDP_LOC_PORT_DESC, loc_desc)):
        for oid, val in loc:
            idx = _suffix(oid, root)
            if len(idx) == 1 and _text(val):
                local[idx[0]] = _text(val, 40)
    found: dict[tuple[int, int, int], dict] = {}
    for root, data, key in (
        (LLDP_REM_SYS_NAME, rem_name, "name"),
        (LLDP_REM_PORT_ID, rem_port, "port"),
        (LLDP_REM_PORT_DESC, rem_port_desc, "port_desc"),
        (LLDP_REM_CHASSIS, rem_chassis, "chassis"),
    ):
        for oid, val in data:
            idx = _suffix(oid, root)
            if len(idx) != 3:
                continue
            r = found.setdefault((idx[0], idx[1], idx[2]), {"local_port": local.get(idx[1], f"port {idx[1]}")})
            r[key] = _mac_bytes(val) if key in ("chassis", "port") else _text(val, 80)
    for k, ip in lldp_mgmt(list(man)).items():
        if k in found:
            found[k]["mgmt"] = ip
    return [found[k] for k in sorted(found)]


def uptime(ticks: object) -> int | None:
    return int(ticks) // 100 if isinstance(ticks, int) else None


def read_switch(host: str, community: str, client: Client | None = None) -> dict:
    """Everything the ``snmp`` command shows, read in a handful of requests. Missing MIBs just give empty lists."""
    c = client or Client(host, community)

    def walk(root: str) -> list[tuple[str, object]]:
        try:
            return c.walk(root)
        except SnmpError as exc:
            if "timed out" in str(exc) or "no answer" in str(exc):
                raise
            return []

    sysinfo = c.get([SYS_NAME, SYS_DESCR, SYS_UPTIME])
    ports = port_names(walk(IF_NAME), walk(IF_DESCR), walk(BASE_PORT_IFINDEX))
    table = fdb(walk(FDB_PORT), walk(QFDB_PORT))
    neighbours = lldp(
        walk(LLDP_REM_SYS_NAME), walk(LLDP_REM_PORT_ID), walk(LLDP_REM_PORT_DESC), walk(LLDP_REM_CHASSIS),
        walk(LLDP_LOC_PORT_DESC), walk(LLDP_LOC_PORT_ID), walk(LLDP_REM_MAN_ADDR_IF),
    )  # fmt: skip
    per_port: dict[int, list[str]] = {}
    for mac, port in table.items():
        per_port.setdefault(port, []).append(mac)
    return {
        "host": c.host,
        "name": _text(sysinfo.get(SYS_NAME), 80),
        "description": _text(sysinfo.get(SYS_DESCR), 200),
        "uptime_s": uptime(sysinfo.get(SYS_UPTIME)),
        "neighbours": neighbours,
        "ports": [{"port": p, "name": ports.get(p, f"port {p}"), "macs": sorted(per_port[p])} for p in sorted(per_port)],
    }
