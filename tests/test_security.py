"""Security: untrusted text from the network stays inert, and the dashboard rejects anything it shouldn't take."""

from __future__ import annotations

import http.client
import json
import threading
import time

import pytest

from whosonmywifi import alerts, cli, scan
from whosonmywifi.demo import demo_result
from whosonmywifi.i18n import T
from whosonmywifi.models import Device, safe_text
from whosonmywifi.render import render_evidence, render_table
from whosonmywifi.store import Store

EVIL_NAME = "\x1b]0;pwned\x07\x1b[31mTV‮gnp.exe\r\nfake line $(calc) `id` 'q\" "


def test_safe_text_removes_control_and_bidi_characters():
    out = safe_text(EVIL_NAME)
    assert "\x1b" not in out and "\x07" not in out and "‮" not in out and "\n" not in out and "\r" not in out
    assert out.startswith("]0;pwned[31mTV") and "fake line" in out
    assert safe_text("a" * 500, 50) == "a" * 50
    assert safe_text("Ayu-MacBook-Air") == "Ayu-MacBook-Air"
    assert safe_text("Kamar 3   lantai\t2") == "Kamar 3 lantai 2"


def test_names_from_the_network_are_cleaned_before_display(monkeypatch, fake_network):
    monkeypatch.setattr(scan.mdns, "lookup", lambda ip: EVIL_NAME if ip == "192.168.1.22" else "")
    res = scan.run_scan(scan.ScanOptions(), store=None, local=fake_network)
    phone = next(d for d in res.devices if d.ip == "192.168.1.22")
    assert "\x1b" not in phone.hostname and "\n" not in phone.hostname
    for e in phone.evidence:
        assert "\x1b" not in e["value"] and "\x1b" not in e["detail"]
    table = render_table(res, T("en"), color=False) + render_evidence(res, T("en"), color=False)
    assert "\x1b" not in table and "‮" not in table


def test_evidence_values_are_cleaned():
    d = Device(ip="192.168.1.5")
    d.add_evidence("name", EVIL_NAME, "upnp", "http://192.168.1.5/\x1b[2J")
    assert "\x1b" not in d.evidence[0]["value"] and "\x1b" not in d.evidence[0]["detail"]


class _Calls:
    def __init__(self):
        self.calls = []

    def run(self, cmd, **kw):
        self.calls.append((cmd, kw))

    Popen = run


@pytest.mark.parametrize("platform", ["darwin", "linux", "win32"])
def test_notification_never_puts_device_text_into_a_script(monkeypatch, platform):
    calls = _Calls()
    monkeypatch.setattr(cli.sys, "platform", platform)
    monkeypatch.setattr(cli.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(cli.subprocess, "run", calls.run)
    monkeypatch.setattr(cli.subprocess, "Popen", calls.Popen)
    body = '-x $(Start-Process calc) "; do shell script "id" --'
    cli.notify("Who's On My WiFi", body)
    [(cmd, kw)] = calls.calls
    assert isinstance(cmd, list) and "shell" not in kw
    if platform == "darwin":
        script = " ".join(cmd[1:-2])
        assert body not in script and cmd[-1] == body and cmd[-2] == "Who's On My WiFi"
    elif platform == "linux":
        assert cmd[:2] == ["notify-send", "--"] and cmd[-1] == body
    else:
        assert body not in " ".join(cmd) and kw["env"]["WIFIWHO_BODY"] == body
        assert "-NonInteractive" in cmd


def test_alerts_refuse_non_http_urls():
    with pytest.raises(alerts.AlertError):
        alerts._post("file:///etc/passwd", b"", {})
    with pytest.raises(alerts.AlertError):
        alerts.Webhook("ftp://example.invalid/hook").send("s", "t", {})


# dashboard ---------------------------------------------------------------------------------------------------


@pytest.fixture
def dashboard(tmp_path):
    from whosonmywifi.web import Dashboard, serve

    store = Store()
    dash = Dashboard(lambda: demo_result("en", seed=1), store, None, interval=0)
    httpd, url = serve(dash, port=0, open_browser=False)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    for _ in range(100):
        if dash.result:
            break
        time.sleep(0.05)
    yield dash, httpd.server_address[1]
    httpd.shutdown()


def _raw(port, method, path, headers, body=b""):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    c.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
    for k, v in headers.items():
        c.putheader(k, v)
    c.endheaders()
    if body:
        c.send(body)
    r = c.getresponse()
    out = r.status, dict(r.getheaders()), r.read()
    c.close()
    return out


def test_dashboard_binds_to_localhost_only(dashboard):
    dash, port = dashboard
    from whosonmywifi.web import serve

    httpd, url = serve(dash, port=0, open_browser=False)
    try:
        assert httpd.server_address[0] == "127.0.0.1" and url.startswith("http://127.0.0.1:")
    finally:
        httpd.server_close()


def test_dashboard_sends_protective_headers(dashboard):
    _, port = dashboard
    code, headers, _ = _raw(port, "GET", "/", {"Host": "127.0.0.1"})
    assert code == 200
    csp = headers["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in csp and "default-src 'self'" in csp
    assert headers["X-Frame-Options"] == "DENY" and headers["X-Content-Type-Options"] == "nosniff"
    assert headers["Referrer-Policy"] == "no-referrer" and "Access-Control-Allow-Origin" not in headers


@pytest.mark.parametrize(
    "headers,body,code",
    [
        ({"Host": "evil.example", "X-Token": "TOKEN"}, b"{}", 403),  # DNS rebinding
        ({"Host": "127.0.0.1", "X-Token": "wrong"}, b"{}", 403),
        ({"Host": "127.0.0.1"}, b"{}", 403),
        ({"Host": "127.0.0.1", "X-Token": "TOKEN", "Content-Length": "-5"}, b"", 413),
        ({"Host": "127.0.0.1", "X-Token": "TOKEN", "Content-Length": "abc"}, b"", 400),
        ({"Host": "127.0.0.1", "X-Token": "TOKEN", "Content-Length": "999999"}, b"", 413),
        ({"Host": "127.0.0.1", "X-Token": "TOKEN", "Content-Length": "2"}, b"[]", 400),
        ({"Host": "127.0.0.1", "X-Token": "TOKEN", "Content-Length": "3"}, b"{x}", 400),
    ],
)
def test_dashboard_rejects_bad_posts(dashboard, headers, body, code):
    dash, port = dashboard
    headers = {k: (dash.token if v == "TOKEN" else v) for k, v in headers.items()}
    if body and "Content-Length" not in headers:
        headers["Content-Length"] = str(len(body))
    got, _, _ = _raw(port, "POST", "/api/scan", headers, body)
    assert got == code


def test_dashboard_label_is_cleaned_and_mac_checked(dashboard):
    dash, port = dashboard
    h = {"Host": "127.0.0.1", "X-Token": dash.token, "Content-Type": "application/json"}
    bad = json.dumps({"mac": "not-a-mac; rm -rf /", "name": "x"}).encode()
    code, _, _ = _raw(port, "POST", "/api/known", {**h, "Content-Length": str(len(bad))}, bad)
    assert code == 400
    good = json.dumps({"mac": "c8:08:e9:10:20:30", "name": "TV\x1b[2J\n" + "x" * 200}).encode()
    code, _, _ = _raw(port, "POST", "/api/known", {**h, "Content-Length": str(len(good))}, good)
    assert code == 200
    label = dash.store.label_for("c8:08:e9:10:20:30")
    assert "\x1b" not in label and "\n" not in label and len(label) <= 60


def test_mikrotik_plugin_only_reads():
    """Every RouterOS command the plugin can send is a print, a torch sample or the login."""
    import re
    from pathlib import Path

    import whosonmywifi.routers.mikrotik as mk

    src = Path(mk.__file__).read_text(encoding="utf-8")
    commands = set(re.findall(r'"(/[a-z][a-z0-9/-]*)"', src))
    assert commands, "no commands found"
    for cmd in commands:
        assert cmd.endswith("/print") or cmd in ("/tool/torch", "/login"), cmd


def test_no_shell_true_anywhere():
    from pathlib import Path

    import whosonmywifi

    root = Path(whosonmywifi.__file__).parent
    for path in root.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "shell=True" not in text, path
        assert "os.system(" not in text and "os.popen(" not in text, path
