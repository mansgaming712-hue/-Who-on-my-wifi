import ipaddress

import pytest

from whosonmywifi import discover, netinfo, scan, ssdp

NET = ipaddress.IPv4Network("192.168.1.0/24")


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    """Never touch the real user config dir in tests."""
    monkeypatch.setenv("WHOSONMYWIFI_HOME", str(tmp_path / "home"))
    for var in ("WHOSONMYWIFI_LANG", "WHOSONMYWIFI_AI", "LC_ALL", "LC_MESSAGES", "LANGUAGE"):
        monkeypatch.delenv(var, raising=False)
    from whosonmywifi import classify, oui

    oui._table.cache_clear()
    classify.load_rules.cache_clear()
    yield


@pytest.fixture
def fake_network(monkeypatch):
    local = netinfo.LocalNet(ip="192.168.1.10", network=NET, gateway="192.168.1.1")
    monkeypatch.setattr(discover, "sweep", lambda net, workers=128, timeout_s=1.0: {"192.168.1.1": 2.4, "192.168.1.22": None})
    monkeypatch.setattr(
        discover,
        "read_arp_table",
        lambda: {
            "192.168.1.1": "48:8f:5a:11:22:01",
            "192.168.1.20": "f0:2f:74:aa:bb:20",  # cached, but the laptop already left
            "192.168.1.22": "3a:91:c4:7d:e2:22",  # private MAC
            "192.168.1.30": "c8:08:e9:10:20:30",  # ignores ping, still here
        },
    )
    monkeypatch.setattr(discover, "unconfirmed_neighbors", lambda ips, **kw: {"192.168.1.20"} & ips)
    tv = ssdp.UpnpInfo(location="http://192.168.1.30:9197/dmr", friendly_name="Living Room TV", manufacturer="LG", model="OLED55")
    speaker = ssdp.UpnpInfo(friendly_name="Kitchen speaker")
    monkeypatch.setattr(scan.ssdp, "discover", lambda net: {"192.168.1.30": tv, "192.168.1.45": speaker})
    monkeypatch.setattr(scan.mdns, "lookup", lambda ip: "iPhone" if ip == "192.168.1.22" else "")
    monkeypatch.setattr(scan.netbios, "lookup", lambda ip: "")
    monkeypatch.setattr(discover, "reverse_dns", lambda ip: "")
    monkeypatch.setattr(discover, "open_ports", lambda ip: [])
    return local
