"""Stage 3 detection: DHCP vendor class from router leases, the vendor list update, IPv6-only hosts."""

from __future__ import annotations

import gzip
import io
import ipaddress
import socket

import pytest

from whosonmywifi import cli, netinfo, oui
from whosonmywifi.classify import guess
from whosonmywifi.models import Device
from whosonmywifi.routers.base import HostInfo, RouterData
from whosonmywifi.scan import merge_router
from whosonmywifi.store import config_dir

NET = ipaddress.IPv4Network("192.168.1.0/24")


@pytest.mark.parametrize(
    "kw,dtype,conf",
    [
        # Option 60 alone: the OS says what it is, one signal, so "likely".
        ({"vendor_class": "android-dhcp-14"}, "phone", "medium"),
        ({"vendor_class": "MSFT 5.0"}, "computer", "medium"),
        # A private MAC with an Android class: still a phone, now with a real reason.
        ({"vendor_class": "android-dhcp-13", "mac": "3a:91:c4:7d:e2:22", "randomized_mac": True}, "phone", "medium"),
        # Agreeing name and class: sure.
        ({"vendor_class": "android-dhcp-14", "hostname": "Redmi-Note-13", "vendor": "Xiaomi"}, "phone", "high"),
        # Android TV boxes send the Android class too; their own name decides, and the conflict keeps it at "likely".
        ({"vendor_class": "android-dhcp-11", "hostname": "MiBox-S"}, "media", "medium"),
        # Classes we don't know add nothing.
        ({"vendor_class": "udhcp 1.36.1"}, "unknown", ""),
    ],
)
def test_vendor_class_signal(kw, dtype, conf):
    got, reason, confidence = guess(Device(ip="192.168.1.5", **kw))
    assert (got, confidence) == (dtype, conf), reason
    if kw["vendor_class"].startswith(("android", "MSFT")) and dtype in ("phone", "computer"):
        assert "dhcp class" in reason


def test_router_lease_class_and_comment_become_evidence():
    devices = {"192.168.1.20": Device(ip="192.168.1.20", mac="9c:2e:a1:5a:6b:21")}
    rd = RouterData(
        hosts={
            "192.168.1.20": HostInfo(
                mac="9c:2e:a1:5a:6b:21", hostname="Redmi-Note-13", name_from="dhcp", vendor_class="android-dhcp-14\x1b[2J"
            ),
            "192.168.1.30": HostInfo(mac="64:eb:8c:60:60:60", hostname="Printer lantai 2", name_from="comment"),
        }
    )
    merge_router(devices, rd, NET)
    phone, printer = devices["192.168.1.20"], devices["192.168.1.30"]
    assert phone.vendor_class == "android-dhcp-14[2J"  # control characters from the router are dropped
    ev = {(e["field"], e["detail"]) for e in phone.evidence}
    assert ("vendor_class", "DHCP class-id (option 60)") in ev and ("name", "DHCP host-name") in ev
    assert ("name", "lease comment") in {(e["field"], e["detail"]) for e in printer.evidence}
    assert printer.vendor_class == ""


def _fake_csv(n: int, evil: str = "") -> bytes:
    rows = ["Registry,Assignment,Organization Name,Organization Address"]
    rows += [f"MA-L,{i:06X},Maker {i} Inc,Somewhere" for i in range(n)]
    if evil:
        rows.append(f'MA-L,FFFFFE,"{evil}",x')
    return ("\n".join(rows) + "\n").encode()


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def test_update_oui_writes_a_user_copy_and_cleans_names(monkeypatch, capsys):
    seen = {}

    def fake_urlopen(req, timeout):
        seen["url"], seen["timeout"] = req.full_url, timeout
        return _Resp(_fake_csv(1500, evil="Evil\x1b[31m\tCorp\u202e"))

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    assert cli.main(["update-oui", "--lang", "en"]) == 0
    assert seen["url"].startswith("https://") and seen["timeout"] > 0
    assert "1501" in capsys.readouterr().out
    path = config_dir() / "oui.tsv.gz"
    text = gzip.open(path, "rt", encoding="utf-8").read()
    assert "\x1b" not in text and "\u202e" not in text
    assert oui.raw_vendor("00:00:2a:11:22:33") == "Maker 42 Inc"
    oui._table.cache_clear()


@pytest.mark.parametrize("lang", ["en", "id"])
def test_update_oui_failures_are_one_line_and_keep_the_builtin_list(monkeypatch, capsys, lang):
    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout: _Resp(_fake_csv(10)))
    before = oui.lookup_vendor("48:8f:5a:11:22:01")
    assert cli.main(["update-oui", "--lang", lang]) == 1
    err = capsys.readouterr().err
    assert "Traceback" not in err and err.count("\n") == 1
    assert not (config_dir() / "oui.tsv.gz").exists()
    assert oui.lookup_vendor("48:8f:5a:11:22:01") == before

    def offline(req, timeout):
        raise OSError("Network is unreachable")

    monkeypatch.setattr("urllib.request.urlopen", offline)
    assert cli.main(["update-oui", "--lang", lang]) == 1
    assert "unreachable" in capsys.readouterr().err


def test_ipv6_only_host_gives_the_no_network_message(monkeypatch):
    class NoV4(socket.socket):
        def connect(self, addr):
            raise OSError(101, "Network is unreachable")

    monkeypatch.setattr(netinfo.socket, "socket", NoV4)
    assert netinfo.local_ip() == ""
    assert netinfo.detect() is None
    with pytest.raises(SystemExit) as exc:
        cli.main(["scan", "--lang", "en"])
    assert "IPv4" in str(exc.value)
