"""Story report card, back-again / went-offline detection, offline alerts, speed test."""

from __future__ import annotations

import http.server
import json
import threading

import pytest

from whosonmywifi import scan, speedtest
from whosonmywifi.cli import PresenceTracker, main
from whosonmywifi.demo import demo_result
from whosonmywifi.i18n import T
from whosonmywifi.models import Device
from whosonmywifi.render import render_summary
from whosonmywifi.report import report_svg
from whosonmywifi.store import Store

NET = "192.168.1.0/24"


# Story report card -------------------------------------------------------------


@pytest.mark.parametrize("lang,title", [("en", "WiFi Report Card"), ("id", "Rapor WiFi")])
def test_story_card_is_story_sized_and_private(lang, title):
    res = demo_result(lang, seed=2)
    svg = report_svg(res, T(lang), story=True)
    assert 'width="1080" height="1920"' in svg and title in svg
    for d in res.devices:
        assert d.ip not in svg and d.mac not in svg
        if d.hostname:
            assert d.hostname not in svg
    for g in res.gone:
        assert g["mac"] not in svg


def test_report_story_command(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main(["report", "--demo", "--story", "--lang", "en"]) == 0
    assert 'height="1920"' in (tmp_path / "wifi-report-story.svg").read_text(encoding="utf-8")


# Back again / went offline -------------------------------------------------------


def _dev(mac: str, last_octet: int) -> Device:
    return Device(ip=f"192.168.1.{last_octet}", mac=mac)


def test_back_after_days_and_gone(monkeypatch, tmp_path):
    store = Store(tmp_path / "state.json")
    clock = {"now": 1_000_000.0}
    monkeypatch.setattr(scan.time, "time", lambda: clock["now"])

    a, b = "02:00:00:00:00:0a", "02:00:00:00:00:0b"
    store.add_known(b, "Front camera")
    assert scan.finalize([_dev(a, 10), _dev(b, 11)], store, NET) == []

    # A week later only `a` is there: it's "back", `b` went offline since the last scan.
    clock["now"] += 7 * 86400
    devs = [_dev(a, 10)]
    gone = scan.finalize(devs, store, NET)
    assert devs[0].back_after_days == 7
    assert gone == [{"mac": b, "name": "Front camera"}]

    # Next scan a minute later: nothing is "back", and `b` is not reported twice.
    clock["now"] += 60
    devs = [_dev(a, 10)]
    assert scan.finalize(devs, store, NET) == []
    assert devs[0].back_after_days is None


@pytest.mark.parametrize("lang,back,gone", [("en", "is back after", "went offline"), ("id", "muncul lagi", "offline sejak")])
def test_summary_mentions_back_and_gone(lang, back, gone):
    out = render_summary(demo_result(lang, seed=1), T(lang), color=False)
    assert back in out and gone in out


def test_json_has_gone_and_back(capsys):
    assert main(["scan", "--demo", "--json", "--lang", "en"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["gone"] and any(d["back_after_days"] for d in data["devices"])


# Offline alerts in watch mode --------------------------------------------------------


def test_presence_tracker_needs_two_misses():
    p = PresenceTracker(misses=2)
    cam = "aa"
    assert p.update({cam}, {cam}) == ([], [])
    assert p.update(set(), {cam}) == ([], [])  # one missed ping is not an alarm
    assert p.update(set(), {cam}) == ([cam], [])
    assert p.update(set(), {cam}) == ([], [])  # only alert once
    assert p.update({cam}, {cam}) == ([], [cam])


def test_presence_tracker_ignores_never_seen():
    p = PresenceTracker()
    for _ in range(3):
        assert p.update(set(), {"bb"}) == ([], [])


# Speed test -----------------------------------------------------------------------


class _FakeSpeedServer(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        n = int(self.path.split("bytes=")[1]) if "bytes=" in self.path else 0
        n = min(n, 2_000_000)
        self.send_response(200)
        self.send_header("Content-Length", str(n))
        self.end_headers()
        self.wfile.write(b"\0" * n)

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args):
        pass


@pytest.fixture
def speed_server(monkeypatch):
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _FakeSpeedServer)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{httpd.server_address[1]}"
    monkeypatch.setenv("WHOSONMYWIFI_SPEEDTEST_URL", url)
    yield url
    httpd.shutdown()


def test_speedtest_measures_and_saves(speed_server):
    res = speedtest.run(speed_server, seconds=0.3)
    assert res["down_bps"] > 0 and res["up_bps"] > 0 and res["ping_ms"] >= 0
    assert res["server"].startswith("127.0.0.1:")
    speedtest.save_result(res)
    assert speedtest.load_history()[-1]["down_bps"] == res["down_bps"]


def test_speedtest_command_and_history(speed_server, capsys):
    assert main(["speedtest", "--seconds", "0.3", "--lang", "en", "--no-color"]) == 0
    assert main(["speedtest", "--seconds", "0.3", "--lang", "id", "--no-color"]) == 0
    out = capsys.readouterr().out
    assert "Download" in out and "tes terakhir" in out
    assert main(["speedtest", "--history", "--json"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 2


def test_speedtest_failure_is_reported_not_faked(monkeypatch, capsys):
    monkeypatch.setenv("WHOSONMYWIFI_SPEEDTEST_URL", "http://127.0.0.1:9")
    assert main(["speedtest", "--seconds", "0.2", "--lang", "en"]) == 1
    assert "Speed test failed" in capsys.readouterr().err
    assert speedtest.load_history() == []


def test_speedtest_history_empty(capsys):
    assert main(["speedtest", "--history", "--lang", "en"]) == 0
    assert "No speed tests yet" in capsys.readouterr().out


def test_sparkline():
    assert speedtest.sparkline([]) == ""
    assert speedtest.sparkline([5, 5]) == "▅▅"
    line = speedtest.sparkline([1, 2, 3, 8])
    assert line[0] == "▁" and line[-1] == "█" and len(line) == 4
