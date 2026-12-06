"""Phase 5: Prometheus /metrics, the Grafana dashboard, and the scheduled audit report by email."""

from __future__ import annotations

import datetime as dt
import http.client
import json
import re
import smtplib
import threading
import time
import zlib
from pathlib import Path

import pytest

from whosonmywifi import alerts, cli, metrics, schedule
from whosonmywifi import config as cfgmod
from whosonmywifi.auditreport import collect, to_pdf
from whosonmywifi.demo import demo_db, demo_result
from whosonmywifi.history import Event, History
from whosonmywifi.i18n import T
from whosonmywifi.monitor import Monitor

ROOT = Path(__file__).resolve().parent.parent
PW = "correct horse battery staple"


# metrics ---------------------------------------------------------------------------------------------------------
def _parse(text: str) -> dict[str, float]:
    out = {}
    for line in text.splitlines():
        if line and not line.startswith("#"):
            key, _, value = line.rpartition(" ")
            out[key] = float(value)
    return out


def test_metrics_from_the_live_scan():
    res = demo_result("en", seed=1)
    m = _parse(metrics.render("HQ", res))
    assert m['wifiwho_devices_online{site="HQ"}'] == len(res.devices)
    assert m['wifiwho_devices_new{site="HQ"}'] == sum(1 for d in res.devices if d.is_new)
    assert m['wifiwho_router_up{site="HQ"}'] == 1
    gw = next(d for d in res.devices if d.is_gateway)
    assert m['wifiwho_router_ping_ms{site="HQ"}'] == gw.rtt_ms
    assert any(k.startswith("wifiwho_info{") and 'demo="true"' in k for k in m)


def test_unmeasured_numbers_are_left_out_never_zero():
    res = demo_result("en", seed=1)
    for d in res.devices:
        d.rtt_ms = None
    text = metrics.render("HQ", res)
    assert "wifiwho_router_ping_ms" not in text
    res.devices = [d for d in res.devices if not d.is_gateway]
    assert _parse(metrics.render("HQ", res))['wifiwho_router_up{site="HQ"}'] == 0
    sensors = [{"site": "HQ", "name": "Web", "kind": "http", "status": "down", "latency_ms": None, "at": 5.0}]
    text = metrics.render("HQ", None, [], sensors)
    assert "wifiwho_sensor_latency_ms" not in text
    m = _parse(text)
    assert m['wifiwho_sensor_state{site="HQ",sensor="Web",kind="http"}'] == 2
    assert m['wifiwho_sensor_up{site="HQ",sensor="Web",kind="http"}'] == 0
    assert m['wifiwho_sensor_status{site="HQ",sensor="Web",kind="http",status="down"}'] == 1
    assert m['wifiwho_sensor_status{site="HQ",sensor="Web",kind="http",status="ok"}'] == 0
    assert "wifiwho_devices_online" not in text  # no scan: nothing invented


def test_history_sites_and_label_escaping():
    scans = [
        {"site": "HQ", "ts": 1.0, "devices": 99, "router_up": True, "router_rtt_ms": 9.0, "new_24h": 2},
        {"site": 'Gudang "B"\\x\nrow', "ts": 2.0, "devices": 4, "router_up": None, "router_rtt_ms": None, "new_24h": 0},
    ]
    res = demo_result("en", seed=1)
    text = metrics.render("HQ", res, scans, [])
    m = _parse(text)
    assert m['wifiwho_devices_online{site="HQ"}'] == len(res.devices)  # the dashboard's own scan wins
    assert m['wifiwho_new_devices_24h{site="HQ"}'] == 2
    assert m['wifiwho_devices_online{site="Gudang \\"B\\"\\\\x\\nrow"}'] == 4
    assert 'wifiwho_router_up{site="Gudang' not in text  # no gateway in that scan: unknown, not 0
    for line in text.splitlines():
        assert line.startswith("# ") or re.match(r"^wifiwho_[a-z0-9_]+\{.*\} -?[0-9.e+]+$", line), line
    # every family has HELP and TYPE once
    assert text.count("# TYPE wifiwho_devices_online gauge") == 1


def test_latest_scans_from_history():
    hist = demo_db("en", hours=6, preset="office")
    rows = hist.latest_scans()
    assert len(rows) == 3 and all(r["devices"] > 0 and r["ts"] for r in rows)
    hq = next(r for r in rows if r["new_24h"])
    assert hq["router_up"] in (True, False)
    hist.close()


def test_grafana_dashboard_uses_only_real_metrics():
    dash = json.loads((ROOT / "docs" / "grafana" / "whos-on-my-wifi.json").read_text(encoding="utf-8"))
    assert dash["__inputs"][0]["pluginId"] == "prometheus"
    exprs = [t["expr"] for p in dash["panels"] for t in p["targets"]]
    names = set(re.findall(r"wifiwho_[a-z0-9_]+", " ".join(exprs)))
    assert names and names <= set(metrics.HELP)
    assert {p["id"] for p in dash["panels"]} == set(range(1, len(dash["panels"]) + 1))
    assert dash["templating"]["list"][0]["name"] == "site"


# /metrics endpoint -----------------------------------------------------------------------------------------------
def _serve(dash):
    from whosonmywifi.web import serve

    httpd, _ = serve(dash, port=0, open_browser=False)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    for _ in range(100):
        if dash.result:
            break
        time.sleep(0.05)
    return httpd, httpd.server_address[1]


def _get(port, path, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.request("GET", path, headers={"Host": "127.0.0.1", **(headers or {})})
    r = c.getresponse()
    body = r.read()
    c.close()
    return r.status, r.getheader("Content-Type") or "", body


def test_metrics_endpoint_home_mode():
    from whosonmywifi.web import Dashboard

    dash = Dashboard(lambda: demo_result("en", seed=1), None, None, interval=0, site_name="Rumah",
                     metrics_fn=lambda: ([], [{"site": "Rumah", "name": "DNS", "kind": "dns", "status": "ok", "latency_ms": 9.5, "at": 1.0}]))  # fmt: skip
    httpd, port = _serve(dash)
    try:
        code, ctype, body = _get(port, "/metrics")
        assert code == 200 and ctype.startswith("text/plain; version=0.0.4")
        m = _parse(body.decode())
        assert m['wifiwho_devices_online{site="Rumah"}'] > 0
        assert m['wifiwho_sensor_latency_ms{site="Rumah",sensor="DNS",kind="dns"}'] == 9.5
        assert _get(port, "/metrics", {"Host": "evil.example"})[0] == 403  # DNS-rebinding guard still applies
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_metrics_endpoint_business_mode_needs_session_or_token():
    from whosonmywifi.auth import UserStore
    from whosonmywifi.store import Store
    from whosonmywifi.web import Dashboard

    us = UserStore()
    us.add("staff", PW, "viewer")
    us.save()
    token = "t" * 32
    dash = Dashboard(lambda: demo_result("en", seed=1), Store(), None, interval=0, users=UserStore(), metrics_token=token)
    httpd, port = _serve(dash)
    try:
        code, _, body = _get(port, "/metrics")
        assert code == 401 and b"wifiwho" not in body
        assert _get(port, "/metrics", {"Authorization": "Bearer wrong"})[0] == 401
        assert _get(port, "/metrics", {"Authorization": "Basic " + token})[0] == 401
        assert _get(port, "/metrics", {"Authorization": "Bearer " + token})[0] == 200
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        data = json.dumps({"user": "staff", "password": PW}).encode()
        c.request("POST", "/api/login", body=data, headers={"Host": "127.0.0.1", "X-Token": dash.token,
                                                              "Content-Type": "application/json", "Content-Length": str(len(data))})  # fmt: skip
        r = c.getresponse()
        r.read()
        cookie = (r.getheader("Set-Cookie") or "").split(";")[0]
        c.close()
        assert _get(port, "/metrics", {"Cookie": cookie})[0] == 200
    finally:
        httpd.shutdown()
        httpd.server_close()
    no_token = Dashboard(lambda: demo_result("en", seed=1), Store(), None, interval=0, users=UserStore())
    httpd, port = _serve(no_token)
    try:
        assert _get(port, "/metrics", {"Authorization": "Bearer "})[0] == 401  # no token set: an empty one isn't a key
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_metrics_token_from_env(monkeypatch, capsys):
    t = T("en")
    monkeypatch.setenv("WHOSONMYWIFI_METRICS_TOKEN", "short")
    assert cli._metrics_token(t) == ""
    assert "24 characters" in capsys.readouterr().err
    monkeypatch.setenv("WHOSONMYWIFI_METRICS_TOKEN", "x" * 30)
    assert cli._metrics_token(t) == "x" * 30
    monkeypatch.delenv("WHOSONMYWIFI_METRICS_TOKEN")
    assert cli._metrics_token(t) == ""


def test_metrics_sources(tmp_path, monkeypatch):
    from types import SimpleNamespace

    demo = cli._metrics_source(SimpleNamespace(demo=True, lang="en", preset="home"))
    scans, sensors = demo()
    assert scans and sensors and demo()[0] is scans
    assert cli._site_name(SimpleNamespace(demo=True)) == "demo"
    ini = tmp_path / "monitor.ini"
    monkeypatch.setattr(cfgmod, "default_path", lambda: ini)
    assert cli._site_name(SimpleNamespace(demo=False)) == "local"
    ini.write_text(f"[site]\nname = Kantor\n[history]\npath = {tmp_path / 'h.db'}\n", encoding="utf-8")
    assert cli._site_name(SimpleNamespace(demo=False)) == "Kantor"
    read = cli._metrics_source(SimpleNamespace(demo=False, lang="en", preset="home"))
    assert read() is None
    History(tmp_path / "h.db").close()
    assert read() == ([], [])


# schedule --------------------------------------------------------------------------------------------------------
def _ts(*a) -> float:
    return dt.datetime(*a).timestamp()


def test_last_slot():
    wed_10 = _ts(2026, 12, 2, 10, 30)  # a Wednesday
    assert schedule.last_slot(wed_10, "daily", 8) == _ts(2026, 12, 2, 8)
    assert schedule.last_slot(wed_10, "daily", 11) == _ts(2026, 12, 1, 11)
    assert schedule.last_slot(wed_10, "weekly", 8, 0) == _ts(2026, 11, 30, 8)  # Monday
    assert schedule.last_slot(wed_10, "weekly", 11, 2) == _ts(2026, 11, 25, 11)  # Wednesday, but not yet 11:00
    assert schedule.last_slot(wed_10, "weekly", 8, 2) == _ts(2026, 12, 2, 8)
    assert schedule.last_slot(wed_10, "monthly", 8) == _ts(2026, 12, 1, 8)
    assert schedule.last_slot(_ts(2026, 1, 1, 7), "monthly", 8) == _ts(2025, 12, 1, 8)
    with pytest.raises(ValueError):
        schedule.last_slot(wed_10, "hourly")


def test_period():
    slot = _ts(2026, 12, 1, 8)
    assert schedule.period(slot, "monthly") == (_ts(2026, 11, 1, 8), slot)
    assert schedule.period(slot, "weekly") == (slot - 7 * 86400, slot)
    assert schedule.period(slot, "daily") == (slot - 86400, slot)


# config ----------------------------------------------------------------------------------------------------------
MAIL = "[email]\nhost = smtp.example.com\nto = boss@example.com\n"


def test_report_config():
    assert cfgmod.parse("").report.every == "no"
    cfg = cfgmod.parse(MAIL + "[report]\nemail = Weekly\nhour = 7\nweekday = Friday\nto = a@x.id, b@x.id\n")
    assert (cfg.report.every, cfg.report.hour, cfg.report.weekday, cfg.report.to) == ("weekly", 7, 4, ["a@x.id", "b@x.id"])
    assert cfgmod.parse(cfgmod.SAMPLE).report.every == "no"


@pytest.mark.parametrize(
    "text, err",
    [
        (MAIL + "[report]\nemail = hourly\n", "daily, weekly"),
        (MAIL + "[report]\nemail = weekly\nweekday = someday\n", "weekday"),
        (MAIL + "[report]\nemail = daily\nhour = 24\n", "hour"),
        ("[report]\nemail = daily\n", "needs \\[email\\] host"),
    ],
)
def test_report_config_errors(text, err):
    with pytest.raises(cfgmod.ConfigError, match=err):
        cfgmod.parse(text)


# monitor ---------------------------------------------------------------------------------------------------------
def _mon(hist, every="weekly", sent=None, fail=False):
    cfg = cfgmod.parse(MAIL + f"[site]\nname = HQ\nnetwork = 192.168.88.0/24\n[report]\nemail = {every}\n")

    def send(subject, text, name, pdf):
        if fail:
            raise alerts.AlertError("SMTP down")
        sent.append((subject, text, name, pdf))

    logs: list[str] = []
    mon = Monitor(cfg, lambda: demo_result("en", seed=1), hist, log=logs.append, send_report=send if sent is not None else None)
    return mon, logs


def test_report_goes_out_once_per_slot_and_not_at_start():
    hist, sent = History(":memory:"), []
    mon, logs = _mon(hist, sent=sent)
    mon.run_once()
    now = time.time()
    assert not mon.maybe_report(now)  # switched on: waits for the next slot
    assert sent == []
    later = now + 8 * 86400
    assert mon.maybe_report(later)
    assert not mon.maybe_report(later + 60)  # same slot: once
    subject, text, name, pdf = sent[0]
    assert subject == "HQ: weekly network audit" and name.startswith("network-audit-hq-") and name.endswith(".pdf")
    assert pdf.startswith(b"%PDF") and "nothing in it is estimated" in text
    assert any("emailed to boss@example.com" in line for line in logs)


def test_report_failure_is_retried_after_an_hour():
    hist = History(":memory:")
    mon, logs = _mon(hist, sent=[], fail=True)
    now = time.time()
    mon.maybe_report(now)
    later = now + 8 * 86400
    assert not mon.maybe_report(later)
    assert any("Couldn't email the audit report: SMTP down" in line for line in logs)
    n = len(logs)
    assert not mon.maybe_report(later + 600) and len(logs) == n  # not tried again within the hour
    mon.send_report = lambda *a: None
    assert mon.maybe_report(later + 3700)


def test_report_off_or_no_email_does_nothing():
    hist = History(":memory:")
    mon, _ = _mon(hist, sent=None)
    assert not mon.maybe_report()
    cfg = cfgmod.parse("")
    assert not Monitor(cfg, lambda: demo_result("en", seed=1), hist, send_report=lambda *a: None).maybe_report()


def test_demo_report_is_labelled():
    hist = demo_db("en", hours=6)
    mon, _ = _mon(hist, sent=[])
    mon.demo = True
    mon.cfg.site.name = "demo"  # the made-up history's site
    subject, _, _, pdf = mon.build_report(time.time() - 86400, time.time())
    assert subject.startswith("[DEMO] ")
    text = b"".join(zlib.decompress(m) for m in re.findall(rb"stream\n(.*?)\nendstream", pdf, re.S))
    assert b"DEMO DATA" in text and b"Sensors" in text


def test_audit_collect_includes_sensors_in_the_period():
    hist = History(":memory:")
    hist.record_checks("HQ", [{"ts": 100.0, "name": "Web", "kind": "http", "status": "ok", "latency_ms": 10.0}])
    hist.record_checks("HQ", [{"ts": 500.0, "name": "Web", "kind": "http", "status": "down"}])
    hist.add_event(Event("sensor", "", "https://x/", "Web", "ok>down", 500.0, "HQ"))
    data = collect(hist, 50, 200, site="HQ")
    assert data["sensors"][0]["checks"] == 1 and data["sensors"][0]["avg_ms"] == 10.0
    assert collect(hist, 0, 1000)["counts"]["sensor"] == 1
    assert to_pdf(collect(hist, 0, 1000), T("id")).startswith(b"%PDF")


# email attachment ------------------------------------------------------------------------------------------------
class FakeSMTP:
    sent: list = []

    def __init__(self, host, port, timeout=None):
        self.host = host

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def starttls(self, context=None):
        pass

    def login(self, user, password):
        pass

    def send_message(self, msg):
        FakeSMTP.sent.append(msg)


def test_email_send_file(monkeypatch):
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    FakeSMTP.sent = []
    e = alerts.Email("smtp.example.com", 587, "", ["boss@example.com"], starttls=False)
    e.send_file("Audit", "attached", "a.pdf", b"%PDF-1.4 x", to=["auditor@example.com"])
    msg = FakeSMTP.sent[0]
    assert msg["To"] == "auditor@example.com"
    parts = list(msg.iter_attachments())
    assert parts[0].get_filename() == "a.pdf" and parts[0].get_content_type() == "application/pdf"
    assert parts[0].get_content() == b"%PDF-1.4 x"
    e.send("s", "t", {})
    assert FakeSMTP.sent[1]["To"] == "boss@example.com" and not list(FakeSMTP.sent[1].iter_attachments())


def test_cli_send_report_now(tmp_path, monkeypatch, capsys):
    ini = tmp_path / "m.ini"
    ini.write_text(MAIL + f"[site]\nname = HQ\n[report]\nemail = weekly\nto = audit@example.com\n[history]\npath = {tmp_path / 'h.db'}\n",
                   encoding="utf-8")  # fmt: skip
    got = []
    monkeypatch.setattr(alerts.Email, "send_file", lambda self, *a: got.append(a))
    assert cli.main(["monitor", "--config", str(ini), "--demo", "--send-report"]) == 0
    subject, _, name, pdf, to = got[0]
    assert subject.startswith("[DEMO] HQ: weekly") and pdf.startswith(b"%PDF") and to == ["audit@example.com"]
    assert "emailed to audit@example.com" in capsys.readouterr().out
    ini.write_text(f"[site]\nname = HQ\n[history]\npath = {tmp_path / 'h.db'}\n", encoding="utf-8")
    assert cli.main(["monitor", "--config", str(ini), "--demo", "--send-report"]) == 1
    assert "email channel isn't ready" in capsys.readouterr().err
