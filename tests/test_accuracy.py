"""Accuracy: every name, vendor and type shown for a real scan has a real source, and says how sure it is."""

from __future__ import annotations

import ipaddress
import struct

import pytest

from whosonmywifi import discover, netbios, netinfo, scan, ssdp
from whosonmywifi.classify import guess
from whosonmywifi.demo import demo_result
from whosonmywifi.models import Device

NET = ipaddress.IPv4Network("192.168.1.0/24")


# NetBIOS ---------------------------------------------------------------------------------


def _nbstat_answer(names: list[tuple[str, int, int]]) -> bytes:
    header = struct.pack("!HHHHHH", 7, 0x8400, 0, 1, 0, 0)
    rr_name = bytes([32]) + b"CK" + b"A" * 30 + b"\x00"
    body = bytes([len(names)])
    for name, suffix, flags in names:
        body += name.encode().ljust(15, b" ") + bytes([suffix]) + struct.pack("!H", flags)
    body += b"\x00" * 46  # adapter statistics that follow the names
    return header + rr_name + struct.pack("!HHIH", 0x21, 1, 0, len(body)) + body


def test_netbios_query_is_a_standard_node_status_request():
    q = netbios.build_query(txid=0)
    assert q[:12] == struct.pack("!HHHHHH", 0, 0, 1, 0, 0, 0)
    assert q[12] == 32 and q[13:45] == b"CK" + b"A" * 30
    assert q[-4:] == struct.pack("!HH", 0x21, 1)


def test_netbios_picks_the_machine_name_not_the_workgroup():
    data = _nbstat_answer([("WORKGROUP", 0x00, 0x8400), ("DESKTOP-RAKA", 0x20, 0x0400), ("DESKTOP-RAKA", 0x00, 0x0400)])
    assert netbios.parse_node_status(data) == "DESKTOP-RAKA"


@pytest.mark.parametrize("data", [b"", b"\x00" * 11, _nbstat_answer([("WORKGROUP", 0x00, 0x8400)])])
def test_netbios_garbage_or_group_only_gives_no_name(data):
    assert netbios.parse_node_status(data) == ""


# SSDP / UPnP --------------------------------------------------------------------------------

TV_ANSWER = (
    b"HTTP/1.1 200 OK\r\nCACHE-CONTROL: max-age=1800\r\nLOCATION: http://192.168.1.30:9197/dmr\r\n"
    b"SERVER: Linux/4.1 UPnP/1.0 Samsung-TV\r\nST: upnp:rootdevice\r\n\r\n"
)


def test_msearch_is_a_plain_discover_on_the_local_group():
    msg = ssdp.build_msearch().decode()
    assert msg.startswith("M-SEARCH * HTTP/1.1\r\n") and "239.255.255.250:1900" in msg and '"ssdp:discover"' in msg


def test_ssdp_collect_only_trusts_the_scanned_network_and_the_device_itself():
    answers = [
        ("192.168.1.30", TV_ANSWER),
        ("192.168.1.30", TV_ANSWER),  # duplicates are normal, one device
        ("10.9.9.9", TV_ANSWER),  # not our network
        ("192.168.1.40", TV_ANSWER),  # points at another device's description: don't follow it
        ("192.168.1.41", b"garbage"),
    ]
    found = ssdp.collect(answers, NET)
    assert set(found) == {"192.168.1.30", "192.168.1.40"}
    assert found["192.168.1.30"].location == "http://192.168.1.30:9197/dmr"
    assert found["192.168.1.40"].location == ""
    assert "Samsung" in found["192.168.1.30"].server


def test_ssdp_description_parse_handles_namespaces_and_entities():
    xml = (
        '<?xml version="1.0"?><root xmlns="urn:schemas-upnp-org:device-1-0"><device>'
        "<dev:friendlyName>[TV] Samsung 7 Series &amp; Soundbar</dev:friendlyName>"
        "<manufacturer>Samsung Electronics</manufacturer><modelName>QE55Q70</modelName></device></root>"
    )
    assert ssdp.parse_description(xml) == ("[TV] Samsung 7 Series & Soundbar", "Samsung Electronics", "QE55Q70")
    assert ssdp.parse_description("<root/>") == ("", "", "")


@pytest.mark.parametrize(
    "loc,ok", [("http://192.168.1.30:80/d.xml", True), ("https://192.168.1.30/d.xml", False), ("http://evil.example/d", False)]
)
def test_ssdp_location_must_point_back_at_the_device(loc, ok):
    assert ssdp.location_ok(loc, "192.168.1.30") is ok


# Stale ARP entries ---------------------------------------------------------------------------

NEIGH = """192.168.1.1 dev wlan0 lladdr 02:00:00:00:00:01 REACHABLE
192.168.1.20 dev wlan0 lladdr 02:00:00:00:00:20 STALE
192.168.1.21 dev wlan0  FAILED
192.168.1.22 dev wlan0  INCOMPLETE
"""


def test_neigh_states_include_failed_entries():
    assert discover.parse_neigh_states(NEIGH) == {
        "192.168.1.1": "REACHABLE",
        "192.168.1.20": "STALE",
        "192.168.1.21": "FAILED",
        "192.168.1.22": "INCOMPLETE",
    }


def test_unconfirmed_neighbors_drops_only_devices_that_left(monkeypatch):
    monkeypatch.setattr(discover.sys, "platform", "linux")
    monkeypatch.setattr(discover, "udp_poke", lambda ip: None)
    monkeypatch.setattr(discover, "_run", lambda cmd, timeout=5.0: NEIGH.replace("STALE", "REACHABLE"))
    assert discover.unconfirmed_neighbors({"192.168.1.20", "192.168.1.21"}, wait_s=0) == {"192.168.1.21"}


# Type confidence --------------------------------------------------------------------------------


def test_gateway_is_certain():
    assert guess(Device(ip="192.168.1.1", is_gateway=True))[2] == "high"


def test_agreeing_signals_are_high_confidence():
    dtype, _, conf = guess(Device(ip="192.168.1.9", hostname="EPSON-L3250", open_ports=[631, 9100], vendor="Epson"))
    assert (dtype, conf) == ("printer", "high")


def test_private_mac_guess_is_low_confidence():
    assert guess(Device(ip="192.168.1.9", randomized_mac=True)) == ("phone", "private (randomized) MAC", "low")


def test_unknown_has_no_confidence():
    assert guess(Device(ip="192.168.1.9")) == ("unknown", "", "")


def test_every_demo_device_carries_a_confidence():
    for d in demo_result("en", seed=1).devices:
        assert (d.type_confidence == "") == (d.device_type == "unknown")
        assert d.type_confidence in ("", "low", "medium", "high")


# A whole real-mode scan with the network faked out -------------------------------------------------


@pytest.fixture
def fake_network(monkeypatch):
    local = netinfo.LocalNet(ip="192.168.1.10", network=NET, gateway="192.168.1.1")
    monkeypatch.setattr(discover, "sweep", lambda net, workers=128, timeout_s=1.0: {"192.168.1.1", "192.168.1.22"})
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


def test_real_scan_reports_only_what_it_measured(fake_network):
    res = scan.run_scan(scan.ScanOptions(), store=None, local=fake_network)
    by_ip = {d.ip: d for d in res.devices}

    assert "192.168.1.20" not in by_ip  # stale ARP entry is not shown as online
    assert by_ip["192.168.1.30"].hostname == "Living Room TV" and by_ip["192.168.1.30"].name_source == "upnp"
    assert by_ip["192.168.1.30"].model == "LG OLED55"
    assert by_ip["192.168.1.45"].name_source == "upnp" and "ssdp" in by_ip["192.168.1.45"].sources
    phone = by_ip["192.168.1.22"]
    assert phone.randomized_mac and phone.vendor == "" and phone.name_source == "mdns"

    assert not res.demo and res.bandwidth_source == ""
    assert all(d.rx_bps is None and d.tx_bps is None for d in res.devices)  # no router: no traffic numbers
    for d in res.devices:
        assert (d.type_confidence == "") == (d.device_type == "unknown")


def test_private_mac_never_gets_a_vendor(monkeypatch, fake_network):
    monkeypatch.setattr(scan, "lookup_vendor", lambda mac: "Apple")
    res = scan.run_scan(scan.ScanOptions(), store=None, local=fake_network)
    assert next(d for d in res.devices if d.ip == "192.168.1.22").vendor == ""
    assert next(d for d in res.devices if d.ip == "192.168.1.30").vendor == "Apple"


def test_demo_is_always_labeled():
    res = demo_result("en")
    assert res.demo and res.bandwidth_source == "demo" and all(d.sources == ["demo"] for d in res.devices)
