"""Sensors: validation, each check against local fakes, the status rules, config, monitor alerts, history and web."""

from __future__ import annotations

import http.client
import http.server
import json
import socket
import threading
import time
import urllib.error
from types import SimpleNamespace

import pytest

from whosonmywifi import cli, sensors, siem
from whosonmywifi import config as cfgmod
from whosonmywifi.demo import demo_check, demo_db, demo_result, demo_sensors
from whosonmywifi.history import History
from whosonmywifi.monitor import Monitor
from whosonmywifi.sensors import Check, Sensor, SensorError, State


# validation ------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("host", ["192.168.1.1", "router.lan", "example.com", "fe80::1", "[2001:db8::1]", "nas-01.home.arpa."])
def test_hosts_that_are_one_target(host):
    assert sensors.check_host(host)


@pytest.mark.parametrize(
    "host",
    [
        "",
        "-f",
        "--flood",
        "10.0.0.0/24",
        "10.0.0.1-20",
        "224.0.0.1",
        "255.255.255.255",
        "0.0.0.0",
        "a b",
        "1.2.3",
        "x;rm",
        "*.lan",
    ],
)
def test_hosts_that_are_not(host):
    with pytest.raises(SensorError):
        sensors.check_host(host)


@pytest.mark.parametrize(
    "url", ["ftp://x/", "file:///etc/passwd", "http://user:pw@x/", "https://", "javascript:alert(1)", "http://-x/"]
)
def test_urls_refused(url):
    with pytest.raises(SensorError):
        sensors.check_url(url)


def test_make_normalises_and_checks():
    s = sensors.make("Web", "HTTPS", "https://example.com/x")
    assert s.kind == "http" and s.port == 0
    assert sensors.make("p", "ping", "Router.LAN").target == "router.lan"
    tcp = sensors.make("t", "tcp", "192.168.1.5", port=445)
    assert tcp.describe() == "192.168.1.5:445"
    dns = sensors.make("d", "dns", "example.com", server="1.1.1.1")
    assert dns.describe() == "example.com @1.1.1.1"
    assert sensors.make("d", "dns", "example.com").server == ""
    assert sensors.make("p", "ping", "1.2.3.4", port=80, server="9.9.9.9").port == 0  # ignored for other kinds
    for kind, target, port in (("smtp", "x", 0), ("tcp", "x", 0), ("ping", "", 0), ("http", "x.com", 0)):
        with pytest.raises(SensorError):
            sensors.make("x", kind, target, port=port)


# status rules ----------------------------------------------------------------------------------------------------
def test_status_rules():
    s = Sensor("x", "tcp", "h", 1, warn_ms=100, down_after=3)
    st = State()
    st = sensors.next_state(s, st, Check(True, 20.0), 1)
    assert (st.status, st.fails, st.latency_ms) == ("ok", 0, 20.0)
    st = sensors.next_state(s, st, Check(True, 250.0), 2)
    assert (st.status, st.detail) == ("warn", "slow")
    st = sensors.next_state(s, st, Check(False, None, "refused"), 3)
    assert (st.status, st.fails, st.latency_ms, st.detail) == ("warn", 1, None, "refused")
    st = sensors.next_state(s, st, Check(False), 4)
    st = sensors.next_state(s, st, Check(False), 5)
    assert (st.status, st.fails, st.detail) == ("down", 3, "failed")
    st = sensors.next_state(s, st, Check(True, None), 6)  # worked, no time measured: OK with no number
    assert (st.status, st.fails, st.latency_ms) == ("ok", 0, None)


def test_alert_only_on_change():
    assert not sensors.worth_alert("unknown", "ok")
    assert not sensors.worth_alert("down", "down")
    assert sensors.worth_alert("unknown", "down") and sensors.worth_alert("ok", "warn") and sensors.worth_alert("down", "ok")


def test_run_all_keeps_order_and_a_crashing_check_is_a_failure(monkeypatch):
    ss = [Sensor(str(i), "tcp", "h", 1) for i in range(5)]
    out = sensors.run_all(ss, lambda s: Check(True, float(s.name)))
    assert [c.latency_ms for c in out] == [0.0, 1.0, 2.0, 3.0, 4.0]
    assert sensors.run_all([], lambda s: Check(True)) == []

    def boom(s):
        raise RuntimeError("x")

    monkeypatch.setitem(sensors.CHECKS, "tcp", boom)
    assert sensors.run_check(ss[0]) == Check(False, None, "RuntimeError")


# checks against local fakes --------------------------------------------------------------------------------------
def test_ping_uses_the_system_ping(monkeypatch):
    from whosonmywifi import discover

    monkeypatch.setattr(discover, "ping_rtt", lambda host, timeout: (True, 3.2))
    assert sensors.check_ping(Sensor("p", "ping", "192.168.1.1")) == Check(True, 3.2)
    monkeypatch.setattr(discover, "ping_rtt", lambda host, timeout: (True, None))
    assert sensors.check_ping(Sensor("p", "ping", "192.168.1.1")) == Check(True, None)  # no time printed: not invented
    monkeypatch.setattr(discover, "ping_rtt", lambda host, timeout: (False, None))
    assert sensors.check_ping(Sensor("p", "ping", "192.168.1.1")).ok is False


def test_tcp_open_and_closed():
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port = srv.getsockname()[1]
    try:
        c = sensors.check_tcp(Sensor("t", "tcp", "127.0.0.1", port, timeout=2))
        assert c.ok and c.latency_ms is not None and c.latency_ms >= 0
    finally:
        srv.close()
    c = sensors.check_tcp(Sensor("t", "tcp", "127.0.0.1", port, timeout=2))
    assert not c.ok and c.latency_ms is None and c.detail == "refused"
    assert sensors.check_tcp(Sensor("t", "tcp", "no-such-host.invalid", 80, timeout=2)).detail == "name not found"


class _Pages(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/ok":
            body = b"x" * 100_000
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/to-ok":
            self.send_response(302)
            self.send_header("Location", "/ok")
            self.end_headers()
        elif self.path == "/to-ftp":
            self.send_response(302)
            self.send_header("Location", "ftp://127.0.0.1/x")
            self.end_headers()
        else:
            self.send_response(503)
            self.end_headers()

    def log_message(self, *a):
        pass


@pytest.fixture
def web_server():
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Pages)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def test_http_statuses(web_server, monkeypatch):
    monkeypatch.delenv("http_proxy", raising=False)
    monkeypatch.delenv("HTTP_PROXY", raising=False)
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    ok = sensors.check_http(Sensor("h", "http", web_server + "/ok", timeout=3))
    assert ok.ok and ok.latency_ms is not None and ok.detail == "HTTP 200"
    assert sensors.check_http(Sensor("h", "http", web_server + "/to-ok", timeout=3)).ok
    bad = sensors.check_http(Sensor("h", "http", web_server + "/down", timeout=3))
    assert bad == Check(False, None, "HTTP 503")
    ftp = sensors.check_http(Sensor("h", "http", web_server + "/to-ftp", timeout=3))
    assert not ftp.ok and ftp.detail == "HTTP 302"  # the redirect off http(s) isn't followed


@pytest.mark.parametrize(
    "exc, detail",
    [
        (urllib.error.URLError(socket.timeout("timed out")), "timeout"),
        (urllib.error.URLError("certificate verify failed: CERTIFICATE_VERIFY_FAILED"), "TLS error"),
        (urllib.error.URLError(ConnectionRefusedError()), "ConnectionRefusedError"),
        (OSError("boom"), "OSError"),
    ],
)
def test_http_failures(exc, detail):
    def opener(req, timeout):
        raise exc

    assert sensors.check_http(Sensor("h", "http", "https://example.com/"), opener=opener) == Check(False, None, detail)


def _reply(qid: int, rcode: int = 0, answers: int = 1) -> bytes:
    return (
        (qid).to_bytes(2, "big")
        + (0x8180 | rcode).to_bytes(2, "big")
        + b"\x00\x01"
        + answers.to_bytes(2, "big")
        + b"\x00\x00\x00\x00"
    )


class FakeUdp:
    """A socket stand-in: replies built from the query id, in order."""

    def __init__(self, replies):
        self.replies, self.sent = replies, []
        self.timeout = None

    def settimeout(self, t):
        self.timeout = t

    def sendto(self, data, addr):
        self.sent.append((data, addr))

    def recvfrom(self, n):
        if not self.replies:
            raise socket.timeout()
        make = self.replies.pop(0)
        qid = int.from_bytes(self.sent[-1][0][:2], "big")
        return make(qid)

    def close(self):
        pass


def test_dns_query_and_answer_round_trip():
    q = sensors.dns_query("example.com", 0x1234)
    assert q[:2] == b"\x12\x34" and b"\x07example\x03com\x00" in q
    assert sensors.dns_answer(_reply(0x1234, 0, 2), 0x1234) == (0, 2)
    for bad in (b"", b"\x00" * 11, _reply(0x9999)):
        with pytest.raises(SensorError):
            sensors.dns_answer(bad, 0x1234)
    with pytest.raises(SensorError):
        sensors.dns_query("a.." + "b" * 70, 1)


def test_dns_with_a_server_ignores_strangers_and_reads_rcode():
    s = Sensor("d", "dns", "example.com", server="192.0.2.53", timeout=2)
    fake = FakeUdp(
        [
            lambda q: (_reply(q), ("198.51.100.1", 53)),  # someone else: ignored
            lambda q: (_reply(q ^ 1), ("192.0.2.53", 53)),  # wrong id: ignored
            lambda q: (b"junk", ("192.0.2.53", 53)),  # not DNS: ignored
            lambda q: (_reply(q), ("192.0.2.53", 53)),
        ]
    )
    c = sensors.check_dns(s, sock_factory=lambda: fake)
    assert c.ok and c.latency_ms is not None
    assert fake.sent[0][1] == ("192.0.2.53", 53)
    assert sensors.check_dns(s, lambda: FakeUdp([lambda q: (_reply(q, 3), ("192.0.2.53", 53))])) == Check(False, None, "NXDOMAIN")
    assert sensors.check_dns(s, lambda: FakeUdp([lambda q: (_reply(q, 0, 0), ("192.0.2.53", 53))])).detail == "no answer"
    assert sensors.check_dns(s, lambda: FakeUdp([])).detail == "timeout"


def test_dns_with_the_system_resolver(monkeypatch):
    s = Sensor("d", "dns", "example.com", timeout=2)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("192.0.2.1", 0))])
    assert sensors.check_dns(s).ok

    def fail(*a, **k):
        raise socket.gaierror("nope")

    monkeypatch.setattr(socket, "getaddrinfo", fail)
    assert sensors.check_dns(s).detail == "name not found"
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: time.sleep(3))
    assert sensors.check_dns(Sensor("d", "dns", "example.com", timeout=0.2)).detail == "timeout"


# config ----------------------------------------------------------------------------------------------------------
def _cfg(text: str) -> cfgmod.MonitorConfig:
    return cfgmod.parse(text)


def test_config_reads_sensor_sections():
    cfg = _cfg(
        "[sensor:Router]\ntype = http\ntarget = http://192.168.1.1/\nwarn_ms = 300\ndown_after = 2\n"
        "[sensor:NAS]\ntype = tcp\ntarget = 192.168.1.20\nport = 445\ntimeout = 3\n"
        "[sensor:DNS]\ntype = dns\ntarget = example.com\nserver = 1.1.1.1\n"
    )
    assert [(s.name, s.kind, s.warn_ms, s.down_after, s.timeout) for s in cfg.sensors] == [
        ("Router", "http", 300.0, 2, 5.0),
        ("NAS", "tcp", 500.0, 3, 3.0),
        ("DNS", "dns", 500.0, 3, 5.0),
    ]
    assert _cfg("").sensors == []


@pytest.mark.parametrize(
    "text, err",
    [
        ("[sensor:]\ntype = ping\ntarget = 1.1.1.1\n", "name"),
        ("[sensor:A]\ntype = ping\ntarget = 1.1.1.1\n[sensor:a]\ntype = ping\ntarget = 1.1.1.2\n", "already"),
        ("[sensor:A]\ntype = smtp\ntarget = x\n", "type"),
        ("[sensor:A]\ntype = tcp\ntarget = 192.168.1.2\n", "port"),
        ("[sensor:A]\ntype = ping\ntarget = 10.0.0.0/8\n", "host"),
        ("[sensor:A]\ntype = ping\ntarget = 1.1.1.1\nwarn_ms = 0\n", "warn_ms"),
        ("[sensor:A]\ntype = ping\ntarget = 1.1.1.1\ndown_after = 50\n", "down_after"),
        ("[sensor:A]\ntype = http\ntarget = https://x.com/\npassword = hunter2\n", "secrets"),
    ],
)
def test_config_sensor_errors(text, err):
    with pytest.raises(cfgmod.ConfigError, match=err):
        _cfg(text)


def test_config_sensor_cap():
    text = "".join(f"[sensor:S{i}]\ntype = ping\ntarget = 192.168.1.{i + 1}\n" for i in range(sensors.MAX_SENSORS + 1))
    with pytest.raises(cfgmod.ConfigError, match="at most"):
        _cfg(text)


def test_sample_config_documents_sensors_and_still_parses():
    assert "[sensor:Router web page]" in cfgmod.SAMPLE
    assert cfgmod.parse(cfgmod.SAMPLE).sensors == []  # the examples are commented out


# monitor ---------------------------------------------------------------------------------------------------------
class Capture:
    name = "capture"

    def __init__(self):
        self.sent = []

    def send(self, subject, text, payload):
        self.sent.append((subject, text, payload))


def _monitor(hist, script, lang="en", channel=None):
    cfg = cfgmod.MonitorConfig(language=lang, on_new=False, on_offline="no")
    cfg.site.name = "HQ"
    cfg.sensors = [sensors.make("Web", "http", "https://example.com/", warn_ms=100, down_after=2)]
    seq = iter(script)

    def scan():
        res = demo_result("en", seed=1)
        res.devices = []  # only the sensors speak in these tests
        return res

    return Monitor(cfg, scan, hist, [channel] if channel else [], log=lambda s: None,
                   check=lambda s: next(seq))  # fmt: skip


def test_monitor_alerts_only_on_status_change():
    hist, ch = History(":memory:"), Capture()
    script = [Check(True, 20.0), Check(True, 30.0), Check(False, None, "HTTP 503"), Check(False, None, "HTTP 503"),
              Check(False, None, "HTTP 503"), Check(True, 25.0)]  # fmt: skip
    mon = _monitor(hist, script, channel=ch)
    kinds = []
    for _ in script:
        evs = mon.run_once()
        kinds.append([e.detail for e in evs if e.kind == "sensor"])
    assert kinds == [[], [], ["ok>warn HTTP 503"], ["warn>down HTTP 503"], [], ["down>ok"]]
    assert len(ch.sent) == 3
    subject, text, payload = ch.sent[1]
    assert "1 sensor change(s)" in subject and "Sensor · Web · Down · was Warning · HTTP 503 · https://example.com/" in text
    assert payload["events"][0]["kind"] == "sensor"
    latest = hist.latest_sensors("HQ")
    assert latest[0]["status"] == "ok" and latest[0]["latency_ms"] == 25.0
    summary = hist.sensor_summary(0)
    assert summary[0]["checks"] == 6 and summary[0]["uptime"] == round(100 * 4 / 6, 1) and summary[0]["avg_ms"] == 25.0


def test_monitor_restart_does_not_alert_again(tmp_path):
    db = tmp_path / "h.db"
    hist = History(db)
    mon = _monitor(hist, [Check(False), Check(False)])
    mon.run_once()
    assert [e.detail for e in mon.run_once()] == ["warn>down failed"]
    hist.close()
    hist = History(db)
    mon2 = _monitor(hist, [Check(False), Check(True, 5.0)])
    assert mon2.sensor_state["Web"].status == "down"
    assert mon2.run_once() == []  # still down: nothing new to say
    assert [e.detail for e in mon2.run_once()] == ["down>ok"]


def test_monitor_message_in_indonesian():
    hist, ch = History(":memory:"), Capture()
    mon = _monitor(hist, [Check(True, 500.0)], lang="id", channel=ch)
    mon.run_once()
    subject, text, _ = ch.sent[0]
    assert "1 sensor berubah status" in subject and "Sensor · Web · Peringatan · lebih lambat dari batasnya" in text


def test_monitor_keeps_going_when_sensors_break():
    hist = History(":memory:")
    logs = []
    mon = _monitor(hist, [])
    mon.log = logs.append
    mon.history.record_checks = None  # type: ignore[assignment]  # simulate a broken history write
    assert mon.run_once() == []
    assert any("Sensors couldn't run" in line for line in logs)


def test_prune_drops_old_checks():
    hist = History(":memory:")
    hist.record_checks("s", [{"ts": 1.0, "name": "a", "kind": "ping", "status": "ok"}])
    hist.record_checks("s", [{"ts": time.time(), "name": "a", "kind": "ping", "status": "down"}])
    hist.prune(1)
    assert [r["status"] for r in hist.latest_sensors()] == ["down"]
    assert hist.sensor_summary(0)[0]["checks"] == 1


def test_siem_knows_the_sensor_event():
    line = siem.to_json({"kind": "sensor", "ts": 1.0, "site": "s", "name": "Web", "detail": "ok>down"})
    assert json.loads(line)["event"] == "sensor"
    assert "Sensor status changed" in siem.to_cef({"kind": "sensor", "ts": 1.0, "name": "Web"})


# demo ------------------------------------------------------------------------------------------------------------
def test_demo_sensors_never_touch_the_network(monkeypatch):
    def no_network(*a, **k):
        raise AssertionError("network used")

    monkeypatch.setattr(socket, "socket", no_network)
    monkeypatch.setattr(socket, "getaddrinfo", no_network)
    check = demo_check(lambda: 3)
    by_name = {s.name: check(s) for s in demo_sensors("en")}
    assert by_name["Front camera"] == Check(False, None, "no reply")  # the camera is off 03:00-04:00 in the demo scans
    assert all(c.ok for n, c in by_name.items() if n != "Front camera")
    assert {s.name for s in demo_sensors("id")} >= {"Kamera depan", "Website toko"}


def test_demo_history_has_sensors_and_their_changes():
    hist = demo_db("en", hours=24)
    rows = hist.latest_sensors()
    assert len(rows) == 5 and all(r["demo"] for r in rows)
    camera = [e for e in hist.events() if e.kind == "sensor" and e.name == "Front camera"]
    assert any(e.detail.startswith("warn>down") for e in camera)
    assert hist.overview(0)["sensors"]
    hist.close()


# dashboard -------------------------------------------------------------------------------------------------------
def _get(port, path, cookie=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.request("GET", path, headers={"Host": "127.0.0.1", **({"Cookie": cookie} if cookie else {})})
    r = c.getresponse()
    body = r.read()
    c.close()
    return r.status, json.loads(body)


def _serve(dash):
    from whosonmywifi.web import serve

    httpd, _ = serve(dash, port=0, open_browser=False)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, httpd.server_address[1]


def test_api_sensors():
    from whosonmywifi.web import Dashboard

    rows = [{"site": "s", "name": "Web", "status": "down", "latency_ms": None}]
    for fn, available, n in ((None, False, 0), (lambda: None, False, 0), (lambda: rows, True, 1)):
        dash = Dashboard(lambda: demo_result("en", seed=1), None, None, interval=0, sensors_fn=fn)
        httpd, port = _serve(dash)
        try:
            code, body = _get(port, "/api/sensors")
            assert code == 200 and body["available"] is available and len(body["sensors"]) == n
            assert dash.state()["sensors"] is (fn is not None)
        finally:
            httpd.shutdown()
            httpd.server_close()


def test_api_sensors_needs_login_in_business_mode():
    from whosonmywifi.auth import UserStore
    from whosonmywifi.store import Store
    from whosonmywifi.web import Dashboard

    us = UserStore()
    us.add("boss", "correct horse battery staple", "admin")
    us.save()
    dash = Dashboard(lambda: demo_result("en", seed=1), Store(), None, interval=0, users=UserStore(), sensors_fn=lambda: [])
    httpd, port = _serve(dash)
    try:
        assert _get(port, "/api/sensors")[0] == 401
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_sensors_source(tmp_path, monkeypatch):
    fn = cli._sensors_source(SimpleNamespace(demo=True, lang="en"))
    rows = fn()
    assert len(rows) == 5 and fn() is rows  # cached
    ini = tmp_path / "monitor.ini"
    db = tmp_path / "hist.db"
    ini.write_text(f"[history]\npath = {db}\n", encoding="utf-8")
    monkeypatch.setattr(cfgmod, "default_path", lambda: ini)
    read = cli._sensors_source(SimpleNamespace(demo=False, lang="en"))
    assert read() is None  # no history file yet: nothing to show, nothing made up
    h = History(db)
    h.record_checks("HQ", [{"ts": time.time(), "name": "Web", "kind": "http", "status": "ok", "latency_ms": 12.0}])
    h.close()
    assert read()[0]["name"] == "Web"


def test_dashboard_sensor_note_says_demo():
    """The History view's sensors footnote adds the demo label when the numbers are made up."""
    from pathlib import Path

    html = (Path(__file__).resolve().parents[1] / "src" / "whosonmywifi" / "static" / "index.html").read_text(encoding="utf-8")
    assert 't("w_sens_note") + (HIST.demo ? " " + t("w_hist_demo") : "")' in html
