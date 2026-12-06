"""Topology: LLDP management addresses, the [snmp] config, the crawl, the graph, and the dashboard endpoints."""

from __future__ import annotations

import http.client
import ipaddress
import json
import threading
import time
from types import SimpleNamespace

import pytest

from whosonmywifi import cli, snmp, topology
from whosonmywifi import config as cfgmod
from whosonmywifi.auth import UserStore
from whosonmywifi.demo import demo_result, demo_topology
from whosonmywifi.store import Store

PW = "correct horse battery staple"
NETS = [ipaddress.IPv4Network("192.168.88.0/24")]


# snmp ------------------------------------------------------------------------------------------------------------
def test_lldp_mgmt_reads_ipv4_from_the_index_only():
    root = snmp.LLDP_REM_MAN_ADDR_IF
    rows = [
        (root + ".0.8.1.1.4.192.168.88.3", 2),
        (root + ".0.8.1.1.4.10.0.0.9", 2),  # second address for the same neighbour: the first one wins
        (root + ".0.9.1.2.16." + ".".join(["0"] * 16), 2),  # IPv6: ignored
        (root + ".0.10.1.1.4.300.1.1.1", 2),  # not a byte: ignored
        (root + ".0.11.1.1.4.1.2", 2),  # too short: ignored
        ("1.3.6.1.2.1.1.5.0", b"x"),  # another table: ignored
    ]
    assert snmp.lldp_mgmt(rows) == {(0, 8, 1): "192.168.88.3"}


def test_lldp_neighbour_gets_mgmt_only_when_sent():
    loc = [(snmp.LLDP_LOC_PORT_ID + ".8", b"ge8"), (snmp.LLDP_LOC_PORT_ID + ".9", b"ge9")]
    names = [(snmp.LLDP_REM_SYS_NAME + ".0.8.1", b"SW-2"), (snmp.LLDP_REM_SYS_NAME + ".0.9.1", b"AP")]
    man = [(snmp.LLDP_REM_MAN_ADDR_IF + ".0.8.1.1.4.192.168.88.3", 2)]
    out = snmp.lldp(names, [], [], [], [], loc, man)
    by_port = {n["local_port"]: n for n in out}
    assert by_port["ge8"]["mgmt"] == "192.168.88.3"
    assert "mgmt" not in by_port["ge9"]


# config ----------------------------------------------------------------------------------------------------------
def _cfg(tmp_path, body: str) -> cfgmod.MonitorConfig:
    p = tmp_path / "monitor.ini"
    p.write_text(body, encoding="utf-8")
    return cfgmod.load(p)


def test_snmp_section_defaults(tmp_path):
    cfg = _cfg(tmp_path, "[site]\nname = x\n")
    assert cfg.snmp.switches == [] and cfg.snmp.follow_lldp is True and cfg.snmp.max_switches == 16


def test_snmp_section_parses_and_dedups(tmp_path):
    cfg = _cfg(tmp_path, "[snmp]\nswitches = 192.168.88.2, 192.168.88.3 ,192.168.88.2\nfollow_lldp = no\nmax_switches = 4\n")
    assert cfg.snmp.switches == ["192.168.88.2", "192.168.88.3"]
    assert cfg.snmp.follow_lldp is False
    assert cfg.snmp.max_switches == 4
    with pytest.raises(cfgmod.ConfigError, match="max_switches"):
        _cfg(tmp_path, "[snmp]\nmax_switches = 99\n")


@pytest.mark.parametrize("host", ["8.8.8.8", "switch.example.com", "192.168.88.300", "127.0.0.1"])
def test_snmp_switches_must_be_private_ipv4(tmp_path, host):
    with pytest.raises(cfgmod.ConfigError, match=r"\[snmp\] switches"):
        _cfg(tmp_path, f"[snmp]\nswitches = {host}\n")


def test_sample_config_has_snmp_section_without_secrets():
    assert "[snmp]" in cfgmod.SAMPLE and "WHOSONMYWIFI_SNMP_COMMUNITY" in cfgmod.SAMPLE
    assert "community =" not in cfgmod.SAMPLE


# crawl -----------------------------------------------------------------------------------------------------------
def _fake_network(switches: dict[str, dict]):
    reads: list[str] = []

    def read(host: str) -> dict:
        reads.append(host)
        sw = switches.get(host)
        if sw is None:
            raise snmp.SnmpError("no answer from " + host)
        if sw == "timeout":
            raise OSError("timed out")
        if sw == "boom":
            raise snmp.SnmpError("bad packet")
        return {"host": host, "name": "n" + host, "neighbours": sw.get("neighbours", []), "ports": []}

    return read, reads


def nb(mgmt: str, name: str = "") -> dict:
    return {"local_port": "p", "name": name, "port": "q", "chassis": "", "mgmt": mgmt}


def test_crawl_follows_lldp_inside_allowed_networks_only():
    net = {
        "192.168.88.2": {"neighbours": [nb("192.168.88.3"), nb("10.9.9.9"), nb("8.8.8.8"), nb("")]},
        "192.168.88.3": {"neighbours": [nb("192.168.88.2"), nb("192.168.88.4")]},
        "192.168.88.4": {"neighbours": []},
    }
    read, reads = _fake_network(net)
    out = topology.crawl(["192.168.88.2"], read, NETS)
    assert reads == ["192.168.88.2", "192.168.88.3", "192.168.88.4"]  # 10.9.9.9 is outside, 8.8.8.8 is public
    assert all(s["ok"] for s in out)


def test_crawl_does_not_follow_when_off_and_respects_the_cap():
    net = {"192.168.88.2": {"neighbours": [nb("192.168.88.3")]}, "192.168.88.3": {"neighbours": [nb("192.168.88.4")]}}
    read, reads = _fake_network(net)
    topology.crawl(["192.168.88.2"], read, NETS, follow=False)
    assert reads == ["192.168.88.2"]
    read, reads = _fake_network(net)
    topology.crawl(["192.168.88.2"], read, NETS, max_switches=2)
    assert reads == ["192.168.88.2", "192.168.88.3"]


def test_crawl_records_why_a_switch_failed_and_skips_bad_seeds():
    net = {"192.168.88.3": "timeout", "192.168.88.4": "boom"}
    read, reads = _fake_network(net)
    out = topology.crawl(["8.8.8.8", "nonsense", "192.168.88.2", "192.168.88.3", "192.168.88.4", "192.168.88.2"], read, NETS)
    assert reads == ["192.168.88.2", "192.168.88.3", "192.168.88.4"]
    assert [(s["host"], s["ok"], s.get("error")) for s in out] == [
        ("192.168.88.2", False, "noanswer"),
        ("192.168.88.3", False, "timeout"),
        ("192.168.88.4", False, "error"),
    ]


def test_crawl_stops_reading_past_the_deadline():
    now = [0.0]

    def read(host: str) -> dict:
        now[0] += 60
        return {"host": host, "neighbours": [], "ports": []}

    out = topology.crawl(["192.168.88.2", "192.168.88.3", "192.168.88.4"], read, NETS, deadline=90, clock=lambda: now[0])
    assert [s["ok"] for s in out] == [True, True, False]
    assert out[2]["error"] == "timeout"


def test_allowed_networks_are_private_and_unique():
    nets = topology.allowed_networks("192.168.88.0/24", "192.168.88.0/24", ["192.168.88.2", "10.1.2.3"])
    assert [str(n) for n in nets] == ["192.168.88.0/24", "10.1.2.0/24"]
    assert topology.allowed_networks("8.8.8.0/24", "nonsense", []) == []
    assert topology.inside("192.168.88.9", nets) and not topology.inside("172.16.0.1", nets) and not topology.inside("x", nets)


# build -----------------------------------------------------------------------------------------------------------
@pytest.fixture
def demo_graph():
    return topology.build(demo_topology("en"), demo_result("en", seed=1).to_dict(), demo=True)


def _by_id(graph):
    return {n["id"]: n for n in graph["nodes"]}


def _edges(graph):
    return {frozenset((ln["from"], ln["to"])): ln for ln in graph["links"]}


def test_demo_graph_shape(demo_graph):
    nodes, edges = _by_id(demo_graph), _edges(demo_graph)
    assert demo_graph["root"] == "router" and demo_graph["demo"] is True
    assert nodes["router"]["kind"] == "router"
    assert nodes["sw:192.168.88.2"]["label"] == "SW-Lantai-1" and nodes["sw:192.168.88.3"]["status"] == "ok"
    # the switches link to each other by LLDP, and both ends' port names are filled in
    sw_link = edges[frozenset(("sw:192.168.88.2", "sw:192.168.88.3"))]
    assert {sw_link["from_port"], sw_link["to_port"]} == {"Port 20", "ge1"} and sw_link["via"] == "lldp"
    # devices on the second floor hang from the second switch, not the first one's uplink port
    for ip in ("192.168.88.30", "192.168.88.31"):
        dev = next(n for n in demo_graph["nodes"] if n.get("ip") == ip and n["kind"] == "device")
        assert frozenset(("sw:192.168.88.3", dev["id"])) in edges
        assert frozenset(("sw:192.168.88.2", dev["id"])) not in edges
    # every link joins two known nodes, every node is reachable from the root
    assert all(ln["from"] in nodes and ln["to"] in nodes for ln in demo_graph["links"])
    adj: dict[str, set[str]] = {}
    for ln in demo_graph["links"]:
        adj.setdefault(ln["from"], set()).add(ln["to"])
        adj.setdefault(ln["to"], set()).add(ln["from"])
    seen, todo = {"router"}, ["router"]
    while todo:
        for nxt in adj.get(todo.pop(), ()):
            if nxt not in seen:
                seen.add(nxt)
                todo.append(nxt)
    assert seen == set(nodes)
    # a new device in the scan is drawn as warn, never guessed as ok
    assert any(n["status"] == "warn" for n in demo_graph["nodes"] if n["kind"] == "device")


def _scan(devices, gateway="192.168.88.1"):
    return {"gateway": gateway, "devices": devices}


def _dev(i: int, **kw) -> dict:
    return {"mac": f"02:00:00:00:00:{i:02x}", "ip": f"192.168.88.{i}", "hostname": f"h{i}", **kw}


def test_down_switch_and_unread_neighbour_and_unknown_mac():
    router = _dev(1, is_gateway=True)
    sw = {
        "host": "192.168.88.2",
        "ok": True,
        "name": "SW\x1b[31m",
        "neighbours": [
            {"local_port": "ge1", "name": "", "port": "", "chassis": router["mac"], "mgmt": ""},
            {"local_port": "ge5", "name": "AP-x", "port": "eth0", "chassis": "02:aa:00:00:00:01", "mgmt": "192.168.88.40"},
        ],
        "ports": [
            {"port": 1, "name": "ge1", "macs": [router["mac"]]},
            {"port": 3, "name": "ge3", "macs": ["02:00:00:00:00:99"]},  # in the MAC table, not in the scan
        ],
    }
    down = {"host": "192.168.88.3", "ok": False, "error": "timeout"}
    g = topology.build([sw, down], _scan([router]))
    nodes = _by_id(g)
    assert nodes["sw:192.168.88.3"]["status"] == "down"
    assert nodes["sw:192.168.88.2"]["label"] == "SW[31m"  # escape code cleaned
    assert nodes["nb:02:aa:00:00:00:01"]["status"] == "unknown" and nodes["nb:02:aa:00:00:00:01"]["kind"] == "neighbour"
    assert nodes["dev:02:00:00:00:00:99"]["status"] == "unknown"
    assert frozenset(("sw:192.168.88.2", "router")) in _edges(g)
    assert {"host": "192.168.88.3", "name": "", "ok": False, "error": "timeout"} in g["switches"]


def test_many_devices_behind_one_port_become_a_group():
    devs = [_dev(i) for i in range(10, 20)]
    devs[0]["is_new"] = True
    sw = {"host": "192.168.88.2", "ok": True, "name": "s", "neighbours": [],
          "ports": [{"port": 9, "name": "ge9", "macs": [d["mac"] for d in devs] + ["02:00:00:00:00:ee"]}]}  # fmt: skip
    g = topology.build([sw], _scan([_dev(1, is_gateway=True), *devs]))
    groups = [n for n in g["nodes"] if n["kind"] == "group"]
    assert len(groups) == 1 and groups[0]["label"] == "11" and groups[0]["status"] == "warn"
    assert len(groups[0]["detail"]["members"]) == 11
    assert not any(n["kind"] == "device" for n in g["nodes"])


def test_device_sits_on_the_port_with_fewest_macs():
    a, b = _dev(10), _dev(11)
    sw = {"host": "192.168.88.2", "ok": True, "name": "s", "neighbours": [],
          "ports": [{"port": 1, "name": "uplink", "macs": [a["mac"], b["mac"]]}, {"port": 4, "name": "ge4", "macs": [a["mac"]]}]}  # fmt: skip
    g = topology.build([sw], _scan([a, b]))
    links = {(ln["to"], ln["from_port"]) for ln in g["links"]}
    assert ("dev:" + a["mac"], "ge4") in links and ("dev:" + b["mac"], "uplink") in links


def test_no_scan_yet_roots_at_the_first_switch():
    g = topology.build([{"host": "192.168.88.2", "ok": True, "name": "s", "neighbours": [], "ports": []}], None)
    assert g["root"] == "sw:192.168.88.2" and g["demo"] is False


def test_gateway_not_in_scan_is_unknown():
    g = topology.build([], _scan([], gateway="192.168.88.1"))
    assert _by_id(g)["router"]["status"] == "unknown"


# cli source ------------------------------------------------------------------------------------------------------
def _args(demo=False):
    return SimpleNamespace(demo=demo, lang="en")


def test_topology_source_demo():
    fn, note = cli._topology_source(_args(demo=True))
    assert note == "" and fn is not None and len(fn()) == 2


def test_topology_source_reasons(tmp_path, monkeypatch):
    ini = tmp_path / "monitor.ini"
    monkeypatch.setattr(cfgmod, "default_path", lambda: ini)
    monkeypatch.delenv("WHOSONMYWIFI_SNMP_COMMUNITY", raising=False)
    assert cli._topology_source(_args()) == (None, "not_configured")
    ini.write_text("[snmp]\nswitches = 8.8.8.8\n", encoding="utf-8")
    assert cli._topology_source(_args()) == (None, "config_error")
    ini.write_text("[snmp]\nswitches = 192.168.88.2\n", encoding="utf-8")
    assert cli._topology_source(_args()) == (None, "no_community")
    monkeypatch.setenv("WHOSONMYWIFI_SNMP_COMMUNITY", "ro-test")
    calls = []
    monkeypatch.setattr(
        snmp,
        "read_switch",
        lambda host, community: calls.append((host, community)) or {"host": host, "neighbours": [], "ports": []},
    )
    fn, note = cli._topology_source(_args())
    assert note == "" and fn is not None
    out = fn()
    assert calls == [("192.168.88.2", "ro-test")] and out[0]["ok"] is True


# dashboard -------------------------------------------------------------------------------------------------------
def _serve(dash):
    from whosonmywifi.web import serve

    httpd, _ = serve(dash, port=0, open_browser=False)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    for _ in range(100):
        if dash.result:
            break
        time.sleep(0.05)
    return httpd


def call(port, method, path, token=None, cookie=None, body=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    h = {"Host": "127.0.0.1"}
    data = json.dumps(body if body is not None else {}).encode() if method == "POST" else None
    if data is not None:
        h["Content-Type"], h["Content-Length"] = "application/json", str(len(data))
    if token:
        h["X-Token"] = token
    if cookie:
        h["Cookie"] = cookie
    c.request(method, path, body=data, headers=h)
    r = c.getresponse()
    raw, setc = r.read(), r.getheader("Set-Cookie") or ""
    c.close()
    return r.status, (json.loads(raw) if raw[:1] == b"{" else raw), setc


def _wait(dash):
    for _ in range(100):
        if not dash.topo_reading:
            return
        time.sleep(0.02)


def test_dashboard_topology_off_says_why():
    from whosonmywifi.web import Dashboard

    dash = Dashboard(lambda: demo_result("en", seed=1), None, None, interval=0, topology_note="no_community")
    httpd = _serve(dash)
    try:
        port = httpd.server_address[1]
        code, body, _ = call(port, "GET", "/api/topology")
        assert code == 200 and body["available"] is False and body["reason"] == "no_community" and body["graph"] is None
        assert call(port, "POST", "/api/topology", dash.token)[0] == 429
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_dashboard_reads_once_then_waits():
    from whosonmywifi.web import Dashboard

    reads = []
    dash = Dashboard(
        lambda: demo_result("en", seed=1), None, None, interval=0, topology_fn=lambda: reads.append(1) or demo_topology("en")
    )
    httpd = _serve(dash)
    try:
        port = httpd.server_address[1]
        assert call(port, "POST", "/api/topology")[0] == 403  # no page token
        code, body, _ = call(port, "POST", "/api/topology", dash.token)
        assert code == 200 and body["ok"] is True
        _wait(dash)
        assert call(port, "POST", "/api/topology", dash.token)[0] == 429  # under 30 s since the last read
        code, body, _ = call(port, "GET", "/api/topology")
        assert body["available"] and body["error"] == "" and body["at"]
        assert body["graph"]["demo"] is True and len(body["graph"]["nodes"]) == 16
        assert reads == [1]
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_dashboard_read_failure_is_reported_not_guessed():
    from whosonmywifi.web import Dashboard

    def broken():
        raise RuntimeError("x")

    dash = Dashboard(lambda: demo_result("en", seed=1), None, None, interval=0, topology_fn=broken)
    assert dash.read_topology() is True
    _wait(dash)
    out = dash.topology()
    assert out["error"] == "failed" and out["graph"] is None and out["at"] is None


def test_dashboard_topology_needs_login_in_business_mode():
    from whosonmywifi import auth
    from whosonmywifi.web import Dashboard

    us = UserStore()
    us.add("staff", PW, "viewer")
    us.save()
    dash = Dashboard(
        lambda: demo_result("en", seed=1), Store(), None, interval=0, users=UserStore(), topology_fn=lambda: demo_topology("en")
    )
    httpd = _serve(dash)
    try:
        port = httpd.server_address[1]
        assert call(port, "GET", "/api/topology")[0] == 401
        assert call(port, "POST", "/api/topology", dash.token)[0] == 401
        code, _, setc = call(port, "POST", "/api/login", dash.token, body={"user": "staff", "password": PW})
        assert code == 200
        cookie = setc.split(";")[0]
        assert call(port, "GET", "/api/topology", cookie=cookie)[0] == 200
        assert call(port, "POST", "/api/topology", dash.token, cookie=cookie)[0] == 200
        _wait(dash)
        assert "topology_read" in auth.audit_path().read_text(encoding="utf-8")
    finally:
        httpd.shutdown()
        httpd.server_close()
