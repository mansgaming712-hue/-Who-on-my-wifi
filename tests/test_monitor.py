"""Always-on monitor: config, authorisation, history, alert channels (against local fakes only)."""

from __future__ import annotations

import http.server
import ipaddress
import json
import socketserver
import threading
import urllib.parse

import pytest

from whosonmywifi import alerts, cli
from whosonmywifi import config as cfgmod
from whosonmywifi.cli import main
from whosonmywifi.demo import demo_result
from whosonmywifi.history import History
from whosonmywifi.models import Device, ScanResult
from whosonmywifi.monitor import Monitor

NET = "192.168.1.0/24"
TOKEN = "123456:TEST-ONLY-TOKEN"


def _cfg(extra: str = "", authorized: str = "yes", network: str = NET) -> cfgmod.MonitorConfig:
    text = f"[site]\nname = Test site\nnetwork = {network}\nauthorized = {authorized}\n{extra}"
    return cfgmod.parse(text)


# Config ------------------------------------------------------------------------------


def test_sample_config_parses_and_is_not_authorised_by_default():
    cfg = cfgmod.parse(cfgmod.SAMPLE)
    assert cfg.site.authorized is False
    assert cfg.interval == 300 and cfg.on_offline == "known" and cfg.language == "en"
    assert cfgmod.check_authorized(cfg, "192.168.1.0/24") == "mon_not_authorized"


@pytest.mark.parametrize(
    "text,err",
    [
        ("[telegram]\nbot_token = abc", "secrets don't go"),
        ("[email]\nhost = mail.example.com\npassword = x\nto = a@example.com", "secrets don't go"),
        ("[site]\nnetwork = 8.8.8.0/24", "not a private range"),
        ("[site]\nnetwork = nope", "not a valid"),
        ("[site]\nauthorized = maybe", "yes or no"),
        ("[scan]\ninterval = 5", "between"),
        ("[alerts]\non_offline = sometimes", "known, all or no"),
        ("[email]\nhost = mail.example.com", "recipient"),
        ("[webhook]\nurl = ftp://example.com", "https://"),
    ],
)
def test_config_rejects_bad_values(text, err):
    with pytest.raises(cfgmod.ConfigError, match=err):
        cfgmod.parse(text)


def test_authorisation_must_match_this_network():
    cfg = _cfg()
    assert cfgmod.check_authorized(cfg, "192.168.1.0/24") == ""
    assert cfgmod.check_authorized(cfg, "192.168.7.0/24") == "mon_wrong_network"
    assert cfgmod.check_authorized(_cfg(network=""), "192.168.1.0/24") == "mon_no_network"


def test_init_writes_once(tmp_path, capsys):
    path = tmp_path / "monitor.ini"
    assert main(["monitor", "--init", "--config", str(path), "--lang", "en"]) == 0
    assert "authorized = no" in path.read_text()
    path.write_text("edited")
    assert main(["monitor", "--init", "--config", str(path), "--lang", "en"]) == 1
    assert path.read_text() == "edited"


def test_monitor_refuses_unauthorised_network(tmp_path, monkeypatch):
    from whosonmywifi import netinfo

    path = tmp_path / "m.ini"
    path.write_text(f"[site]\nnetwork = {NET}\nauthorized = no\n")
    local = netinfo.LocalNet(ip="192.168.1.20", network=ipaddress.IPv4Network(NET), gateway="192.168.1.1")
    monkeypatch.setattr(netinfo, "detect", lambda: local)
    with pytest.raises(SystemExit, match="Not scanning"):
        main(["monitor", "--once", "--config", str(path), "--lang", "en"])
    path.write_text("[site]\nnetwork = 192.168.9.0/24\nauthorized = yes\n")
    with pytest.raises(SystemExit, match="192.168.9.0/24"):
        main(["monitor", "--once", "--config", str(path), "--lang", "en"])


# History -----------------------------------------------------------------------------


def test_history_keeps_bandwidth_null_without_router(tmp_path):
    h = History(tmp_path / "h.db")
    res = demo_result("en", seed=1, with_bandwidth=False)
    h.record_scan("A", res)
    h.record_scan("A", res)
    devs = {d["mac"]: d for d in h.devices("A")}
    assert len(devs) == 13 and devs["48:8f:5a:11:22:01"]["scans"] == 2
    line = h.device_timeline("48:8f:5a:11:22:01")
    assert len(line) == 2 and line[0]["rx_bps"] is None and line[0]["tx_bps"] is None
    with_bw = demo_result("en", seed=1)
    h.record_scan("A", with_bw)
    assert h.device_timeline("de:ad:be:ef:66:66")[0]["rx_bps"] > 0
    assert h.scans()[0]["demo"] == 1


def test_history_prune(tmp_path):
    h = History(tmp_path / "h.db")
    res = demo_result("en", seed=1)
    res.started_at = 1000.0
    h.record_scan("A", res)
    assert h.prune(retain_days=1) == 1
    assert h.scans() == []


# Event detection ---------------------------------------------------------------------


def _res(devs: list[Device]) -> ScanResult:
    return ScanResult(network=NET, interface_ip="192.168.1.20", gateway="192.168.1.1", devices=devs, started_at=1.0, duration=1.0)


def test_events_new_back_offline_online(tmp_path):
    cam = Device(ip="192.168.1.41", mac="bc:ad:28:88:99:41", label="Front camera")
    stranger = Device(ip="192.168.1.66", mac="02:00:00:00:00:66", is_new=True)
    rounds = [[cam, stranger], [], [], [cam]]
    it = iter(rounds)
    log: list[str] = []
    mon = Monitor(
        _cfg(), lambda: _res(next(it)), History(tmp_path / "h.db"), known=lambda: {cam.mac: "Front camera"}, log=log.append
    )
    kinds = [[e.kind for e in mon.run_once()] for _ in rounds]
    assert kinds == [["new"], [], ["offline"], ["online"]]
    assert [e.kind for e in reversed(mon.history.events())] == ["new", "offline", "online"]
    assert all(e.delivered == "" for e in mon.history.events())


@pytest.mark.parametrize("lang,word", [("en", "new device"), ("id", "perangkat baru")])
def test_alert_message_is_translated_and_marks_demo(tmp_path, lang, word):
    cfg = _cfg(f"[alerts]\nlanguage = {lang}\n")
    mon = Monitor(cfg, lambda: demo_result(lang, seed=1), History(tmp_path / "h.db"), demo=True, log=lambda s: None)
    events = mon.detect(demo_result(lang, seed=1))
    subject, text = mon.message(events, "192.168.88.0/24")
    assert subject.startswith("[DEMO] Test site:") and word in subject
    assert "de:ad:be:ef:66:66" in text and "192.168.88.0/24" in text


# Channels against local fakes ----------------------------------------------------------


class _Capture(http.server.BaseHTTPRequestHandler):
    hits: list = []
    status = 200

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        type(self).hits.append((self.path, {k.lower(): v for k, v in self.headers.items()}, body))
        self.send_response(type(self).status)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *a):
        pass


@pytest.fixture
def fake_http():
    _Capture.hits = []
    _Capture.status = 200
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Capture)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", _Capture
    srv.shutdown()


class _SMTP(socketserver.StreamRequestHandler):
    messages: list = []

    def handle(self):
        self.wfile.write(b"220 fake ESMTP\r\n")
        data_mode, buf = False, []
        while True:
            line = self.rfile.readline()
            if not line:
                return
            if data_mode:
                if line == b".\r\n":
                    type(self).messages.append(b"".join(buf).decode())
                    data_mode, buf = False, []
                    self.wfile.write(b"250 ok\r\n")
                else:
                    buf.append(line)
                continue
            cmd = line[:4].upper()
            if cmd in (b"EHLO", b"HELO"):
                self.wfile.write(b"250 fake\r\n")
            elif cmd == b"DATA":
                data_mode = True
                self.wfile.write(b"354 go\r\n")
            elif cmd == b"QUIT":
                self.wfile.write(b"221 bye\r\n")
                return
            else:
                self.wfile.write(b"250 ok\r\n")


@pytest.fixture
def fake_smtp():
    _SMTP.messages = []
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), _SMTP)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_address[1], _SMTP
    srv.shutdown()


def test_webhook_signs_and_sends_json(fake_http):
    url, cap = fake_http
    ok, failed = alerts.deliver([alerts.Webhook(url + "/hook", secret="s3")], "Subj", "Body", {"events": [{"kind": "new"}]})
    assert ok == ["webhook"] and not failed
    path, headers, body = cap.hits[0]
    data = json.loads(body)
    assert data["text"] == "Subj\nBody" and data["events"][0]["kind"] == "new"
    import hashlib
    import hmac

    assert headers["x-whosonmywifi-signature"] == "sha256=" + hmac.new(b"s3", body, hashlib.sha256).hexdigest()


def test_telegram_uses_token_but_never_leaks_it(fake_http):
    url, cap = fake_http
    tg = alerts.Telegram(TOKEN, "-1001", api=url)
    assert alerts.deliver([tg], "S", "T", {}) == (["telegram"], {})
    path, _, body = cap.hits[0]
    assert path == f"/bot{TOKEN}/sendMessage"
    assert urllib.parse.parse_qs(body.decode())["chat_id"] == ["-1001"]
    cap.status = 401
    ok, failed = alerts.deliver([tg], "S", "T", {})
    assert ok == [] and failed == {"telegram": "HTTP 401"} and TOKEN not in str(failed)


def test_email_via_local_smtp(fake_smtp):
    port, srv = fake_smtp
    mail = alerts.Email("127.0.0.1", port, "noc@example.com", ["it@example.com"], starttls=False)
    assert alerts.deliver([mail], "Head office: 1 new device(s)", "line one", {}) == (["email"], {})
    assert "Subject: Head office: 1 new device(s)" in srv.messages[0] and "it@example.com" in srv.messages[0]


def test_one_failing_channel_does_not_stop_the_others(fake_http):
    url, cap = fake_http
    dead = alerts.Webhook("http://127.0.0.1:9/nothing")
    ok, failed = alerts.deliver([dead, alerts.Webhook(url)], "S", "T", {})
    assert ok == ["webhook"] and "webhook" in failed and len(cap.hits) == 1


def test_channels_need_their_secret_from_env():
    cfg = _cfg(
        "[telegram]\nchat_id = 42\n[email]\nhost = 127.0.0.1\nuser = noc\nto = it@example.com\n[webhook]\nurl = https://example.com/h\n"
    )
    chans, problems = alerts.channels_from_config(cfg, env={})
    assert [c.name for c in chans] == ["webhook"]
    assert any("WHOSONMYWIFI_TELEGRAM_TOKEN" in p for p in problems) and any("SMTP_PASSWORD" in p for p in problems)
    chans, problems = alerts.channels_from_config(
        cfg, env={"WHOSONMYWIFI_TELEGRAM_TOKEN": TOKEN, "WHOSONMYWIFI_SMTP_PASSWORD": "x"}
    )
    assert [c.name for c in chans] == ["telegram", "email", "webhook"] and not problems


def test_monitor_delivers_and_records(tmp_path, fake_http):
    url, cap = fake_http
    cfg = _cfg(f"[webhook]\nurl = {url}\n")
    mon = Monitor(
        cfg, lambda: demo_result("en", seed=1), History(tmp_path / "h.db"), [alerts.Webhook(url)], demo=True, log=lambda s: None
    )
    events = mon.run_once()
    assert {e.kind for e in events} == {"new", "back"}
    payload = json.loads(cap.hits[0][2])
    assert payload["demo"] is True and payload["site"] == "Test site"
    assert all(e.delivered == "webhook" for e in mon.history.events())


# CLI -----------------------------------------------------------------------------------


def test_demo_monitor_and_history_cli(tmp_path, capsys):
    path = tmp_path / "m.ini"
    path.write_text(f"[site]\nname = Demo site\nnetwork = {NET}\nauthorized = yes\n[history]\npath = {tmp_path / 'h.db'}\n")
    assert main(["monitor", "--demo", "--config", str(path), "--lang", "en"]) == 0
    out = capsys.readouterr().out
    assert "Demo mode" in out and "13 device(s)" in out
    # Demo data goes to its own file, never into the site's real history.
    assert (tmp_path / "h-demo.db").exists() and not (tmp_path / "h.db").exists()
    assert main(["history", "--config", str(path), "--lang", "en"]) == 0
    assert "No history yet" in capsys.readouterr().out


def test_history_cli_lists_events(tmp_path, capsys):
    path = tmp_path / "m.ini"
    path.write_text(f"[site]\nnetwork = {NET}\nauthorized = yes\n[history]\npath = {tmp_path / 'h.db'}\n")
    h = History(tmp_path / "h.db")
    Monitor(cfgmod.load(path), lambda: demo_result("en", seed=1), h, log=lambda s: None).run_once()
    assert main(["history", "events", "--config", str(path), "--json"]) == 0
    rows = json.loads(capsys.readouterr().out)
    assert {r["kind"] for r in rows} == {"new", "back"}
    assert main(["history", "devices", "--config", str(path), "--lang", "id"]) == 0
    assert "48:8f:5a:11:22:01" in capsys.readouterr().out
    assert cli.PresenceTracker  # still importable from cli for the watch command
