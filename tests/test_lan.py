"""--lan: the dashboard opens to other computers only in business mode, over HTTPS, on a private address."""

from __future__ import annotations

import http.client
import json
import shutil
import ssl
import subprocess
import threading
import time

import pytest

from whosonmywifi import cli, web
from whosonmywifi.auth import UserStore
from whosonmywifi.demo import demo_result
from whosonmywifi.store import Store

PW = "correct horse battery staple"


def _dash(users=True):
    if users:
        us = UserStore()
        us.add("boss", PW, "admin")
        us.save()
    return web.Dashboard(lambda: demo_result("en", seed=1), Store(), None, interval=0, users=UserStore() if users else None)


@pytest.fixture
def cert(tmp_path):
    """A throwaway self-signed certificate made at test time; no key material lives in the repo."""
    if not shutil.which("openssl"):
        pytest.skip("openssl not installed")
    c, k = tmp_path / "c.pem", tmp_path / "k.pem"
    subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(k), "-out", str(c), "-days", "1",
         "-subj", "/CN=127.0.0.1"],
        check=True, capture_output=True, timeout=60,
    )  # fmt: skip
    return str(c), str(k)


def test_needs_business():
    with pytest.raises(web.LanError, match="lan_needs_business"):
        web.lan_server(_dash(users=False), "192.168.1.10", 0, "c", "k")


def test_needs_tls():
    with pytest.raises(web.LanError, match="lan_needs_tls"):
        web.lan_server(_dash(), "192.168.1.10", 0, "", "")


@pytest.mark.parametrize("ip", ["198.51.100.7", "127.0.0.1", "0.0.0.0", "", "not-an-ip", "203.0.113.5"])
def test_only_private_addresses(ip):
    with pytest.raises(web.LanError):
        web.lan_address(ip)


def test_private_address_ok():
    assert web.lan_address("192.168.1.10") == "192.168.1.10"
    assert web.lan_address("10.0.0.5") == "10.0.0.5"


def test_bad_cert_names_no_file_contents(tmp_path):
    bad = tmp_path / "x.pem"
    bad.write_text("not a certificate")
    with pytest.raises(web.LanError) as e:
        web.tls_context(str(bad), str(bad))
    assert e.value.args == ("lan_cert_bad",)


def test_https_only_and_secure_cookie(cert, monkeypatch):
    monkeypatch.setattr(web, "lan_address", lambda ip: "127.0.0.1")  # the test can't own a real LAN address
    dash = _dash()
    httpd, url = web.lan_server(dash, "192.168.1.10", 0, *cert)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        port = httpd.server_address[1]
        assert url.startswith("https://127.0.0.1:")
        # Plain HTTP gets no page.
        plain = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        with pytest.raises((http.client.HTTPException, OSError)):
            plain.request("GET", "/api/session", headers={"Host": "127.0.0.1"})
            plain.getresponse().read()
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE  # self-signed test certificate
        # A connection that never says anything must not stop others from getting in.
        import socket

        idle = socket.create_connection(("127.0.0.1", port), timeout=5)

        def call(method, path, body=None, cookie=None, host="127.0.0.1"):
            c = http.client.HTTPSConnection("127.0.0.1", port, timeout=10, context=ctx)
            h = {"Host": host, "Content-Type": "application/json"}
            data = json.dumps(body).encode() if body is not None else None
            if method == "POST":
                h["X-Token"] = dash.token
            if cookie:
                h["Cookie"] = cookie
            c.request(method, path, body=data, headers=h)
            r = c.getresponse()
            return r.status, r.getheader("Set-Cookie") or "", r.read()

        assert call("GET", "/api/state")[0] == 401
        assert call("GET", "/api/session", host="evil.example")[0] == 403
        status, cookie, _ = call("POST", "/api/login", {"user": "boss", "password": PW})
        assert status == 200 and "; Secure" in cookie and "HttpOnly" in cookie
        for _ in range(100):
            if dash.result:
                break
            time.sleep(0.05)
        assert call("GET", "/api/state", cookie=cookie.split(";")[0])[0] == 200
        idle.close()
    finally:
        httpd.shutdown()


def test_cli_refuses_without_business(capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["web", "--demo", "--lan", "--no-open", "--lang", "en"])
    assert "--business" in str(e.value.code)


def test_cli_refuses_without_certificate():
    with pytest.raises(SystemExit) as e:
        cli.main(["web", "--demo", "--lan", "--business", "--no-open", "--lang", "en"])
    assert "--tls-cert" in str(e.value.code)


def test_home_mode_cookie_not_marked_secure():
    assert web.Dashboard(lambda: demo_result("en", seed=1), None, None).secure is False
