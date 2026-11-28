"""SIEM formats, the syslog channel, the audit report (PDF/CSV) and the export/audit commands."""

import csv
import io
import json
import os
import re
import socket
import sys
import threading
import time

import pytest

from whosonmywifi import alerts, auditreport, cli, config, siem
from whosonmywifi.demo import demo_db, demo_result
from whosonmywifi.history import Event, History
from whosonmywifi.i18n import T

EV = {"ts": 1_700_000_000.5, "site": "Head office", "kind": "new", "mac": "02:00:5e:10:00:0a", "ip": "192.168.88.66",
      "name": "Ayu's phone", "detail": ""}  # fmt: skip
NASTY = {**EV, "name": 'x] [evil="1"|a=b\\c\nCEF:0|fake', "site": "HQ|x=y", "detail": "\x1b[31mred\x07"}


def test_json_line_is_valid_and_clean():
    d = json.loads(siem.to_json(NASTY, demo=True))
    assert d["event"] == "new" and d["demo"] is True and d["time"] == "2023-11-14T22:13:20.500Z"
    assert "\n" not in d["name"] and "\x1b" not in d["detail"] and "\x07" not in d["detail"]


def test_cef_escapes_header_and_extension():
    line = siem.to_cef(NASTY)
    assert line.startswith("CEF:0|WhosOnMyWiFi|whos-on-my-wifi|")
    parts = line.split("|", 7)  # a CEF reader splits the header on the first 7 unescaped pipes
    assert parts[:7] == ["CEF:0", "WhosOnMyWiFi", "whos-on-my-wifi", parts[3], "new", "New device", "6"]
    ext = parts[7]
    assert ext.startswith("rt=")
    assert "cs1=HQ|x\\=y" in ext  # pipes are fine in extensions, = is escaped
    assert 'shost=x] [evil\\="1"|a\\=b\\\\c CEF:0|fake' in ext
    assert "\n" not in line and "smac=02:00:5e:10:00:0a" in ext and "rt=1700000000500" in ext


def test_rfc5424_structured_data_escaped():
    line = siem.to_syslog(NASTY, host="probe")
    assert line.startswith("<132>1 2023-11-14T22:13:20.500Z probe whosonmywifi - new [wifiwho@32473 ")
    assert 'name="x\\] [evil=\\"1\\"|a=b\\\\c CEF:0|fake"' in line
    assert line.endswith("] New device")
    # every ] inside the SD block is escaped, so the block ends exactly once before the message
    sd = line[line.index("[") :]
    assert len(re.findall(r"(?<!\\)\]", sd)) == 1


def test_syslog_wrapping_cef_and_json_and_severity():
    assert siem.to_syslog({**EV, "kind": "online"}, "cef", host="h").startswith("<134>1 ")
    assert " - CEF:0|" in siem.to_syslog(EV, "cef", host="h")
    assert siem.to_syslog(EV, "json", host="h").startswith("<132>1 2023-11-14T22:13:20.500Z h whosonmywifi - new - {")
    with pytest.raises(ValueError):
        siem.to_syslog(EV, "xml")


def test_export_lines_oldest_first():
    lines = siem.export_lines([{**EV, "ts": 3}, {**EV, "ts": 1}], "json")
    assert [json.loads(x)["time"] for x in lines] == sorted(json.loads(x)["time"] for x in lines)


class Collector:
    def __init__(self, kind: str):
        self.kind, self.got = kind, []
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM if kind == "udp" else socket.SOCK_STREAM)
        self.sock.bind(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        if kind == "tcp":
            self.sock.listen(1)
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        self.sock.settimeout(3)
        try:
            if self.kind == "udp":
                for _ in range(2):
                    self.got.append(self.sock.recv(65535))
            else:
                conn, _ = self.sock.accept()
                buf = b""
                while chunk := conn.recv(65535):
                    buf += chunk
                self.got.append(buf)
        except OSError:
            pass


def _wait(c, n):
    for _ in range(100):
        if len(c.got) >= n:
            return
        time.sleep(0.02)


def test_syslog_udp_and_tcp_to_a_local_collector():
    payload = {"site": "HQ", "demo": False, "events": [EV, {**EV, "kind": "offline"}]}
    udp = Collector("udp")
    siem.Syslog("127.0.0.1", udp.port, "udp").send("s", "t", payload)
    _wait(udp, 2)
    assert len(udp.got) == 2 and udp.got[0].startswith(b"<132>1 ")
    tcp = Collector("tcp")
    siem.Syslog("127.0.0.1", tcp.port, "tcp", "cef").send("s", "t", payload)
    _wait(tcp, 1)
    data = tcp.got[0]
    first_len, rest = data.split(b" ", 1)
    assert int(first_len) == len(rest[: int(first_len)]) and b"CEF:0|" in rest  # RFC 6587 octet counting


def test_syslog_test_message_and_udp_cut():
    udp = Collector("udp")
    ch = siem.Syslog("127.0.0.1", udp.port, "udp")
    ch.send("s", "t", {"test": True, "site": "HQ"})
    _wait(udp, 1)
    assert b' test [wifiwho@32473 site="HQ"] Test message' in udp.got[0]
    big = ch.frames({"events": [{**EV, "detail": "é" * 3000}]})
    assert len(big[0]) <= siem.UDP_MAX
    big[0].decode("utf-8")  # never cut in the middle of a character


def test_plain_syslog_refused_to_public_address():
    ch = siem.Syslog("203.0.113.7", 514, "udp")
    with pytest.raises(alerts.AlertError, match="private"):
        ch.send("s", "t", {"events": [EV]})
    assert siem.Syslog("203.0.113.7", 6514, "tls").ctx.minimum_version.name == "TLSv1_2"


def test_plain_syslog_connects_to_the_address_it_checked(monkeypatch):
    """A name is resolved once: the checked address is the one used, so it can't change in between."""
    calls = []
    real = socket.getaddrinfo

    def flip(host, *a, **k):
        calls.append(host)
        return real("127.0.0.1" if len(calls) == 1 else "203.0.113.7", *a, **k)

    monkeypatch.setattr(siem.socket, "getaddrinfo", flip)
    udp = Collector("udp")
    siem.Syslog("logs.lan", udp.port, "udp").send("s", "t", {"events": [EV]})
    _wait(udp, 1)
    assert len(calls) == 1 and udp.got


def test_syslog_config(tmp_path):
    cfg = config.parse("[syslog]\nhost = 192.168.1.5\nprotocol = tls\nformat = cef\n")
    assert (cfg.syslog.port, cfg.syslog.protocol, cfg.syslog.format) == (6514, "tls", "cef")
    assert config.parse("[syslog]\nhost = 192.168.1.5\n").syslog.port == 514
    for bad in ("protocol = smoke", "format = xml", "port = 99999"):
        with pytest.raises(config.ConfigError):
            config.parse(f"[syslog]\nhost = h\n{bad}\n")
    chans, problems = alerts.channels_from_config(cfg, env={})
    assert [c.name for c in chans] == ["syslog"] and not problems
    assert "[syslog]" in config.SAMPLE


# audit report ------------------------------------------------------------------------------------------------------
def test_collect_counts_only_what_was_recorded():
    hist = demo_db("en", hours=24, preset="office")
    data = auditreport.collect(hist, time.time() - 30 * 86400)
    assert data["scans"] == hist.db.execute("SELECT COUNT(*) FROM scans").fetchone()[0]
    assert len(data["sites"]) == 3 and data["demo"] is True
    assert len(data["devices"]) == hist.db.execute("SELECT COUNT(*) FROM devices").fetchone()[0]
    one = auditreport.collect(hist, time.time() - 30 * 86400, site=data["sites"][0])
    assert set(d["site"] for d in one["devices"]) == {data["sites"][0]}


def _hist_with(name: str) -> History:
    hist = History(":memory:")
    res = demo_result("en", with_bandwidth=False)
    res.demo = False
    res.devices[0].hostname = name
    res.devices[0].label = name
    hist.record_scan("HQ", res)
    hist.add_event(Event("new", res.devices[0].mac, res.devices[0].ip, name, "", time.time(), "HQ"))
    return hist


def test_csv_blocks_spreadsheet_formulas():
    data = auditreport.collect(_hist_with('=HYPERLINK("http://x","y")'), 0)
    for what in ("devices", "events"):
        rows = list(csv.reader(io.StringIO(auditreport.to_csv(data, what))))
        cells = [c for r in rows[1:] for c in r]
        assert not any(c[:1] in ("=", "+", "@") for c in cells), what
        assert any(c.startswith("'=HYPERLINK") for c in cells)
    assert auditreport.cell("-1") == "'-1" and auditreport.cell(5) == "5"


def _check_pdf(pdf: bytes) -> None:
    assert pdf.startswith(b"%PDF-1.4") and pdf.rstrip().endswith(b"%%EOF")
    for word in (b"/JavaScript", b"/JS", b"/URI", b"/Launch", b"/OpenAction", b"/EmbeddedFile"):
        assert word not in pdf
    xref = int(pdf[pdf.rindex(b"startxref") + 9 :].split()[0])
    assert pdf[xref:].startswith(b"xref")
    lines = pdf[xref:].split(b"\n")
    count = int(lines[1].split()[1])
    for i, entry in enumerate(lines[3 : 2 + count], 1):
        off = int(entry.split()[0])
        assert pdf[off:].startswith(b"%d 0 obj" % i)


def test_pdf_is_well_formed_and_has_no_active_content():
    hist = demo_db("en", hours=24, preset="office")
    data = auditreport.collect(hist, time.time() - 86400 * 30)
    pdf = auditreport.to_pdf(
        data, T("id"), {"authorized": True, "authorized_by": "IT (tiket OPS-1)", "network": "192.168.88.0/24"}
    )
    _check_pdf(pdf)


def test_pdf_escapes_text_and_breaks_pages():
    hist = _hist_with("a) Tj (evil")
    for i in range(80):
        hist.db.execute(
            "INSERT INTO devices VALUES (?,?,?,?,?,?,?,?,?)",
            ("HQ", f"02:00:5e:00:00:{i:02x}", time.time(), time.time(), f"192.168.1.{i}", f"dev{i}", "", "phone", 1),
        )
    data = auditreport.collect(hist, 0)
    pdf = auditreport.to_pdf(data, T("en"))
    _check_pdf(pdf)
    assert pdf.count(b"/Type /Page ") >= 2


def test_cli_export_and_audit(tmp_path, capsys):
    assert cli.main(["export", "--demo", "--format", "cef"]) == 0
    assert capsys.readouterr().out.startswith("CEF:0|")
    assert cli.main(["export", "--demo", "--format", "syslog"]) == 0
    assert "[wifiwho@32473" in capsys.readouterr().out
    out = tmp_path / "events.csv"
    assert cli.main(["export", "--demo", "--format", "csv", "--what", "devices", "-o", str(out)]) == 0
    assert out.read_text(encoding="utf-8").startswith("site,mac,ip")
    if sys.platform != "win32":
        assert oct(os.stat(out).st_mode & 0o777) == "0o600"
        os.chmod(out, 0o644)
        assert cli.main(["export", "--demo", "--format", "json", "-o", str(out)]) == 0
        assert oct(os.stat(out).st_mode & 0o777) == "0o600"  # an existing file is narrowed too
    pdf = tmp_path / "audit.pdf"
    assert cli.main(["audit", "--demo", "--lang", "id", "-o", str(pdf)]) == 0
    _check_pdf(pdf.read_bytes())
    assert cli.main(["audit", "--demo", "--format", "csv", "-o", str(tmp_path / "a.csv")]) == 0


def test_cli_without_history(capsys):
    assert cli.main(["export", "--lang", "en"]) == 1
    assert cli.main(["audit", "--lang", "en"]) == 1
    assert "No history yet" in capsys.readouterr().err


def test_monitor_sample(capsys):
    assert cli.main(["monitor", "--sample"]) == 0
    assert capsys.readouterr().out == config.SAMPLE
