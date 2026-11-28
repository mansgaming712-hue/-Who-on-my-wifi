"""Rooms (kos preset), the History overview, the store's reload, and the dashboard endpoints behind those views."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import urllib.error
import urllib.request

import pytest

from whosonmywifi import cli
from whosonmywifi.demo import demo_history, demo_result
from whosonmywifi.history import History
from whosonmywifi.models import Device, ScanResult
from whosonmywifi.store import Store

MAC_A, MAC_B, GW = "02:00:00:00:00:0a", "02:00:00:00:00:0b", "02:00:00:00:00:01"


def _scan(t, devs, gateway="192.168.88.1"):
    return ScanResult(
        network="192.168.88.0/24", interface_ip="192.168.88.10", gateway=gateway, started_at=t, duration=1.0, devices=devs
    )


def _dev(mac, ip, rtt=None):
    return Device(ip=ip, mac=mac, rtt_ms=rtt)


# history -----------------------------------------------------------------------------------------------------------


def test_overview_counts_only_recorded_scans(tmp_path):
    h = History(tmp_path / "h.db")
    h.record_scan("home", _scan(100, [_dev(GW, "192.168.88.1", 2.0), _dev(MAC_A, "192.168.88.10", 5.0)]))
    h.record_scan("home", _scan(200, [_dev(MAC_A, "192.168.88.10", 7.0)]))  # router didn't answer
    h.record_scan("home", _scan(300, [_dev(GW, "192.168.88.1", 4.0), _dev(MAC_B, "192.168.88.11")]))
    h.record_scan("office", _scan(250, [_dev(MAC_A, "192.168.88.10")]))
    o = h.overview(0, site="home")
    assert o["scans"] == 3 and o["demo"] is False
    assert [p["router_up"] for p in o["points"]] == [True, False, True]
    assert o["router_uptime"] == 66.7 and o["router_rtt_ms"] == 3.0
    by = {d["mac"]: d for d in o["devices"]}
    assert by[MAC_A]["uptime"] == 66.7 and by[MAC_A]["rtt_ms"] == 6.0
    assert by[MAC_B]["uptime"] == 100.0 and by[MAC_B]["rtt_ms"] is None  # first seen in the last scan; no ping time
    assert h.overview(0)["scans"] == 4  # every site
    assert h.overview(1000)["scans"] == 0 and h.overview(1000)["router_uptime"] is None


def test_overview_thins_points(tmp_path):
    h = History(":memory:")
    for i in range(50):
        h.record_scan("home", _scan(i, [_dev(GW, "192.168.88.1", 1.0)]))
    assert len(h.overview(0, max_points=10)["points"]) == 10


def test_old_history_file_gets_new_columns(tmp_path):
    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    db.executescript(
        "CREATE TABLE scans (id INTEGER PRIMARY KEY AUTOINCREMENT, site TEXT NOT NULL, network TEXT NOT NULL,"
        " started REAL NOT NULL, duration REAL NOT NULL, devices INTEGER NOT NULL, bandwidth_source TEXT NOT NULL DEFAULT '',"
        " demo INTEGER NOT NULL DEFAULT 0);"
        "CREATE TABLE sightings (scan_id INTEGER NOT NULL, mac TEXT NOT NULL, ip TEXT NOT NULL, name TEXT NOT NULL DEFAULT '',"
        " vendor TEXT NOT NULL DEFAULT '', type TEXT NOT NULL DEFAULT '', confidence TEXT NOT NULL DEFAULT '', rx_bps REAL, tx_bps REAL);"
        "INSERT INTO scans (site, network, started, duration, devices) VALUES ('home', '192.168.88.0/24', 1, 1, 0);"
    )
    db.commit()
    db.close()
    h = History(path)
    h.record_scan("home", _scan(5, [_dev(GW, "192.168.88.1", 2.0)]))
    assert h.overview(0)["scans"] == 2 and h.overview(0)["router_rtt_ms"] == 2.0


def test_demo_history_is_labelled_and_has_a_gap():
    o = demo_history("en")
    assert o["demo"] is True and o["scans"] == 144
    assert not all(p["router_up"] for p in o["points"])
    assert 0 < o["router_uptime"] < 100


# store ---------------------------------------------------------------------------------------------------------------


def test_rooms_and_scanned_survive_a_restart():
    s = Store()
    s.set_room(MAC_A, "Room 1")
    s.set_room(MAC_B, "Room 2")
    s.set_room(MAC_B, "")  # empty removes
    s.mark_seen("192.168.88.0/24", MAC_A, now=10)
    s.finish_scan("192.168.88.0/24", now=10)
    s.save()
    again = Store()
    assert again.rooms == {MAC_A: "Room 1"} and again.room_for(MAC_B) == ""
    # Before the fix, "scanned" wasn't reloaded, so every device looked brand new after a restart.
    assert again.previous_scan("192.168.88.0/24") == 10
    _, new = again.mark_seen("192.168.88.0/24", MAC_B, now=20)
    assert new is True


# dashboard -----------------------------------------------------------------------------------------------------------


def _req(url, method="GET", body=None, token=None):
    h = {"Content-Type": "application/json"}
    if token:
        h["X-Token"] = token
    data = json.dumps(body).encode() if body is not None else None
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method=method, headers=h, data=data), timeout=5) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        raw = e.read()
        return e.code, json.loads(raw) if raw.startswith(b"{") else {}


@pytest.fixture
def served():
    from whosonmywifi.web import Dashboard, serve

    calls = []

    def path_fn(gw):
        calls.append(gw)
        return {"hops": [{"n": 1, "ip": gw, "rtt_ms": 1.0, "kind": "router"}], "tool": "traceroute", "error": "", "at": 1}

    def boom(gw):
        raise RuntimeError("no")

    made = []

    def make(store=True, history=None, path=path_fn, preset="kos"):
        dash = Dashboard(
            lambda: demo_result("en", seed=1),
            Store() if store else None,
            None,
            interval=0,
            history_fn=history,
            path_fn=boom if path == "boom" else path,
            preset=preset,
        )
        httpd, url = serve(dash, port=0, open_browser=False)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        made.append(httpd)
        for _ in range(100):
            if dash.result:
                break
            time.sleep(0.05)
        return dash, url

    yield make, calls
    for h in made:
        h.shutdown()


def test_history_endpoint(served):
    make, _ = served
    seen = []
    dash, url = make(history=lambda hours, site: seen.append((hours, site)) or {"scans": 1, "points": []})
    assert _req(url + "api/history?hours=168") == (200, {"available": True, "hours": 168, "site": "", "scans": 1, "points": []})
    _req(url + "api/history?hours=99999&site=Gudang%20A")
    _req(url + "api/history?hours=abc&site=%3Cb%3E")
    assert seen == [(168, ""), (744, "Gudang A"), (24, "<b>")]
    dash2, url2 = make(history=None)
    assert _req(url2 + "api/history")[1]["available"] is False


def test_path_endpoint_rate_limited(served):
    make, calls = served
    dash, url = make()
    assert _req(url + "api/path", "POST", {}, dash.token)[0] == 200
    assert _req(url + "api/path", "POST", {}, dash.token)[0] == 429
    assert _req(url + "api/path", "POST", {})[0] == 403  # no token
    for _ in range(50):
        if dash.path:
            break
        time.sleep(0.05)
    assert calls == [dash.result.gateway] and dash.path["hops"][0]["kind"] == "router"
    st = _req(url + "api/state")[1]
    assert st["can_trace"] and st["preset"] == "kos"


def test_path_failure_is_reported_not_raised(served):
    make, _ = served
    dash, url = make(path="boom")
    _req(url + "api/path", "POST", {}, dash.token)
    for _ in range(50):
        if dash.path:
            break
        time.sleep(0.05)
    assert dash.path["error"] == "path_failed"


def test_room_endpoint(served):
    make, _ = served
    dash, url = make()
    mac = dash.result.devices[3].mac
    assert _req(url + "api/room", "POST", {"mac": mac, "room": "Kamar\x07 9"}, dash.token)[0] == 200
    assert dash.store.room_for(mac) == "Kamar 9" or "\x07" not in dash.store.room_for(mac)
    assert next(d for d in dash.result.devices if d.mac == mac).room == dash.store.room_for(mac)
    assert "Kamar" in " ".join(_req(url + "api/state")[1]["rooms"])
    assert _req(url + "api/room", "POST", {"mac": "nope", "room": "x"}, dash.token)[0] == 400
    assert _req(url + "api/room", "POST", {"mac": mac, "room": "x" * 500}, dash.token)[0] == 200
    assert len(dash.store.room_for(mac)) <= 40
    assert _req(url + "api/room", "POST", {"mac": mac, "room": ""}, dash.token)[0] == 200
    assert dash.store.room_for(mac) == ""
    demo_dash, demo_url = make(store=False)
    assert _req(demo_url + "api/room", "POST", {"mac": mac, "room": "x"}, demo_dash.token)[0] == 400


# command line --------------------------------------------------------------------------------------------------------


def test_cli_rooms(capsys):
    assert cli.main(["rooms", "--lang", "en"]) == 0
    assert cli.main(["rooms", "set", MAC_A, "Room", "3", "--lang", "en"]) == 0
    assert cli.main(["rooms", "set", "zz", "Room", "--lang", "en"]) == 2
    assert cli.main(["rooms", "set", MAC_A, "--lang", "en"]) == 2
    capsys.readouterr()
    assert cli.main(["rooms", "--lang", "en"]) == 0
    assert "Room 3: " + MAC_A in capsys.readouterr().out
    assert cli.main(["rooms", "remove", MAC_A, "--lang", "en"]) == 0
    assert Store().rooms == {}


def test_cli_path_demo(capsys):
    assert cli.main(["path", "--demo", "--json", "--lang", "en"]) == 0
    d = json.loads(capsys.readouterr().out)
    assert d["demo"] is True and [h["kind"] for h in d["hops"]] == ["router", "lan", "none", "isp"]
    assert cli.main(["path", "--demo", "--lang", "id"]) == 0
    assert "192.168.88.1" in capsys.readouterr().out


def test_hand_edited_state_is_cleaned():
    s = Store()
    s.save()
    raw = json.loads(s.path.read_text(encoding="utf-8"))
    raw["rooms"] = {MAC_A: "Room\x1b[31m 1" + "x" * 100, MAC_B: "\x00"}
    raw["scanned"] = {"192.168.88.0/24": "yesterday", "10.0.0.0/24": 5}
    s.path.write_text(json.dumps(raw), encoding="utf-8")
    again = Store()
    assert "\x1b" not in again.room_for(MAC_A) and len(again.room_for(MAC_A)) <= 40
    assert again.room_for(MAC_B) == ""
    assert again.previous_scan("192.168.88.0/24") is None and again.previous_scan("10.0.0.0/24") == 5
