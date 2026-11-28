"""Evidence: every fact shown for a device says where it came from, so a user can check it against the raw source."""

from __future__ import annotations

import json

from whosonmywifi import cli, scan
from whosonmywifi.demo import demo_result
from whosonmywifi.i18n import STRINGS, T
from whosonmywifi.models import Device
from whosonmywifi.render import render_evidence
from whosonmywifi.routers.base import HostInfo, RouterData


def _sources(d: Device, fld: str) -> set[str]:
    return {e["source"] for e in d.evidence if e["field"] == fld}


def test_real_scan_records_the_source_of_each_fact(fake_network):
    res = scan.run_scan(scan.ScanOptions(), store=None, local=fake_network)
    by_ip = {d.ip: d for d in res.devices}

    gw = by_ip["192.168.1.1"]
    assert _sources(gw, "ip") == {"arp", "ping"} and _sources(gw, "mac") == {"arp"}
    assert _sources(gw, "role") == {"route"}
    tv = by_ip["192.168.1.30"]  # in the ARP table, ignores ping, answered UPnP
    assert _sources(tv, "ip") == {"arp", "ssdp"} and _sources(tv, "name") == {"upnp"} and _sources(tv, "model") == {"upnp"}
    phone = by_ip["192.168.1.22"]
    assert _sources(phone, "name") == {"mdns"}
    assert _sources(phone, "vendor") == {"macbit"}  # private MAC: says why there is no maker, never guesses one
    speaker = by_ip["192.168.1.45"]  # answered UPnP only, no MAC seen
    assert _sources(speaker, "ip") == {"ssdp"} and not _sources(speaker, "mac")
    me = by_ip["192.168.1.10"]
    assert "self" in _sources(me, "ip")
    for d in res.devices:
        assert d.evidence, d.ip
        assert not _sources(d, "traffic")  # no router: nothing claims to have measured traffic
        for e in d.evidence:
            assert set(e) == {"field", "value", "source", "detail", "at"} and e["at"] > 0


def test_vendor_from_oui_names_the_prefix(monkeypatch, fake_network):
    monkeypatch.setattr(scan, "lookup_vendor", lambda mac: "Routerboard.com")
    res = scan.run_scan(scan.ScanOptions(), store=None, local=fake_network)
    gw = next(d for d in res.devices if d.ip == "192.168.1.1")
    [ev] = [e for e in gw.evidence if e["field"] == "vendor"]
    assert ev["source"] == "oui" and ev["value"] == "Routerboard.com" and ev["detail"] == "48:8F:5A"


def test_router_lease_and_traffic_are_marked_as_router(fake_network):
    devices = {"192.168.1.40": Device(ip="192.168.1.40")}
    rd = RouterData(
        hosts={"192.168.1.40": HostInfo(mac="AA:BB:CC:00:00:40", hostname="android-tv", rx_bps=1200.0, tx_bps=300.0)},
        bandwidth_source="MikroTik",
        bandwidth_seconds=3,
    )
    scan.merge_router(devices, rd, fake_network.network)
    d = devices["192.168.1.40"]
    assert _sources(d, "mac") == {"router"} and _sources(d, "name") == {"router"} and _sources(d, "traffic") == {"router"}
    assert next(e for e in d.evidence if e["field"] == "mac")["value"] == "aa:bb:cc:00:00:40"


def test_same_fact_from_the_same_source_is_recorded_once():
    d = Device(ip="192.168.1.5")
    d.add_evidence("ip", "192.168.1.5", "ping")
    d.add_evidence("ip", "192.168.1.5", "ping")
    d.add_evidence("ports", [80, 443], "tcp")
    assert len(d.evidence) == 2 and d.evidence[1]["value"] == "80, 443"


def test_demo_evidence_is_marked_demo():
    res = demo_result("en", seed=1)
    for d in res.devices:
        assert d.evidence and all(e["detail"] == "demo" or e["field"] == "type" for e in d.evidence)


def test_every_source_and_field_has_both_languages():
    res = demo_result("en", seed=1)
    used = {("evs_" + e["source"]) for d in res.devices for e in d.evidence} | {
        ("evf_" + e["field"]) for d in res.devices for e in d.evidence
    }
    used |= {f"evs_{s}" for s in ("arp", "ping", "ssdp", "router", "mdns", "netbios", "upnp", "dns", "oui", "macbit")}
    used |= {f"evs_{s}" for s in ("rules", "ai", "tcp", "self", "route", "label", "demo")}
    for lang in ("en", "id"):
        assert used <= set(STRINGS[lang]), used - set(STRINGS[lang])


def test_render_evidence_lists_ip_mac_and_sources():
    res = demo_result("en", seed=1)
    out = render_evidence(res, T("en"), color=False)
    assert "192.168.88.30" in out and "c8:08:e9:10:20:30" in out
    assert "ARP table" in out and "IEEE vendor list" in out and "demo" in out.lower()
    assert "Last seen" in out
    out_id = render_evidence(res, T("id"), color=False)
    assert "Terakhir kelihatan" in out_id and "tabel ARP" in out_id


def test_cli_evidence_flag_and_json(capsys):
    assert cli.main(["scan", "--demo", "--evidence", "--no-color", "--lang", "en"]) == 0
    out = capsys.readouterr().out
    assert "Evidence: where each fact came from" in out
    assert cli.main(["scan", "--demo", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert all("evidence" in d and d["evidence"] for d in data["devices"])
