"""Audit report from the monitor's history: a PDF to hand to a manager or auditor, and CSV for a spreadsheet.

Only what the history recorded: scans, devices seen, events. No number is estimated. The report names devices,
IPs and MACs, so it is for the people who run the network; the shareable Report Card (``report.py``) is the one
without them. CSV cells that a spreadsheet would read as a formula are prefixed with ``'`` (CSV injection), because
device names come from the network.
"""

from __future__ import annotations

import csv
import io
import time
from collections.abc import Sequence

from . import __version__
from .history import History
from .i18n import T
from .models import safe_text
from .pdf import A4, Document, Page, fit

ACCENT = (0.05, 0.42, 0.55)
INK = (0.1, 0.12, 0.15)
MUTED = (0.42, 0.46, 0.52)
MAX_EVENTS = 1000


def collect(hist: History, since: float, until: float | None = None, site: str | None = None) -> dict:
    """Everything the report shows, from the history file. ``until`` defaults to now."""
    until = until or time.time()
    args = [since, until, site or "", site or ""]
    row = hist.db.execute(
        "SELECT COUNT(*), MIN(started), MAX(started), MAX(demo) FROM scans"
        " WHERE started >= ? AND started <= ? AND (? = '' OR site = ?)",
        args,
    ).fetchone()
    scans, first, last, demo = row[0], row[1], row[2], bool(row[3])
    sites = [
        r[0]
        for r in hist.db.execute(
            "SELECT DISTINCT site FROM scans WHERE started >= ? AND started <= ? AND (? = '' OR site = ?) ORDER BY site", args
        )
    ]
    nets = [
        r[0]
        for r in hist.db.execute(
            "SELECT DISTINCT network FROM scans WHERE started >= ? AND started <= ? AND (? = '' OR site = ?) ORDER BY network",
            args,
        )
    ]
    dq = "SELECT * FROM devices WHERE last_seen >= ? AND first_seen <= ?"
    dargs: list[object] = [since, until]
    if site:
        dq, dargs = dq + " AND site = ?", [*dargs, site]
    devices = [dict(r) for r in hist.db.execute(dq + " ORDER BY first_seen DESC", dargs)]
    for d in devices:
        d["new"] = d["first_seen"] >= since
    eq = "SELECT * FROM events WHERE ts >= ? AND ts <= ?"
    eargs: list[object] = [since, until]
    if site:
        eq, eargs = eq + " AND site = ?", [*eargs, site]
    total = hist.db.execute(eq.replace("SELECT *", "SELECT COUNT(*)"), eargs).fetchone()[0]
    events = [dict(r) for r in hist.db.execute(eq + " ORDER BY ts DESC, id DESC LIMIT ?", [*eargs, MAX_EVENTS])]
    counts = {k: 0 for k in ("new", "offline", "online", "back", "sensor")}
    for r in hist.db.execute(eq.replace("SELECT *", "SELECT kind, COUNT(*)") + " GROUP BY kind", eargs):
        counts[r[0]] = r[1]
    per_device: dict[tuple[str, str], int] = {}
    for r in hist.db.execute(eq.replace("SELECT *", "SELECT site, mac, COUNT(*)") + " GROUP BY site, mac", eargs):
        per_device[(r[0], r[1])] = r[2]
    for d in devices:
        d["events"] = per_device.get((d["site"], d["mac"]), 0)
    return {
        "since": since,
        "until": until,
        "site": site or "",
        "sites": sites,
        "networks": nets,
        "scans": scans,
        "first_scan": first,
        "last_scan": last,
        "demo": demo,
        "devices": devices,
        "events": events,
        "events_total": total,
        "counts": counts,
        "unknown": sum(1 for d in devices if d["type"] in ("", "unknown")),
        "sensors": hist.sensor_summary(since, site, until),
    }


# CSV ---------------------------------------------------------------------------------------------------------------
CSV_DEVICES = ("site", "mac", "ip", "name", "vendor", "type", "first_seen", "last_seen", "scans", "new_in_period", "events")
CSV_EVENTS = ("time", "site", "event", "mac", "ip", "name", "detail", "delivered")


def cell(value: object) -> str:
    """A CSV cell that a spreadsheet won't run as a formula."""
    s = safe_text(value, 300) if isinstance(value, str) else ("" if value is None else str(value))
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


def _iso(ts: float | None) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(ts)) if ts else ""


def to_csv(data: dict, what: str = "devices") -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    if what == "events":
        w.writerow(CSV_EVENTS)
        for e in reversed(data["events"]):
            w.writerow(
                [
                    cell(x)
                    for x in (_iso(e["ts"]), e["site"], e["kind"], e["mac"], e["ip"], e["name"], e["detail"], e["delivered"])
                ]
            )
    else:
        w.writerow(CSV_DEVICES)
        for d in data["devices"]:
            row = (d["site"], d["mac"], d["last_ip"], d["last_name"], d["vendor"], d["type"], _iso(d["first_seen"]),
                   _iso(d["last_seen"]), d["scans"], "yes" if d["new"] else "no", d["events"])  # fmt: skip
            w.writerow([cell(x) for x in row])
    return buf.getvalue()


# PDF ---------------------------------------------------------------------------------------------------------------
MARGIN = 44.0


def _when(ts: float | None) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts)) if ts else "-"


def _tz() -> str:
    off = time.strftime("%z")
    return f"UTC{off[:3]}:{off[3:]}" if len(off) == 5 else "local time"


class _Layout:
    def __init__(self, doc: Document, t: T, footer: str):
        self.doc, self.t, self.footer = doc, t, footer
        self.page: Page = doc.page()
        self.y = A4[1] - MARGIN

    def need(self, h: float) -> None:
        if self.y - h < MARGIN + 24:
            self.page = self.doc.page()
            self.y = A4[1] - MARGIN

    def heading(self, text: str) -> None:
        self.need(40)
        self.y -= 14
        self.page.text(MARGIN, self.y, text, 12, bold=True, color=INK)
        self.y -= 10

    def table(self, cols: Sequence[tuple[str, float]], rows: list[list[str]]) -> None:
        width = A4[0] - 2 * MARGIN
        total = sum(w for _, w in cols)
        widths = [w / total * width for _, w in cols]

        def head() -> None:
            self.page.rect(MARGIN, self.y - 15, width, 17, color=(0.93, 0.95, 0.96))
            x = MARGIN + 4
            for (label, _), w in zip(cols, widths):
                self.page.text(x, self.y - 10, fit(label, 7.5, w - 6, True), 7.5, bold=True, color=MUTED)
                x += w
            self.y -= 17

        self.need(40)
        head()
        for row in rows:
            if self.y - 14 < MARGIN + 24:
                self.need(1000)
                head()
            x = MARGIN + 4
            for val, w in zip(row, widths):
                self.page.text(x, self.y - 10, fit(val, 7.5, w - 6), 7.5, color=INK)
                x += w
            self.y -= 14
            self.page.line(MARGIN, self.y, MARGIN + width, self.y, color=(0.9, 0.91, 0.93))

    def finish(self) -> None:
        n = len(self.doc.pages)
        for i, p in enumerate(self.doc.pages, 1):
            p.line(MARGIN, MARGIN, A4[0] - MARGIN, MARGIN, color=(0.85, 0.87, 0.9))
            p.text(MARGIN, MARGIN - 14, self.footer, 7.5, color=MUTED)
            label = self.t("audit_page", n=i, total=n)
            p.text(A4[0] - MARGIN - 60, MARGIN - 14, label, 7.5, color=MUTED)


def to_pdf(data: dict, t: T, site_record: dict | None = None) -> bytes:
    """The audit report as a PDF. ``site_record`` is the ``[site]`` authorisation record from monitor.ini, if any."""
    doc = Document(t("audit_title"))
    lay = _Layout(doc, t, t("audit_footer", version=__version__, when=_when(time.time())))
    p = lay.page
    p.rect(0, A4[1] - 6, A4[0], 6, color=ACCENT)
    lay.y -= 8
    p.text(MARGIN, lay.y, t("audit_title"), 20, bold=True, color=INK)
    lay.y -= 20
    where = data["site"] or ", ".join(data["sites"]) or "-"
    p.text(MARGIN, lay.y, f"{where}  ·  {', '.join(data['networks']) or '-'}", 10, color=MUTED)
    lay.y -= 14
    p.text(MARGIN, lay.y, t("audit_period", since=_when(data["since"]), until=_when(data["until"]), tz=_tz()), 9, color=MUTED)
    lay.y -= 14
    rec = site_record or {}
    if rec.get("authorized"):
        auth = t("audit_auth", who=safe_text(rec.get("authorized_by") or "-", 80), net=rec.get("network") or "-")
    else:
        auth = t("audit_auth_none")
    p.text(MARGIN, lay.y, fit(auth, 9, A4[0] - 2 * MARGIN), 9, color=MUTED)
    lay.y -= 10
    if data["demo"]:
        lay.y -= 18
        p.rect(MARGIN, lay.y - 4, A4[0] - 2 * MARGIN, 18, color=(1.0, 0.95, 0.82))
        p.text(MARGIN + 8, lay.y + 1, t("audit_demo"), 9, bold=True, color=(0.45, 0.3, 0.0))
        lay.y -= 6

    # key figures, each one counted from the history
    lay.y -= 30
    figures = [
        (t("audit_k_scans"), str(data["scans"])),
        (t("audit_k_devices"), str(len(data["devices"]))),
        (t("audit_k_new"), str(sum(1 for d in data["devices"] if d["new"]))),
        (t("audit_k_offline"), str(data["counts"]["offline"])),
        (t("audit_k_unknown"), str(data["unknown"])),
    ]
    col = (A4[0] - 2 * MARGIN) / len(figures)
    for i, (label, value) in enumerate(figures):
        x = MARGIN + i * col
        p.text(x, lay.y, value, 18, bold=True, color=INK)
        p.text(x, lay.y - 14, fit(label, 8, col - 8), 8, color=MUTED)
    lay.y -= 26
    if data["scans"]:
        p.text(
            MARGIN,
            lay.y - 8,
            t("audit_scans_span", first=_when(data["first_scan"]), last=_when(data["last_scan"])),
            8,
            color=MUTED,
        )
        lay.y -= 8

    lay.y -= 8
    lay.heading(t("audit_devices_h"))
    if data["devices"]:
        # widths in points (507 across): dates, IPs and MACs get room to show in full
        cols = [(t("audit_col_name"), 85), (t("audit_col_type"), 56), (t("audit_col_vendor"), 60), (t("audit_col_ip"), 54),
                (t("audit_col_mac"), 70), (t("audit_col_first"), 65), (t("audit_col_last"), 65)]  # fmt: skip
        if len(data["sites"]) > 1:
            cols.insert(0, (t("audit_col_site"), 52))
        else:
            cols[0] = (cols[0][0], 137)
        rows = []
        for d in data["devices"]:
            name = safe_text(d["last_name"] or "-", 80)
            dtype = t("t_" + d["type"]) if d["type"] and d["type"] != "unknown" else t("t_unknown")
            row = [name, dtype, safe_text(d["vendor"] or "-", 60), d["last_ip"] or "-", d["mac"] or "-", _when(d["first_seen"]),
                   _when(d["last_seen"])]  # fmt: skip
            if len(data["sites"]) > 1:
                row.insert(0, safe_text(d["site"], 40))
            rows.append(row)
        lay.table(cols, rows)
    else:
        lay.page.text(MARGIN, lay.y - 4, t("audit_none"), 9, color=MUTED)
        lay.y -= 16

    if data.get("sensors"):
        lay.y -= 6
        lay.heading(t("audit_sensors_h"))
        cols = [(t("audit_col_name"), 30), (t("audit_col_checks"), 10), (t("audit_col_status"), 14), (t("audit_col_notdown"), 12),
                (t("audit_col_avg"), 14)]  # fmt: skip
        if len(data["sites"]) > 1:
            cols.insert(0, (t("audit_col_site"), 16))
        rows = []
        for x in data["sensors"]:
            st = x["status"] if x["status"] in ("ok", "warn", "down", "unknown") else "unknown"
            row = [
                safe_text(x["name"], 80),
                str(x["checks"]),
                t("sens_st_" + st),
                f"{x['uptime']}%" if x["uptime"] is not None else t("audit_na"),
                f"{x['avg_ms']} ms" if x["avg_ms"] is not None else t("audit_na"),
            ]
            if len(data["sites"]) > 1:
                row.insert(0, safe_text(x["site"], 40))
            rows.append(row)
        lay.table(cols, rows)

    lay.y -= 6
    lay.heading(t("audit_events_h"))
    if data["events"]:
        cols = [(t("audit_col_time"), 14), (t("audit_col_event"), 14), (t("audit_col_name"), 26), (t("audit_col_ip"), 13),
                (t("audit_col_mac"), 17)]  # fmt: skip
        rows = [
            [
                _when(e["ts"]),
                t("ev_" + e["kind"]) if e["kind"] in data["counts"] else e["kind"],
                safe_text(e["name"] or "-", 80),
                e["ip"] or "-",
                e["mac"] or "-",
            ]  # fmt: skip
            for e in data["events"]
        ]
        lay.table(cols, rows)
        if data["events_total"] > len(data["events"]):
            lay.need(20)
            lay.page.text(
                MARGIN, lay.y - 12, t("audit_events_cut", n=len(data["events"]), total=data["events_total"]), 8, color=MUTED
            )
            lay.y -= 16
    else:
        lay.page.text(MARGIN, lay.y - 4, t("audit_none"), 9, color=MUTED)
        lay.y -= 16
    lay.finish()
    return doc.write()
