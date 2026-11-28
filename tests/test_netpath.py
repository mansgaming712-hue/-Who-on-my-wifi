"""Path to the internet: parsers for the three system tools, hop kinds, and trace() without a real network."""

from __future__ import annotations

import subprocess

from whosonmywifi import discover, netpath

TRACEROUTE = """traceroute to example.com (192.0.2.80), 4 hops max, 60 byte packets
 1  192.168.88.1  0.512 ms
 2  192.168.1.1  1.904 ms
 3  *
 4  100.72.0.1  9.377 ms
"""

TRACEPATH = """ 1?: [LOCALHOST]                      pmtu 1500
 1:  192.168.88.1                                          0.420ms
 1:  192.168.88.1                                          0.388ms
 2:  192.168.1.1                                           1.910ms
 3:  no reply
 4:  203.0.113.9                                           9.402ms
     Too many hops: pmtu 1500
"""

TRACERT = """
Tracing route to example.com [192.0.2.80]
over a maximum of 4 hops:

  1    <1 ms    <1 ms    <1 ms  192.168.88.1
  2     2 ms     1 ms     3 ms  192.168.1.1
  3     *        *        *     Request timed out.
  4    10 ms     9 ms    11 ms  203.0.113.9

Trace complete.
"""


def test_traceroute():
    hops = netpath.parse_traceroute(TRACEROUTE)
    assert [h.n for h in hops] == [1, 2, 3, 4]
    assert hops[0].ip == "192.168.88.1" and hops[0].rtt_ms == 0.51
    assert hops[2].ip == "" and hops[2].rtt_ms is None


def test_tracepath_first_answer_counts_and_localhost_skipped():
    hops = netpath.parse_tracepath(TRACEPATH)
    assert [(h.n, h.ip) for h in hops] == [(1, "192.168.88.1"), (2, "192.168.1.1"), (3, ""), (4, "203.0.113.9")]
    assert hops[0].rtt_ms == 0.42


def test_tracert_lowest_time_and_under_one_ms():
    hops = netpath.parse_tracert(TRACERT)
    assert [h.n for h in hops] == [1, 2, 3, 4]
    assert hops[0].rtt_ms == 1.0 and hops[1].rtt_ms == 1.0 and hops[3].rtt_ms == 9.0
    assert hops[2].ip == "" and hops[2].rtt_ms is None


def test_garbage_and_too_many_hops():
    assert netpath.parse_traceroute("") == []
    assert netpath.parse_traceroute(" 1  999.1.1.1  1 ms\n") == [netpath.Hop(1, "", None)]
    many = "\n".join(f" {n}  10.0.0.{n}  1 ms" for n in range(1, 30))
    assert len(netpath.parse_traceroute(many)) == netpath.MAX_HOPS


def test_hop_kind():
    assert netpath.hop_kind("192.168.88.1", "192.168.88.1") == "router"
    assert netpath.hop_kind("192.168.1.1", "192.168.88.1") == "lan"
    assert netpath.hop_kind("100.72.0.1") == "cgnat"
    assert netpath.hop_kind("203.0.113.9") == "isp"
    assert netpath.hop_kind("") == "none" and netpath.hop_kind("nope") == "none"


def test_trace_without_tool(monkeypatch):
    monkeypatch.setattr(netpath, "trace_command", lambda: None)
    res = netpath.trace("192.168.88.1")
    assert res.error == "path_no_tool" and res.hops == []


def test_trace_with_fake_tool(monkeypatch):
    seen = {}

    def fake_run(cmd, **kw):
        seen["cmd"], seen["kw"] = cmd, kw
        return subprocess.CompletedProcess(cmd, 0, stdout=TRACEROUTE, stderr="")

    monkeypatch.setattr(netpath, "trace_command", lambda: (["traceroute", "example.com"], "traceroute"))
    monkeypatch.setattr(netpath.subprocess, "run", fake_run)
    d = netpath.trace("192.168.88.1").to_dict()
    assert seen["kw"]["timeout"] and "shell" not in seen["kw"]
    assert [h["kind"] for h in d["hops"]] == ["router", "lan", "none", "cgnat"]
    assert d["tool"] == "traceroute" and d["error"] == "" and d["max"] == netpath.MAX_HOPS


def test_trace_failure_and_timeout(monkeypatch):
    monkeypatch.setattr(netpath, "trace_command", lambda: (["traceroute"], "traceroute"))

    def boom(cmd, **kw):
        raise OSError("gone")

    monkeypatch.setattr(netpath.subprocess, "run", boom)
    assert netpath.trace().error == "path_failed"

    def slow(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd, 1, output=b" 1  192.168.88.1  0.5 ms\n")

    monkeypatch.setattr(netpath.subprocess, "run", slow)
    res = netpath.trace("192.168.88.1")
    assert res.error == "" and res.hops[0].kind == "router"


def test_ping_rtt_parser():
    assert discover.parse_ping_rtt("64 bytes from 192.168.1.1: icmp_seq=1 ttl=64 time=2.43 ms") == 2.43
    assert discover.parse_ping_rtt("Reply from 192.168.1.1: bytes=32 time<1ms TTL=64") == 1.0
    assert discover.parse_ping_rtt("Antwort von 192.168.1.1: Bytes=32 Zeit=3ms TTL=64") in (3.0, None)
    assert discover.parse_ping_rtt("64 bytes: time=1,5 ms") == 1.5
    assert discover.parse_ping_rtt("Request timed out.") is None
    assert discover.parse_ping_rtt("") is None
