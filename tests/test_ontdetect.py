"""Which box is the router / modem / ONT: read-only, from what it shows without signing in."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from whosonmywifi import cli, ontdetect, web
from whosonmywifi.demo import demo_result
from whosonmywifi.ontdetect import identify, page_facts

# Sample pages are written for these tests; they are shaped like common ISP login pages, not copied from one.


@pytest.mark.parametrize(
    ("server", "html", "vendor", "name", "upnp", "want"),
    [
        ("Mini web server 1.0 ZTE corp 2005.", "<html><title>F609</title>", "", "", "", ("ZTE", "F609", "high")),
        (
            "",
            "<title>HG8245H5</title>Software Version: V5R019C10S125",
            "Huawei Technologies",
            "",
            "",
            ("Huawei", "HG8245H5", "high"),
        ),
        ("", "<title>HG6243C</title>", "", "", "", ("FiberHome", "HG6243C", "medium")),
        ("", "<title>Login</title>", "", "", "ZTE ZXHN F670L", ("ZTE", "F670L", "medium")),
        ("", "", "Routerboard.com", "MikroTik-hAP", "", ("MikroTik", "hAP", "medium")),
        ("", "<title>Archer</title>", "TP-LINK TECHNOLOGIES CO.,LTD.", "", "", ("TP-Link", "", "low")),
    ],
)
def test_identify(server, html, vendor, name, upnp, want):
    got = identify(page_facts(server, html), vendor=vendor, name=name, upnp=upnp)
    assert (got.brand, got.model, got.confidence) == want
    assert got.detected and got.sources


def test_firmware_only_with_a_known_brand():
    got = identify(page_facts("", "<title>HG8245H5</title><td>Software Version</td><td>V5R019C10S125</td>"))
    assert got.firmware == "V5R019C10S125" and got.sources[-1] == "http_page"
    assert identify(page_facts("", "<title>Login</title>Firmware Version: 1.2.3")).firmware == ""


@pytest.mark.parametrize(
    ("server", "html", "vendor"),
    [("lighttpd", "<title>Login</title>", ""), ("", "", ""), ("", "<title>Welcome</title>", "Zhone"), ("nginx", "", "Espressif")],
)
def test_not_detected_says_so(server, html, vendor):
    got = identify(page_facts(server, html), vendor=vendor)
    assert got.to_dict() == {"brand": "", "model": "", "firmware": "", "confidence": "", "sources": [], "detected": False}


def test_page_text_is_cleaned():
    f = page_facts("x\x1b[31m", "<title>ZTE <b>F609</b>‮&lt;</title>")
    assert "\x1b" not in f["server"] and "‮" not in f["title"] and f["title"].startswith("ZTE F609")


@pytest.mark.parametrize("ip", ["203.0.113.9", "198.51.100.1", "127.0.0.1", "100.64.0.1", "fe80::1", "", "x"])
def test_only_private_addresses_are_contacted(ip, monkeypatch):
    monkeypatch.setattr(ontdetect.http.client, "HTTPConnection", lambda *a, **k: pytest.fail("contacted " + ip))
    assert not ontdetect.detect(ip).detected


# a fake box on 127.0.0.1 ---------------------------------------------------------------------------------------------


@pytest.fixture
def box(monkeypatch):
    seen = []
    pages = {}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            seen.append((self.command, self.path, dict(self.headers)))
            code, headers, body = pages.get(self.path, (404, {}, b""))
            self.send_response(code)
            for k, v in headers.items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def version_string(self):
            return "Mini web server 1.0 ZTE corp 2005."

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    monkeypatch.setattr(ontdetect, "HTTP_PORT", httpd.server_address[1])
    monkeypatch.setattr(ontdetect, "is_private", lambda ip: ip == "127.0.0.1")  # the test can't own a LAN address
    yield pages, seen
    httpd.shutdown()
    httpd.server_close()


def test_reads_one_page_without_credentials(box):
    pages, seen = box
    pages["/"] = (302, {"Location": "/login.html"}, b"")
    pages["/login.html"] = (200, {}, b"<title>F670L</title>Software Version: V9.0.11P1N12")
    got = ontdetect.detect("127.0.0.1")
    assert (got.brand, got.model, got.firmware) == ("ZTE", "F670L", "V9.0.11P1N12")
    assert [(m, p) for m, p, _ in seen] == [("GET", "/"), ("GET", "/login.html")]
    for _, _, headers in seen:
        assert not {"Authorization", "Cookie"} & set(headers)


@pytest.mark.parametrize("loc", ["http://192.0.2.1/", "https://127.0.0.1/", "//192.0.2.1/x", "http://127.0.0.1:1/"])
def test_redirects_off_the_box_are_not_followed(box, loc):
    pages, seen = box
    pages["/"] = (302, {"Location": loc}, b"")
    server, html = ontdetect.fetch_page("127.0.0.1")
    assert html == "" and len(seen) == 1


def test_redirect_loops_stop(box):
    pages, seen = box
    pages["/"] = (302, {"Location": "/"}, b"")
    assert ontdetect.fetch_page("127.0.0.1")[1] == "" and len(seen) == ontdetect.MAX_REDIRECTS + 1


def test_page_is_capped(box):
    pages, seen = box
    pages["/"] = (200, {}, b"<title>F609</title>" + b"x" * 200_000)
    assert len(ontdetect.fetch_page("127.0.0.1")[1]) == ontdetect.MAX_PAGE


def test_nothing_listening(monkeypatch):
    monkeypatch.setattr(ontdetect, "HTTP_PORT", 1)
    monkeypatch.setattr(ontdetect, "is_private", lambda ip: True)
    assert ontdetect.fetch_page("127.0.0.1", timeout=1) == ("", "")


# wiring --------------------------------------------------------------------------------------------------------------


def test_dashboard_trace_labels_router_and_ont_hops():
    calls = []
    dash = web.Dashboard(
        lambda: demo_result("en", seed=1),
        None,
        None,
        interval=0,
        path_fn=cli._path_demo,
        identify_fn=lambda ip, dev: calls.append((ip, dev.hostname if dev else None)) or {"detected": ip.endswith(".1")},
    )
    dash.result = demo_result("en", seed=1)
    assert dash.trace()
    for _ in range(100):
        if dash.path:
            break
        threading.Event().wait(0.05)
    hops = dash.path["hops"]
    assert [h.get("device") for h in hops] == [{"detected": True}, {"detected": True}, None, None]
    assert calls[0][0] == "192.168.88.1" and calls[0][1] and calls[1] == ("192.168.1.1", None)


def test_cli_path_shows_what_each_box_is(capsys):
    assert cli.main(["--lang", "en", "path", "--demo"]) == 0
    out = capsys.readouterr().out
    assert "ZTE F670L" in out and "MikroTik hAP" in out
    assert cli.main(["path", "--demo", "--json"]) == 0
    hops = json.loads(capsys.readouterr().out)["hops"]
    assert hops[1]["device"]["model"] == "F670L" and hops[1]["device"]["demo"] is True


def test_only_router_and_the_box_right_after_it():
    hops = [
        {"n": 1, "ip": "192.168.88.1", "kind": "router"},
        {"n": 2, "ip": "192.168.1.1", "kind": "lan"},
        {"n": 3, "ip": "10.0.0.1", "kind": "lan"},  # usually the ISP's own network: left alone
    ]
    assert [h["n"] for h in ontdetect.boxes(hops)] == [1, 2]
    assert ontdetect.boxes([{"n": 1, "ip": "10.1.1.1", "kind": "lan"}]) == []


def test_hostile_pages_stay_fast():
    import time

    start = time.monotonic()
    page_facts("", "firmware" + " " * 60_000 + "x")
    page_facts("", "<title" * 9_000)
    page_facts("", "<title>" + "a" * 60_000)
    assert time.monotonic() - start < 2


def test_slow_box_is_cut_off(monkeypatch):
    import socket
    import time

    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)

    def drip():
        conn, _ = srv.accept()
        try:
            conn.sendall(b"HTTP/1.0 200 OK\r\n\r\n")
            for _ in range(100):
                conn.sendall(b"<")
                time.sleep(0.2)
        except OSError:
            pass
        finally:
            conn.close()

    threading.Thread(target=drip, daemon=True).start()
    monkeypatch.setattr(ontdetect, "HTTP_PORT", srv.getsockname()[1])
    monkeypatch.setattr(ontdetect, "is_private", lambda ip: True)
    monkeypatch.setattr(ontdetect, "DEADLINE", 1.0)
    start = time.monotonic()
    ontdetect.fetch_page("127.0.0.1", timeout=5)
    assert time.monotonic() - start < 3
    srv.close()
