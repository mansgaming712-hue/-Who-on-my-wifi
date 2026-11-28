"""Read-only SNMP: encoder, untrusted-input parser, walks, and a fake switch on 127.0.0.1."""

import json
import random
import socket
import threading
import time

import pytest

from whosonmywifi import cli, snmp
from whosonmywifi.snmp import _int, _oid, _read, _tlv

COMMUNITY = "ro-test"


def _val(v) -> bytes:
    if isinstance(v, bytes):
        return _tlv(0x04, v)
    if isinstance(v, tuple):  # (tag, raw)
        return _tlv(v[0], v[1])
    return _int(v)


def response(
    rid: int, binds: list[tuple[str, object]], err: int = 0, version: int = 1, community: bytes = COMMUNITY.encode()
) -> bytes:
    vb = b"".join(_tlv(0x30, _oid(o) + _val(v)) for o, v in binds)
    pdu = _int(rid) + _int(err) + _int(0) + _tlv(0x30, vb)
    return _tlv(0x30, _int(version) + _tlv(0x04, community) + _tlv(0xA2, pdu))


def parse_request(buf: bytes):
    _, s, e = _read(buf, 0, len(buf))
    _, vs, ve = _read(buf, s, e)
    _, cs, ce = _read(buf, ve, e)
    tag, ps, pe = _read(buf, ce, e)
    vals, pos = [], ps
    for _ in range(3):
        _, a, b = _read(buf, pos, pe)
        vals.append(int.from_bytes(buf[a:b], "big", signed=True))
        pos = b
    _, ls, le = _read(buf, pos, pe)
    oids, pos = [], ls
    while pos < le:
        _, bs, be = _read(buf, pos, le)
        _, os_, oe = _read(buf, bs, be)
        oids.append(snmp._decode_oid(buf[os_:oe]))
        pos = be
    return tag, buf[cs:ce].decode(), vals, oids


MAC_A = (0x02, 0x00, 0x5E, 0x10, 0x00, 0x0A)
MAC_B = (0x02, 0x00, 0x5E, 0x10, 0x00, 0x0B)
MIB = {
    snmp.SYS_DESCR: b"Test switch\x1b[31m 8 ports",
    snmp.SYS_UPTIME: (0x43, (100 * 86400 * 3).to_bytes(4, "big")),
    snmp.SYS_NAME: b"SW-Test",
    snmp.IF_NAME + ".1": b"ge1",
    snmp.IF_NAME + ".8": b"ge8",
    snmp.BASE_PORT_IFINDEX + ".1": 1,
    snmp.BASE_PORT_IFINDEX + ".8": 8,
    snmp.FDB_PORT + "." + ".".join(map(str, MAC_A)): 1,
    snmp.FDB_PORT + "." + ".".join(map(str, MAC_B)): 8,
    snmp.LLDP_LOC_PORT_ID + ".8": b"ge8",
    snmp.LLDP_REM_SYS_NAME + ".0.8.1": b"Core-Router",
    snmp.LLDP_REM_PORT_ID + ".0.8.1": b"ether2",
    snmp.LLDP_REM_CHASSIS + ".0.8.1": bytes([2, 0, 0x5E, 0x10, 0, 1]),
}


class FakeSwitch:
    """A UDP SNMP agent that answers Get and GetBulk from MIB. ``loop`` makes it repeat the same OID forever."""

    def __init__(self, mib=None, loop: bool = False, community: str = COMMUNITY):
        self.mib = dict(mib or MIB)
        self.loop, self.community = loop, community
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        self.requests: list[tuple[int, list[str]]] = []
        self.stop = False
        threading.Thread(target=self.run, daemon=True).start()

    def ordered(self):
        return sorted(self.mib, key=snmp._key)

    def run(self):
        self.sock.settimeout(0.2)
        while not self.stop:
            try:
                data, addr = self.sock.recvfrom(65535)
            except (socket.timeout, OSError):
                continue
            tag, community, (rid, _a, reps), oids = parse_request(data)
            self.requests.append((tag, oids))
            if community != self.community:
                continue  # real agents stay silent on a wrong community
            if tag == snmp.GET:
                binds = [(o, self.mib.get(o, (0x80, b""))) for o in oids]
            else:
                start = oids[0]
                if self.loop:
                    binds = [(start + ".1", 1)] * 3
                else:
                    later = [o for o in self.ordered() if snmp._key(o) > snmp._key(start)][: max(1, reps)]
                    binds = [(o, self.mib[o]) for o in later] or [(start, (0x82, b""))]
            self.sock.sendto(response(rid, binds), addr)

    def close(self):
        self.stop = True
        self.sock.close()


@pytest.fixture
def loopback_ok(monkeypatch):
    """The fake switch lives on 127.0.0.1; let the private-address check accept it for these tests only."""
    monkeypatch.setattr(snmp.netinfo, "is_home_range", lambda net: True)


def test_only_read_requests_can_be_built():
    assert snmp.SnmpError is not None
    for pdu in (snmp.GET, snmp.GETNEXT, snmp.GETBULK):
        assert snmp.request(pdu, ["1.3.6.1.2.1.1.5.0"], "c", 7)
    with pytest.raises(ValueError):
        snmp.request(0xA3, ["1.3.6.1.2.1.1.5.0"], "c", 7)  # SetRequest
    assert not hasattr(snmp, "set")


@pytest.mark.parametrize("oid", ["1.3.6.1.2.1.1.5.0", "1.0.8802.1.1.2.1.4.1.1.9.0.8.1", "1.3.6.1.4.1.4294967295.128.16383"])
def test_oid_round_trip(oid):
    raw = _oid(oid)
    assert snmp._decode_oid(raw[2:]) == oid


def test_parses_a_response():
    rows = snmp.parse_response(response(42, [(snmp.SYS_NAME, b"sw"), (snmp.SYS_UPTIME, (0x43, b"\x01\x00"))]), 42)
    assert rows == [(snmp.SYS_NAME, b"sw"), (snmp.SYS_UPTIME, 256)]


@pytest.mark.parametrize(
    "packet",
    [
        b"",
        b"\x30",
        b"\x30\x05\x02\x01\x01",  # length past end
        b"\x30\x84\xff\xff\xff\xff",  # huge length
        b"\x30\x89" + b"\x00" * 20,  # length of length too long
        response(1, [], version=0),  # SNMP v1
        response(2, []),  # request id mismatch (we expect 1)
        response(1, [], err=2),  # device error
        response(1, [(snmp.SYS_UPTIME, (0x43, b"\x01" * 40))]),  # absurdly long integer
    ],
)
def test_refuses_bad_packets(packet):
    with pytest.raises(snmp.SnmpError):
        snmp.parse_response(packet, 1)


def test_random_bytes_only_raise_snmp_error():
    rnd = random.Random(5)
    good = response(9, [(snmp.SYS_NAME, b"x" * 40)])
    for _ in range(3000):
        buf = bytearray(good)
        for _ in range(rnd.randint(1, 6)):
            buf[rnd.randrange(len(buf))] = rnd.randrange(256)
        try:
            snmp.parse_response(bytes(buf), 9)
        except snmp.SnmpError:
            pass


def test_check_host_private_ipv4_only():
    assert snmp.check_host("192.168.88.2") == "192.168.88.2"
    for bad in ("198.51.100.8", "switch.example", "", "fe80::1", "203.0.113.5"):
        with pytest.raises(snmp.SnmpError):
            snmp.check_host(bad)


def test_community_only_from_env():
    with pytest.raises(snmp.SnmpError):
        snmp.community_from_env({})
    assert snmp.community_from_env({snmp.COMMUNITY_ENV: "abc"}) == "abc"


def test_reads_a_fake_switch(loopback_ok):
    sw = FakeSwitch()
    try:
        c = snmp.Client("127.0.0.1", COMMUNITY, port=sw.port, timeout=1)
        info = snmp.read_switch("127.0.0.1", COMMUNITY, client=c)
    finally:
        sw.close()
    assert info["name"] == "SW-Test"
    assert "\x1b" not in info["description"]  # escape codes from the device are cleaned
    assert info["uptime_s"] == 3 * 86400
    assert info["neighbours"] == [{"local_port": "ge8", "name": "Core-Router", "port": "ether2", "chassis": "02:00:5e:10:00:01"}]
    assert info["ports"] == [
        {"port": 1, "name": "ge1", "macs": ["02:00:5e:10:00:0a"]},
        {"port": 8, "name": "ge8", "macs": ["02:00:5e:10:00:0b"]},
    ]
    assert all(tag in (snmp.GET, snmp.GETBULK) for tag, _ in sw.requests)


def test_walk_stops_when_the_switch_loops(loopback_ok):
    sw = FakeSwitch(loop=True)
    try:
        rows = snmp.Client("127.0.0.1", COMMUNITY, port=sw.port, timeout=1).walk("1.3.6.1.2.1.17.4.3.1.2")
    finally:
        sw.close()
    assert len(rows) == 1


def test_wrong_community_gives_a_clear_error_quickly(loopback_ok):
    sw = FakeSwitch(community="other")
    try:
        with pytest.raises(snmp.SnmpError, match="no answer"):
            snmp.Client("127.0.0.1", COMMUNITY, port=sw.port, timeout=0.3).get([snmp.SYS_NAME])
    finally:
        sw.close()


def test_cli_demo_and_json(capsys):
    assert cli.main(["snmp", "--demo", "--lang", "en"]) == 0
    out = capsys.readouterr().out
    assert "SW-Lantai-1" in out and "[DEMO]" in out and "Port 24" in out and "Read only" in out
    assert cli.main(["snmp", "--demo", "--json", "--lang", "id"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["demo"] is True and data["ports"][0]["devices"][0]["name"]


def test_cli_refuses_without_community_or_public_host(capsys, monkeypatch):
    monkeypatch.delenv(snmp.COMMUNITY_ENV, raising=False)
    assert cli.main(["snmp", "192.168.88.2", "--lang", "en"]) == 1
    assert snmp.COMMUNITY_ENV in capsys.readouterr().err
    assert cli.main(["snmp", "198.51.100.8", "--lang", "id"]) == 1
    assert "alamat privat" in capsys.readouterr().err


def test_stray_packets_cannot_hold_past_the_deadline(loopback_ok, monkeypatch):
    """Packets from someone else keep arriving with no gap; the client still gives up at its deadline."""

    class Noisy:
        def __init__(self, *a):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def settimeout(self, t):
            pass

        def sendto(self, data, addr):
            pass

        def recvfrom(self, n):
            time.sleep(0.005)
            return b"junk", ("127.0.0.1", 9)  # never the switch's port

    monkeypatch.setattr(snmp.socket, "socket", Noisy)
    c = snmp.Client("127.0.0.1", COMMUNITY, port=161, timeout=0.2, deadline=time.monotonic() + 0.5)
    start = time.monotonic()
    with pytest.raises(snmp.SnmpError, match="timed out"):
        c.get([snmp.SYS_NAME])
    assert time.monotonic() - start < 2
