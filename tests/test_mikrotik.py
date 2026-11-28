import ipaddress
import socket
import threading

import pytest

from whosonmywifi.routers import mikrotik as mt
from whosonmywifi.routers.base import RouterData


@pytest.mark.parametrize("n", [0, 1, 0x7F, 0x80, 0x3FFF, 0x4000, 0x1FFFFF, 0x200000, 0xFFFFFFF, 0x10000000])
def test_length_roundtrip(n):
    data = mt.encode_length(n)
    reader = mt._Reader(_Buf(data).recv)
    assert reader.read_length() == n


class _Buf:
    def __init__(self, data):
        self.data = data

    def recv(self, n):
        out, self.data = self.data[:n], self.data[n:]
        return out


def test_sentence_roundtrip():
    words = ["!re", "=address=192.168.88.10", "=host-name=Budi", ".tag=1"]
    r = mt._Reader(_Buf(mt.encode_sentence(words)).recv)
    kind, attrs = mt.parse_sentence(r.read_sentence())
    assert kind == "!re" and attrs["address"] == "192.168.88.10" and attrs["host-name"] == "Budi"


def test_parse_queues_only_single_hosts():
    rows = [
        {"target": "192.168.88.10/32", "rate": "400000/2000000", "bytes": "1000/5000"},
        {"target": "192.168.88.0/24", "rate": "1/1"},
        {"target": "192.168.88.11/32", "rate": "0/0", "disabled": "true"},
    ]
    q = mt.parse_queues(rows)
    assert list(q) == ["192.168.88.10"]
    assert q["192.168.88.10"].rx_bps == 2000000 and q["192.168.88.10"].tx_bps == 400000
    assert q["192.168.88.10"].rx_bytes == 5000


def test_aggregate_torch_averages_sections():
    lan = ipaddress.IPv4Network("192.168.88.0/24")
    rows = [
        {".section": "0", "src-address": "192.168.88.10", "dst-address": "1.1.1.1", "tx": "1000", "rx": "100"},
        {".section": "0", "src-address": "8.8.8.8", "dst-address": "192.168.88.10", "tx": "1000", "rx": "100"},
        {".section": "1", "src-address": "192.168.88.10", "dst-address": "1.1.1.1", "tx": "4000", "rx": "400"},
        {"!done": "1"},
    ]
    out = mt.aggregate_torch(rows, lan)
    assert out["192.168.88.10"].rx_bps == pytest.approx(3000)  # (2000 + 4000) / 2
    assert out["192.168.88.10"].tx_bps == pytest.approx(300)


class FakeRouterOS(threading.Thread):
    """Tiny RouterOS API server that answers the plugin's read-only commands."""

    def __init__(self):
        super().__init__(daemon=True)
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(1)
        self.port = self.srv.getsockname()[1]
        self.commands = []

    def send(self, conn, *sentences):
        for words in sentences:
            conn.sendall(mt.encode_sentence(words))

    def run(self):
        conn, _ = self.srv.accept()
        reader = mt._Reader(conn.recv)
        try:
            while True:
                words = reader.read_sentence()
                cmd = words[0]
                self.commands.append(cmd)
                if cmd == "/login":
                    self.send(conn, ["!done"])
                elif cmd == "/ip/dhcp-server/lease/print":
                    self.send(
                        conn,
                        [
                            "!re",
                            "=address=192.168.88.21",
                            "=mac-address=9C:2E:A1:5A:6B:21",
                            "=host-name=Redmi-Note-13",
                            "=class-id=android-dhcp-14",
                        ],
                        ["!re", "=address=192.168.88.99", "=mac-address=24:62:AB:EE:40:40", "=host-name=esp-lampu"],
                        ["!re", "=address=192.168.88.60", "=mac-address=64:EB:8C:60:60:60", "=comment=Printer lantai 2"],
                        ["!done"],
                    )
                elif cmd == "/ip/arp/print":
                    self.send(conn, ["!re", "=address=192.168.88.50", "=mac-address=64:EB:8C:50:50:50"], ["!done"])
                elif cmd == "/queue/simple/print":
                    self.send(conn, ["!re", "=target=192.168.88.21/32", "=rate=100000/900000", "=bytes=10/20"], ["!done"])
                else:
                    self.send(conn, ["!trap", "=message=no such command"], ["!done"])
        except mt.RouterOSError:
            pass
        finally:
            conn.close()


def test_mikrotik_collect_against_fake_router():
    fake = FakeRouterOS()
    fake.start()
    src = mt.MikroTikSource("127.0.0.1", "reader", "secret", port=fake.port, lan=ipaddress.IPv4Network("192.168.88.0/24"))
    data = src.collect(sample_seconds=3)
    assert isinstance(data, RouterData)
    assert data.bandwidth_source == "queue"
    assert data.hosts["192.168.88.21"].hostname == "Redmi-Note-13"
    assert data.hosts["192.168.88.21"].mac == "9c:2e:a1:5a:6b:21"
    assert data.hosts["192.168.88.21"].rx_bps == 900000
    assert data.hosts["192.168.88.21"].vendor_class == "android-dhcp-14"
    assert data.hosts["192.168.88.21"].name_from == "dhcp"
    assert data.hosts["192.168.88.99"].vendor_class == ""
    # A comment is a name someone typed on the router, not one the device sent: kept apart.
    assert (data.hosts["192.168.88.60"].hostname, data.hosts["192.168.88.60"].name_from) == ("Printer lantai 2", "comment")
    assert data.hosts["192.168.88.50"].mac == "64:eb:8c:50:50:50"
    # read-only: every command the plugin sent is a login or a print
    assert all(c == "/login" or c.endswith("/print") for c in fake.commands), fake.commands


def test_trap_raises():
    fake = FakeRouterOS()
    fake.start()
    with mt.RouterOSClient("127.0.0.1", port=fake.port) as api:
        api.login("a", "b")
        with pytest.raises(mt.RouterOSError, match="no such command"):
            api.talk(["/system/reboot"])
