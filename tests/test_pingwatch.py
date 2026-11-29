"""Live ping (pingwatch): statistics, the TCP-connect prober with fake sockets, rounds, and the /api/ping endpoint.

Nothing here touches the network: every probe is a fake, and addresses come from the documentation ranges."""

from __future__ import annotations

import json
import socket
import threading
import time
import urllib.error
import urllib.request

import pytest

from whosonmywifi import pingwatch
from whosonmywifi.demo import demo_pingwatch, demo_result
from whosonmywifi.pingwatch import TARGETS, PingWatch, Prober, Target, stats

# statistics ----------------------------------------------------------------------------------------------------------


def test_stats_empty_is_all_unknown():
    s = stats([])
    assert s == {"sent": 0, "lost": 0, "loss_pct": None, "last": None, "min": None, "avg": None, "max": None, "jitter": None}


def test_stats_min_avg_max_jitter_and_loss():
    s = stats([10.0, None, 14.0, 12.0, None])
    assert (s["sent"], s["lost"], s["loss_pct"]) == (5, 2, 40.0)
    assert (s["min"], s["avg"], s["max"]) == (10.0, 12.0, 14.0)
    assert s["jitter"] == 3.0  # |14-10| and |12-14|, lost tries skipped
    assert s["last"] is None


def test_stats_all_lost_shows_no_numbers():
    s = stats([None, None])
    assert s["loss_pct"] == 100.0 and s["min"] is None and s["avg"] is None and s["jitter"] is None


def test_stats_one_answer_has_no_jitter():
    assert stats([7.25])["jitter"] is None and stats([7.25])["avg"] == 7.2


# prober (fake resolver and sockets) ----------------------------------------------------------------------------------


class _Sock:
    closed = False

    def close(self):
        self.closed = True


def _clock(*values):
    it = iter(values)
    return lambda: next(it)


def test_prober_times_only_the_connect_and_closes():
    seen, socks = [], []

    def resolve(host, port, type=0):
        seen.append((host, port, type))
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.0.2.10", port))]

    def connect(addr, timeout):
        assert addr == ("192.0.2.10", 443) and timeout == 2.0
        socks.append(_Sock())
        return socks[-1]

    p = Prober(resolve=resolve, connect=connect, clock=_clock(1.000, 1.0125))
    assert p("one.one.one.one") == 12.5
    assert socks[0].closed and seen == [("one.one.one.one", 443, socket.SOCK_STREAM)]


def test_prober_reuses_lookup_then_looks_up_again_after_a_minute():
    lookups, now = [], [0.0]

    def resolve(host, port, type=0):
        lookups.append(host)
        return [(2, 1, 6, "", ("192.0.2.10", port))]

    p = Prober(resolve=resolve, connect=lambda a, timeout: _Sock(), clock=lambda: 0.0, now=lambda: now[0])
    p("dns.google")
    p("dns.google")
    assert lookups == ["dns.google"]
    now[0] = 61.0
    p("dns.google")
    assert lookups == ["dns.google", "dns.google"]


def test_prober_unresolvable_or_refused_is_lost():
    def bad_resolve(host, port, type=0):
        raise socket.gaierror("no such name")

    assert Prober(resolve=bad_resolve)("nope.invalid") is None

    def refuse(addr, timeout):
        raise ConnectionRefusedError

    p = Prober(resolve=lambda h, port, type=0: [(2, 1, 6, "", ("192.0.2.10", port))], connect=refuse)
    assert p("www.microsoft.com") is None


def test_prober_tries_the_second_address_when_the_first_fails():
    tried = []

    def resolve(host, port, type=0):
        return [(10, 1, 6, "", ("2001:db8::1", port, 0, 0)), (2, 1, 6, "", ("192.0.2.10", port))]

    def connect(addr, timeout):
        tried.append(addr)
        if addr[0] == "2001:db8::1":
            raise OSError("no route")
        return _Sock()

    p = Prober(resolve=resolve, connect=connect, clock=_clock(0.0, 0.0, 0.004))
    assert p("github.com") == 4.0
    assert tried == [("2001:db8::1", 443), ("192.0.2.10", 443)]


# rounds --------------------------------------------------------------------------------------------------------------

_T = (Target("a", "A", "a.example", "main", "A"), Target("b", "B", "b.example", "more", "B"))


def test_tick_probes_only_the_asked_groups_and_respects_the_gap():
    now, hits = [100.0], []
    w = PingWatch(probe=lambda h: hits.append(h) or 5.0, targets=_T, clock=lambda: now[0])
    assert w.tick(("main",)) is True
    assert hits == ["a.example"]
    assert w.tick(("main", "more")) is False  # under a second later: nothing sent
    now[0] += 1.0
    assert w.tick(("main", "more")) is True
    assert sorted(hits) == ["a.example", "a.example", "b.example"]
    snap = w.snapshot()
    a, b = snap["targets"]
    assert a["series"] == [5.0, 5.0] and b["series"] == [5.0] and snap["method"] == "tcp" and snap["port"] == 443


def test_tick_counts_errors_and_bad_values_as_lost():
    now = [0.0]
    vals = iter([RuntimeError("x"), -1.0, "12", 3.0])

    def probe(host):
        v = next(vals)
        if isinstance(v, Exception):
            raise v
        return v

    w = PingWatch(probe=probe, targets=_T[:1], clock=lambda: now[0])
    for _ in range(4):
        w.tick()
        now[0] += 1
    assert list(w.series["a"]) == [None, None, None, 3.0]


def test_a_stuck_probe_is_lost_and_not_stacked_up():
    release, calls = threading.Event(), []

    def slow(host):
        calls.append(host)
        release.wait(5)
        return 1.0

    now = [0.0]
    w = PingWatch(probe=slow, targets=_T[:1], timeout=0.05, clock=lambda: now[0])
    w.tick()
    now[0] += 1
    w.tick()
    assert calls == ["a.example"]  # the second round didn't start another one behind the stuck one
    assert list(w.series["a"]) == [None, None]
    release.set()


def test_window_keeps_the_last_samples_only():
    w = PingWatch(probe=lambda h: 1.0, targets=_T[:1], window=3)
    for v in (1.0, 2.0, 3.0, 4.0):
        w.record("a", v)
    assert list(w.series["a"]) == [2.0, 3.0, 4.0]


def test_fixed_list_has_hostnames_only_no_addresses():
    """No IP addresses in the target list, and nothing that takes a host from outside."""
    import ipaddress

    keys = [t.key for t in TARGETS]
    assert len(set(keys)) == len(keys) and {"cloudflare", "google", "microsoft"} <= set(keys)
    for t in TARGETS:
        with pytest.raises(ValueError):
            ipaddress.ip_address(t.host)
        assert t.group in pingwatch.GROUPS and 1 <= len(t.mark) <= 3
    assert [t.key for t in TARGETS if t.group == "main"] == ["cloudflare", "google", "microsoft"]


def test_demo_pingwatch_is_prefilled_marked_and_offline(monkeypatch):
    def no_network(*a, **k):
        raise AssertionError("demo must not touch the network")

    monkeypatch.setattr(socket, "create_connection", no_network)
    monkeypatch.setattr(socket, "getaddrinfo", no_network)
    w = demo_pingwatch()
    w.tick(("main", "more"))
    snap = w.snapshot()
    assert snap["demo"] is True
    assert all(r["sent"] == 57 and r["avg"] is not None for r in snap["targets"])


# endpoint ------------------------------------------------------------------------------------------------------------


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

    made = []

    def make(ping):
        dash = Dashboard(lambda: demo_result("en", seed=1), None, None, interval=0, ping=ping)
        httpd, url = serve(dash, port=0, open_browser=False)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        made.append(httpd)
        return dash, url

    yield make
    for h in made:
        h.shutdown()


def test_ping_endpoint(served):
    hits = []
    watch = PingWatch(probe=lambda h: hits.append(h) or 9.5, targets=_T)
    dash, url = served(watch)
    assert _req(url + "api/ping", "POST", {})[0] == 403  # no token
    code, body = _req(url + "api/ping", "POST", {"more": False}, dash.token)
    assert code == 200 and body["ok"] and hits == ["a.example"]
    assert body["targets"][0]["last"] == 9.5 and body["targets"][1]["sent"] == 0
    assert _req(url + "api/ping", "POST", {"more": "yes"}, dash.token)[0] == 400
    code, body = _req(url + "api/ping", "POST", {"more": True}, dash.token)
    assert code == 200 and hits == ["a.example"]  # same second: numbers sent back, nothing probed
    time.sleep(1.05)
    _req(url + "api/ping", "POST", {"more": True}, dash.token)
    assert sorted(hits) == ["a.example", "a.example", "b.example"]
    st = _req(url + "api/state")[1]
    assert st["can_ping"] is True and st["ping_more"] == 1


def test_ping_endpoint_off_without_a_watch(served):
    dash, url = served(None)
    assert _req(url + "api/ping", "POST", {}, dash.token)[0] == 404
    assert _req(url + "api/state")[1]["can_ping"] is False
