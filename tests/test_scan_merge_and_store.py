import ipaddress

from whosonmywifi.models import Device
from whosonmywifi.routers.base import HostInfo, RouterData
from whosonmywifi.scan import finalize, merge_router, sort_key
from whosonmywifi.store import Store


def test_merge_router_fills_names_and_bandwidth_inside_lan_only():
    devs = {"192.168.88.21": Device(ip="192.168.88.21", mac="9c:2e:a1:5a:6b:21")}
    rd = RouterData(
        hosts={
            "192.168.88.21": HostInfo(hostname="Redmi", rx_bps=5.0, tx_bps=1.0),
            "192.168.88.30": HostInfo(mac="c8:08:e9:10:20:30", hostname="LG-TV"),
            "10.9.9.9": HostInfo(mac="aa:bb:cc:dd:ee:ff"),
        }
    )
    merge_router(devs, rd, ipaddress.IPv4Network("192.168.88.0/24"))
    assert devs["192.168.88.21"].hostname == "Redmi" and devs["192.168.88.21"].rx_bps == 5.0
    assert "192.168.88.30" in devs and "10.9.9.9" not in devs


def test_store_known_and_new_detection(tmp_path):
    store = Store(tmp_path / "s.json")
    net = "192.168.88.0/24"
    a = Device(ip="192.168.88.21", mac="9c:2e:a1:5a:6b:21")
    finalize([a], store, net)
    assert a.is_new is False  # first scan never flags everything as new
    b = Device(ip="192.168.88.66", mac="de:ad:be:ef:66:66")
    a2 = Device(ip="192.168.88.21", mac="9c:2e:a1:5a:6b:21")
    finalize([a2, b], store, net)
    assert b.is_new is True and a2.is_new is False
    store.add_known("9C:2E:A1:5A:6B:21", "HP Mama")
    store.save()
    again = Store(tmp_path / "s.json")
    assert again.label_for("9c:2e:a1:5a:6b:21") == "HP Mama"


def test_sort_gateway_then_self_then_ip():
    devs = [
        Device(ip="192.168.1.20"),
        Device(ip="192.168.1.3", is_self=True),
        Device(ip="192.168.1.100"),
        Device(ip="192.168.1.1", is_gateway=True),
    ]
    assert [d.ip for d in sorted(devs, key=sort_key)] == ["192.168.1.1", "192.168.1.3", "192.168.1.20", "192.168.1.100"]
