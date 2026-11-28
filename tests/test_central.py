"""Multi-site: the central server takes scans from agents with a per-site token. Everything runs on 127.0.0.1."""

from __future__ import annotations

import http.client
import json
import os
import stat
import threading
import time

import pytest

from whosonmywifi import central as cen
from whosonmywifi import cli, config
from whosonmywifi.demo import demo_db, demo_result
from whosonmywifi.history import Event, History


def _report(**over):
    res = demo_result("en", seed=3)
    res.started_at = time.time() - 5
    rep = cen.build_report(res, [Event("new", "de:ad:be:ef:66:66", "192.168.88.66", "Phone", "", time.time() - 5)])
    rep.update(over)
    return rep


# tokens --------------------------------------------------------------------------------------------------------------


def test_token_is_shown_once_and_only_its_hash_is_kept(tmp_path):
    store = cen.AgentStore(tmp_path / "agents.json")
    token = store.add("Head  office")
    assert len(token) >= 40
    text = (tmp_path / "agents.json").read_text()
    assert token not in text and "Head office" in text
    if os.name == "posix":
        assert stat.S_IMODE((tmp_path / "agents.json").stat().st_mode) == 0o600
    again = cen.AgentStore(tmp_path / "agents.json")
    assert again.site_for(token) == "Head office"
    assert again.site_for(token + "x") == "" and again.site_for("") == "" and again.site_for("a" * 500) == ""


def test_add_rotate_remove(tmp_path):
    store = cen.AgentStore(tmp_path / "agents.json")
    old = store.add("Gudang")
    with pytest.raises(ValueError, match="central_site_exists"):
        store.add("Gudang")
    with pytest.raises(ValueError, match="central_bad_site"):
        store.add("   ")
    new = store.add("Gudang", replace=True)
    assert store.site_for(old) == "" and store.site_for(new) == "Gudang"
    assert store.remove("Gudang") and not store.remove("Gudang")
    assert store.site_for(new) == ""


def test_other_process_changes_are_picked_up(tmp_path):
    path = tmp_path / "agents.json"
    server = cen.AgentStore(path)
    token = cen.AgentStore(path).add("Branch")  # e.g. `wifiwho central add` while the server runs
    os.utime(path, (time.time() + 5, time.time() + 5))
    assert server.site_for(token) == "Branch"


@pytest.mark.parametrize("text", ["not json", "[]", '{"sites": []}', '{"sites": {"A": {"hash": "short"}}}'])
def test_damaged_file_lets_nobody_in(tmp_path, text):
    path = tmp_path / "agents.json"
    token = cen.AgentStore(path).add("A")
    path.write_text(text)
    os.utime(path, (time.time() + 5, time.time() + 5))
    assert cen.AgentStore(path).site_for(token) == ""


# the report ----------------------------------------------------------------------------------------------------------


def test_report_round_trip_keeps_no_evidence_and_no_site():
    rep = _report()
    assert "site" not in rep and rep["v"] == 1
    assert all("evidence" not in d and "reasons" not in d for d in rep["devices"])
    res, events = cen.parse_report(json.loads(json.dumps(rep)))
    assert len(res.devices) == len(rep["devices"]) and res.network == "192.168.88.0/24"
    assert events[0].kind == "new" and events[0].mac == "de:ad:be:ef:66:66"


@pytest.mark.parametrize(
    ("over", "reason"),
    [
        ({"v": 2}, "bad report"),
        ({"network": "198.51.100.0/24"}, "public network"),
        ({"network": "nope"}, "bad network"),
        ({"started_at": 0}, "bad time"),
        ({"started_at": time.time() + 3600}, "bad time"),
        ({"started_at": float("nan")}, "bad number"),
        ({"devices": "x"}, "bad report"),
        ({"devices": [{"ip": "203.0.113.9"}]}, "public address"),
        ({"devices": [{"ip": "192.168.88.5", "mac": "zz"}]}, "bad mac"),
        ({"devices": [{"ip": "192.168.88.5", "rx_bps": -1}]}, "bad number"),
        ({"devices": [{"ip": "192.168.88.5", "rtt_ms": True}]}, "bad number"),
        ({"devices": [{"ip": "192.168.88.5"}] * (cen.MAX_DEVICES + 1)}, "too large"),
        ({"events": [{"kind": "rm -rf"}]}, "bad event"),
    ],
)
def test_bad_reports_are_refused(over, reason):
    with pytest.raises(cen.ReportError) as e:
        cen.parse_report(_report(**over))
    assert e.value.args[0] == reason


def test_network_text_is_cleaned():
    rep = _report(devices=[{"ip": "192.168.88.5", "hostname": "<script>x</script>\x1b[31m", "device_type": "rocket"}])
    res, _ = cen.parse_report(rep)
    d = res.devices[0]
    assert "\x1b" not in d.hostname and d.device_type == "unknown"


@pytest.mark.parametrize(
    ("url", "ok"),
    [
        ("https://central.example.org", True),
        ("http://127.0.0.1:8790", True),
        ("http://localhost:8790/", True),
        ("http://central.example.org", False),
        ("ftp://127.0.0.1", False),
        ("", False),
    ],
)
def test_server_url_must_be_https_or_local(url, ok):
    if ok:
        assert not cen.check_url(url).endswith("/")
    else:
        with pytest.raises(ValueError):
            cen.check_url(url)


def test_config_central_section():
    cfg = config.parse("[central]\nurl = https://central.example.org/\n")
    assert cfg.central_url == "https://central.example.org"
    with pytest.raises(config.ConfigError):
        config.parse("[central]\nurl = http://central.example.org\n")
    assert config.parse(config.SAMPLE).central_url == ""


# the server ----------------------------------------------------------------------------------------------------------


@pytest.fixture
def server(tmp_path):
    agents = cen.AgentStore(tmp_path / "agents.json")
    token = agents.add("Bandung")
    hist = History(tmp_path / "h.db")
    got = []
    c = cen.Central(hist, agents, log=got.append)
    httpd, url = cen.central_server(c, 0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield c, httpd.server_address[1], token, got
    httpd.shutdown()
    httpd.server_close()
    hist.close()


def _post(port, body, token="", path=cen.REPORT_PATH, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    data = body if isinstance(body, bytes) else json.dumps(body).encode()
    h = {"Content-Type": "application/json", **({"Authorization": "Bearer " + token} if token else {}), **(headers or {})}
    conn.request("POST", path, body=data, headers=h)
    r = conn.getresponse()
    out = (r.status, json.loads(r.read() or b"{}"))
    conn.close()
    return out


def test_server_binds_to_localhost_only(server):
    c, port, token, got = server
    assert cen.central_server.__defaults__ == ("", "", "")  # no ip means 127.0.0.1


def test_good_report_is_stored_under_the_tokens_site(server):
    c, port, token, got = server
    status, body = _post(port, _report(site="Someone else"), token)
    assert status == 200 and body["ok"] is True and got == ["Bandung"]
    rows = c.history.sites(0)
    assert [r["site"] for r in rows] == ["Bandung"] and rows[0]["new"] == 1


def test_refusals(server):
    c, port, token, got = server
    assert _post(port, _report())[0] == 401
    assert _post(port, _report(), "wrong")[0] == 401
    assert _post(port, _report(), token, path="/api/other")[0] == 404
    assert _post(port, b"{not json", token)[0] == 400
    assert _post(port, _report(network="198.51.100.0/24"), token) == (400, {"ok": False, "error": "public network"})
    assert got == [] and c.history.sites(0) == []


def test_too_large_is_refused_before_reading(server, monkeypatch):
    c, port, token, got = server
    monkeypatch.setattr(cen, "MAX_BODY", 100)
    assert _post(port, _report(), token)[0] == 413


def test_wrong_tokens_get_rate_limited_but_real_agents_still_get_in(server, monkeypatch):
    c, port, token, got = server
    monkeypatch.setattr(cen, "FAIL_LIMIT", 3)
    codes = [_post(port, _report(), "guess")[0] for _ in range(6)]
    assert codes[:3] == [401, 401, 401] and codes[-1] == 429
    assert _post(port, _report(), token)[0] == 200


def test_get_is_not_found(server):
    c, port, token, got = server
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    conn.request("GET", cen.REPORT_PATH)
    assert conn.getresponse().status == 404
    conn.close()


def test_lan_needs_tls():
    from whosonmywifi.web import LanError

    with pytest.raises(LanError, match="lan_needs_tls"):
        cen.central_server(cen.Central(History(":memory:"), cen.AgentStore()), 0, ip="192.168.1.10")


# the agent -----------------------------------------------------------------------------------------------------------


def test_reporter_queues_while_the_server_is_down_then_catches_up(server):
    c, port, token, got = server
    down = cen.Reporter("http://127.0.0.1:1", token, timeout=2)
    assert down.send(_report())[0] == 1 and down.send(_report())[0] == 2
    rep = cen.Reporter(f"http://127.0.0.1:{port}", token)
    rep.pending.extend(down.pending)
    assert rep.send(_report()) == (0, "")
    assert c.history.sites(0)[0]["scans"] == 3


def test_reporter_drops_what_the_server_will_never_take(server):
    c, port, token, got = server
    rep = cen.Reporter(f"http://127.0.0.1:{port}", token)
    queued, err = rep.send(_report(network="198.51.100.0/24"))
    assert queued == 0 and err == "HTTP 400"


def test_reporter_keeps_reports_on_a_bad_token(server):
    c, port, token, got = server
    rep = cen.Reporter(f"http://127.0.0.1:{port}", "not-the-token")
    assert rep.send(_report()) == (1, "HTTP 401")


def test_pending_queue_is_bounded():
    rep = cen.Reporter("http://127.0.0.1:1", "t", timeout=1)
    for _ in range(cen.MAX_PENDING + 5):
        rep.pending.append({})
    assert len(rep.pending) == cen.MAX_PENDING


# history, dashboard and CLI ------------------------------------------------------------------------------------------


def test_history_sites_and_demo_branches():
    h = demo_db("en", hours=6, step_minutes=10, preset="office")
    rows = {r["site"]: r for r in h.sites(0)}
    assert set(rows) == {"Head office", "Bandung branch", "Warehouse"}
    assert all(r["demo"] for r in rows.values())
    assert rows["Bandung branch"]["network"] != rows["Head office"]["network"]
    assert rows["Warehouse"]["last"] < rows["Head office"]["last"] - 2 * 3600
    only = h.overview(0, site="Warehouse")
    assert only["scans"] == rows["Warehouse"]["scans"]
    h.close()


def test_cli_add_list_remove(capsys):
    assert cli.main(["central", "add", "Head", "office"]) == 0
    out = capsys.readouterr().out.strip().splitlines()
    token = out[-1]
    assert cen.AgentStore().site_for(token) == "Head office"
    assert cli.main(["central", "add", "Head", "office"]) == 2
    cli.main(["central", "list"])
    assert "Head office" in capsys.readouterr().out
    assert token not in capsys.readouterr().out
    assert cli.main(["central", "remove", "Head", "office"]) == 0
    assert cli.main(["central", "remove", "Head", "office"]) == 1


def test_cli_serve_needs_a_site_and_tls_for_lan():
    with pytest.raises(SystemExit):
        cli.main(["central", "serve"])
    with pytest.raises(SystemExit):
        cli.main(["central", "serve", "--lan"])


def test_dashboard_sites_endpoint():
    from whosonmywifi import web
    from whosonmywifi.store import Store

    seen = []
    dash = web.Dashboard(
        lambda: demo_result("en", seed=1), Store(), None, interval=0, sites_fn=lambda hours: seen.append(hours) or [{"site": "A"}]
    )
    httpd, url = web.serve(dash, port=0, open_browser=False)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        port = httpd.server_address[1]
        for path, want in (("/api/sites?hours=48", 48), ("/api/sites?hours=0", 1), ("/api/sites", 24)):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            conn.request("GET", path)
            body = json.loads(conn.getresponse().read())
            conn.close()
            assert body["available"] is True and body["sites"] == [{"site": "A"}] and body["hours"] == want
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        conn.request("GET", "/api/state")
        assert json.loads(conn.getresponse().read())["sites"] is True
        conn.close()
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_deeply_nested_json_is_refused_not_crashed(server):
    c, port, token, got = server
    assert _post(port, b"[" * 200_000 + b"]" * 200_000, token)[0] == 400
