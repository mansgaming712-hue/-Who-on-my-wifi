"""Robustness: bad input, damaged files, odd consoles and missing networks end in a clear message, never a traceback."""

from __future__ import annotations

import io
import ipaddress
import sys

import pytest

from whosonmywifi import cli, netinfo, scan
from whosonmywifi.routers.base import RouterSource
from whosonmywifi.store import Store, config_dir


def test_damaged_state_file_is_kept_not_overwritten(capsys):
    path = config_dir() / "state.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{not json", encoding="utf-8")
    store = Store()
    assert store.known == {}
    backups = list(path.parent.glob("state.json.damaged-*"))
    assert len(backups) == 1 and backups[0].read_text(encoding="utf-8") == "{not json"
    assert "damaged" in capsys.readouterr().err
    store.add_known("aa:bb:cc:dd:ee:ff", "TV")
    store.save()
    assert Store().label_for("aa:bb:cc:dd:ee:ff") == "TV"


@pytest.mark.parametrize("text", ['{"known": [1, 2]}', "[]", '{"known": {"aa:bb:cc:dd:ee:ff": 5}, "seen": "x"}'])
def test_wrong_state_layout_is_handled(text):
    path = config_dir() / "state.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    assert Store().known == {}


def test_unwritable_folder_gives_one_line_not_a_traceback(monkeypatch, tmp_path, capsys):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    monkeypatch.setenv("WHOSONMYWIFI_HOME", str(blocker / "sub"))  # a folder inside a file can't exist
    assert cli.main(["known", "add", "aa:bb:cc:dd:ee:ff", "TV", "--lang", "en"]) == 1
    err = capsys.readouterr().err
    assert err.startswith("Could not finish:") and "Traceback" not in err


@pytest.mark.parametrize(
    "argv",
    [
        ["scan", "--demo", "--timeout", "-1"],
        ["scan", "--demo", "--timeout", "abc"],
        ["scan", "--demo", "--sample", "999"],
        ["web", "--demo", "--port", "70000"],
        ["watch", "--demo", "--interval", "1"],
        ["history", "--days", "-3"],
    ],
)
def test_out_of_range_options_are_refused(argv, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(argv)
    assert exc.value.code == 2
    err = capsys.readouterr().err
    assert "must be between" in err or "not a number" in err


def test_console_that_cant_show_symbols_does_not_crash(monkeypatch):
    raw = io.BytesIO()
    out = io.TextIOWrapper(raw, encoding="cp1252", errors="strict")
    monkeypatch.setattr(sys, "stdout", out)
    assert cli.main(["scan", "--demo", "--lang", "en", "--no-color"]) == 0
    out.flush()
    assert b"192.168.88.1" in raw.getvalue()


def test_no_network_and_public_network_are_refused(monkeypatch, capsys):
    monkeypatch.setattr(netinfo, "detect", lambda: None)
    with pytest.raises(SystemExit) as exc:
        cli.main(["scan", "--lang", "en"])
    assert "network" in str(exc.value).lower()
    public = netinfo.LocalNet(ip="192.0.2.10", network=ipaddress.IPv4Network("192.0.2.0/24"), gateway="192.0.2.1")
    monkeypatch.setattr(netinfo, "detect", lambda: public)
    with pytest.raises(SystemExit) as exc:
        cli.main(["scan", "--lang", "en"])
    assert "192.0.2.0/24" in str(exc.value)
    with pytest.raises(scan.NotHomeNetwork):
        scan.run_scan(scan.ScanOptions(), local=public)


class _BrokenRouter(RouterSource):
    name = "broken"

    def collect(self, sample_seconds: int = 3):
        raise ConnectionRefusedError("\x1b[31mconnection refused")


def test_unreachable_router_is_a_note_not_a_crash(fake_network):
    res = scan.run_scan(scan.ScanOptions(router=_BrokenRouter("192.168.1.1")), store=None, local=fake_network)
    assert res.devices and res.bandwidth_source == ""
    assert any("connection refused" in n and "\x1b" not in n for n in res.notes)
