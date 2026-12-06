"""Scan history in a local SQLite file: every scan, every device sighting, and events (new, offline, back).

Standard library only (sqlite3). Bandwidth columns stay NULL unless a router measured them, so a history
query never shows a number that wasn't measured.
"""

from __future__ import annotations

import bisect
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

from .models import ScanResult

SCHEMA = """
CREATE TABLE IF NOT EXISTS scans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    site TEXT NOT NULL,
    network TEXT NOT NULL,
    started REAL NOT NULL,
    duration REAL NOT NULL,
    devices INTEGER NOT NULL,
    bandwidth_source TEXT NOT NULL DEFAULT '',
    demo INTEGER NOT NULL DEFAULT 0,
    gateway TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS sightings (
    scan_id INTEGER NOT NULL REFERENCES scans(id) ON DELETE CASCADE,
    mac TEXT NOT NULL,
    ip TEXT NOT NULL,
    name TEXT NOT NULL DEFAULT '',
    vendor TEXT NOT NULL DEFAULT '',
    type TEXT NOT NULL DEFAULT '',
    confidence TEXT NOT NULL DEFAULT '',
    rx_bps REAL,
    tx_bps REAL,
    rtt_ms REAL
);
CREATE INDEX IF NOT EXISTS sightings_mac ON sightings(mac);
CREATE INDEX IF NOT EXISTS sightings_scan ON sightings(scan_id);
CREATE TABLE IF NOT EXISTS devices (
    site TEXT NOT NULL,
    mac TEXT NOT NULL,
    first_seen REAL NOT NULL,
    last_seen REAL NOT NULL,
    last_ip TEXT NOT NULL DEFAULT '',
    last_name TEXT NOT NULL DEFAULT '',
    vendor TEXT NOT NULL DEFAULT '',
    type TEXT NOT NULL DEFAULT '',
    scans INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (site, mac)
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    site TEXT NOT NULL,
    kind TEXT NOT NULL,
    mac TEXT NOT NULL DEFAULT '',
    ip TEXT NOT NULL DEFAULT '',
    name TEXT NOT NULL DEFAULT '',
    detail TEXT NOT NULL DEFAULT '',
    delivered TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS events_ts ON events(ts);
CREATE TABLE IF NOT EXISTS sensor_checks (
    ts REAL NOT NULL,
    site TEXT NOT NULL,
    sensor TEXT NOT NULL,
    kind TEXT NOT NULL,
    target TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL,
    latency_ms REAL,
    detail TEXT NOT NULL DEFAULT '',
    fails INTEGER NOT NULL DEFAULT 0,
    demo INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS sensor_checks_ts ON sensor_checks(site, sensor, ts);
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

EVENT_KINDS = ("new", "offline", "online", "back", "sensor")


@dataclass
class Event:
    kind: str  # one of EVENT_KINDS. For "sensor": name is the sensor, detail is "old>new" plus " reason" if any
    mac: str = ""
    ip: str = ""
    name: str = ""
    detail: str = ""
    ts: float = 0.0
    site: str = ""
    id: int | None = None
    delivered: str = ""  # comma-separated channels that accepted the alert

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "ts": self.ts,
            "site": self.site,
            "kind": self.kind,
            "mac": self.mac,
            "ip": self.ip,
            "name": self.name,
            "detail": self.detail,
            "delivered": self.delivered,
        }


class History:
    def __init__(self, path: Path | str):
        self.path = Path(path) if str(path) != ":memory:" else path
        if isinstance(self.path, Path):
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), timeout=10, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        if isinstance(self.path, Path):
            self.db.execute("PRAGMA journal_mode = WAL")
        self.db.executescript(SCHEMA)
        self._migrate()
        self.db.commit()

    def _migrate(self) -> None:
        """Add columns that newer versions record to a history file made by an older version."""
        for table, column, decl in (("scans", "gateway", "TEXT NOT NULL DEFAULT ''"), ("sightings", "rtt_ms", "REAL")):
            have = {r[1] for r in self.db.execute(f"PRAGMA table_info({table})")}
            if column not in have:
                self.db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")

    def close(self) -> None:
        self.db.close()

    # writing ---------------------------------------------------------------
    def record_scan(self, site: str, res: ScanResult) -> int:
        with self.db:
            cur = self.db.execute(
                "INSERT INTO scans (site, network, started, duration, devices, bandwidth_source, demo, gateway)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (
                    site,
                    res.network,
                    res.started_at,
                    res.duration,
                    len(res.devices),
                    res.bandwidth_source,
                    int(res.demo),
                    res.gateway,
                ),
            )
            scan_id = int(cur.lastrowid or 0)
            for d in res.devices:
                key = (d.mac or d.ip).lower()
                name = d.display_name
                self.db.execute(
                    "INSERT INTO sightings (scan_id, mac, ip, name, vendor, type, confidence, rx_bps, tx_bps, rtt_ms)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (scan_id, key, d.ip, name, d.vendor, d.device_type, d.type_confidence, d.rx_bps, d.tx_bps, d.rtt_ms),
                )
                self.db.execute(
                    "INSERT INTO devices (site, mac, first_seen, last_seen, last_ip, last_name, vendor, type, scans)"
                    " VALUES (?,?,?,?,?,?,?,?,1)"
                    " ON CONFLICT(site, mac) DO UPDATE SET last_seen=excluded.last_seen, last_ip=excluded.last_ip,"
                    " last_name=CASE WHEN excluded.last_name != '' THEN excluded.last_name ELSE devices.last_name END,"
                    " vendor=excluded.vendor, type=excluded.type, scans=devices.scans+1",
                    (site, key, res.started_at, res.started_at, d.ip, name, d.vendor, d.device_type),
                )
        return scan_id

    def add_event(self, ev: Event) -> Event:
        ev.ts = ev.ts or time.time()
        with self.db:
            cur = self.db.execute(
                "INSERT INTO events (ts, site, kind, mac, ip, name, detail, delivered) VALUES (?,?,?,?,?,?,?,?)",
                (ev.ts, ev.site, ev.kind, ev.mac, ev.ip, ev.name, ev.detail, ev.delivered),
            )
        ev.id = int(cur.lastrowid or 0)
        return ev

    def mark_delivered(self, event_ids: list[int], channels: list[str]) -> None:
        if not event_ids:
            return
        with self.db:
            self.db.executemany("UPDATE events SET delivered=? WHERE id=?", [(",".join(channels), i) for i in event_ids])

    def prune(self, retain_days: int, now: float | None = None) -> int:
        cutoff = (now or time.time()) - retain_days * 86400
        with self.db:
            n = self.db.execute("DELETE FROM scans WHERE started < ?", (cutoff,)).rowcount
            self.db.execute("DELETE FROM events WHERE ts < ?", (cutoff,))
            self.db.execute("DELETE FROM sensor_checks WHERE ts < ?", (cutoff,))
        return n

    def get_meta(self, key: str) -> str:
        row = self.db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row[0] if row else ""

    def set_meta(self, key: str, value: str) -> None:
        with self.db:
            self.db.execute(
                "INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value)
            )

    def record_checks(self, site: str, rows: list[dict], demo: bool = False) -> None:
        """One row per sensor check: name, kind, target, status, latency_ms (None if not measured), detail, fails, ts."""
        with self.db:
            self.db.executemany(
                "INSERT INTO sensor_checks (ts, site, sensor, kind, target, status, latency_ms, detail, fails, demo)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                [
                    (r["ts"], site, r["name"], r["kind"], r.get("target", ""), r["status"], r.get("latency_ms"),
                     r.get("detail", ""), int(r.get("fails", 0)), int(demo))
                    for r in rows
                ],
            )  # fmt: skip

    # reading ---------------------------------------------------------------
    def devices(self, site: str | None = None) -> list[dict]:
        q = "SELECT * FROM devices"
        args: list[object] = []
        if site:
            q, args = q + " WHERE site=?", [site]
        return [dict(r) for r in self.db.execute(q + " ORDER BY last_seen DESC", args)]

    def events(self, since: float = 0.0, site: str | None = None, limit: int = 200) -> list[Event]:
        q = "SELECT * FROM events WHERE ts >= ?"
        args: list[object] = [since]
        if site:
            q += " AND site=?"
            args.append(site)
        rows = self.db.execute(q + " ORDER BY ts DESC, id DESC LIMIT ?", [*args, limit])
        return [
            Event(
                kind=r["kind"],
                mac=r["mac"],
                ip=r["ip"],
                name=r["name"],
                detail=r["detail"],
                ts=r["ts"],
                site=r["site"],
                id=r["id"],
                delivered=r["delivered"],
            )
            for r in rows
        ]

    def scans(self, since: float = 0.0, site: str | None = None, limit: int = 500) -> list[dict]:
        q = "SELECT * FROM scans WHERE started >= ?"
        args: list[object] = [since]
        if site:
            q += " AND site=?"
            args.append(site)
        return [dict(r) for r in self.db.execute(q + " ORDER BY started DESC LIMIT ?", [*args, limit])]

    def latest_scans(self, now: float | None = None) -> list[dict]:
        """Per site: its latest scan (time, devices, whether the router answered and its ping time, None when not
        measured) and how many new-device events it had in the last 24 hours. For /metrics."""
        now = now or time.time()
        new = dict(
            self.db.execute(
                "SELECT site, COUNT(*) FROM events WHERE kind = 'new' AND ts >= ? GROUP BY site", (now - 86400,)
            ).fetchall()
        )
        out = []
        for r in self.db.execute(
            "SELECT s.id, s.site, s.started, s.devices, s.gateway, s.demo FROM scans s JOIN"
            " (SELECT site, MAX(started) AS ts FROM scans GROUP BY site) m ON s.site = m.site AND s.started = m.ts ORDER BY s.site"
        ):
            gw = None
            if r["gateway"]:
                gw = self.db.execute(
                    "SELECT rtt_ms FROM sightings WHERE scan_id = ? AND ip = ? LIMIT 1", (r["id"], r["gateway"])
                ).fetchone()
            out.append(
                {
                    "site": r["site"],
                    "ts": r["started"],
                    "devices": r["devices"],
                    "router_up": None if not r["gateway"] else gw is not None,
                    "router_rtt_ms": gw[0] if gw is not None else None,
                    "new_24h": new.get(r["site"], 0),
                    "demo": bool(r["demo"]),
                }
            )
        return out

    def latest_sensors(self, site: str | None = None) -> list[dict]:
        """Each sensor's most recent check, by site and name. Empty when the monitor has no sensors."""
        rows = self.db.execute(
            "SELECT c.* FROM sensor_checks c JOIN (SELECT site, sensor, MAX(ts) AS ts FROM sensor_checks"
            " WHERE (? = '' OR site = ?) GROUP BY site, sensor) m ON c.site = m.site AND c.sensor = m.sensor AND c.ts = m.ts"
            " ORDER BY c.site, c.sensor",
            (site or "", site or ""),
        )
        return [
            {
                "site": r["site"],
                "name": r["sensor"],
                "kind": r["kind"],
                "target": r["target"],
                "status": r["status"],
                "latency_ms": r["latency_ms"],
                "detail": r["detail"],
                "fails": r["fails"],
                "at": r["ts"],
                "demo": bool(r["demo"]),
            }
            for r in rows
        ]

    def sensor_summary(self, since: float, site: str | None = None, until: float | None = None) -> list[dict]:
        """Per sensor since ``since``: checks, how many weren't down (its uptime), average measured latency (None if
        none was measured), and the latest status."""
        latest = {(r["site"], r["name"]): r for r in self.latest_sensors(site)}
        out = []
        for r in self.db.execute(
            "SELECT site, sensor, COUNT(*) AS n, SUM(status != 'down') AS up, AVG(latency_ms) AS lat,"
            " SUM(status = 'warn') AS warn FROM sensor_checks WHERE ts >= ? AND ts <= ? AND (? = '' OR site = ?)"
            " GROUP BY site, sensor ORDER BY site, sensor",
            (since, until if until is not None else float("inf"), site or "", site or ""),
        ):
            last = latest.get((r["site"], r["sensor"]), {})
            out.append(
                {
                    "site": r["site"],
                    "name": r["sensor"],
                    "kind": last.get("kind", ""),
                    "target": last.get("target", ""),
                    "status": last.get("status", "unknown"),
                    "latency_ms": last.get("latency_ms"),
                    "detail": last.get("detail", ""),
                    "at": last.get("at"),
                    "checks": r["n"],
                    "uptime": round(100 * r["up"] / r["n"], 1) if r["n"] else None,
                    "warn": r["warn"],
                    "avg_ms": round(r["lat"], 2) if r["lat"] is not None else None,
                }
            )
        return out

    def device_timeline(self, mac: str, since: float = 0.0, limit: int = 500) -> list[dict]:
        """Every sighting of one device, newest first, with the scan time. Traffic is NULL when not measured."""
        rows = self.db.execute(
            "SELECT s.started AS ts, s.site, g.ip, g.name, g.rx_bps, g.tx_bps, g.rtt_ms FROM sightings g"
            " JOIN scans s ON s.id = g.scan_id WHERE g.mac = ? AND s.started >= ? ORDER BY s.started DESC LIMIT ?",
            (mac.lower(), since, limit),
        )
        return [dict(r) for r in rows]

    def sites(self, since: float) -> list[dict]:
        """One row per site that ever reported: its last scan (time, devices, network), and over ``since``: scans,
        router uptime, average router ping and events. Only recorded numbers; None where nothing was measured."""
        out = []
        rows = self.db.execute("SELECT site, MAX(started) AS last FROM scans GROUP BY site ORDER BY site").fetchall()
        for r in rows:
            site = r["site"]
            last = self.db.execute(
                "SELECT devices, network, demo FROM scans WHERE site = ? ORDER BY started DESC LIMIT 1", (site,)
            ).fetchone()
            ov = self.overview(since, site=site, max_points=1)
            events = self.db.execute("SELECT COUNT(*) FROM events WHERE ts >= ? AND site = ?", (since, site)).fetchone()[0]
            new = self.db.execute(
                "SELECT COUNT(*) FROM events WHERE ts >= ? AND site = ? AND kind = 'new'", (since, site)
            ).fetchone()[0]
            out.append(
                {
                    "site": site,
                    "last": r["last"],
                    "devices": last["devices"],
                    "network": last["network"],
                    "demo": bool(last["demo"]),
                    "scans": ov["scans"],
                    "router_uptime": ov["router_uptime"],
                    "router_rtt_ms": ov["router_rtt_ms"],
                    "events": events,
                    "new": new,
                }
            )
        return out

    def overview(self, since: float, site: str | None = None, max_points: int = 720) -> dict:
        """What the dashboard's History view shows, from recorded scans only.

        ``points``: one per scan (thinned to ``max_points``): time, devices seen, and the router's ping time, which is
        None when the router didn't answer or no time was measured. ``devices``: for each device seen since ``since``,
        how many of the scans after its first sighting saw it (its uptime), and its average ping time (None if never
        measured). Nothing is filled in between scans.
        """
        args = (since, site or "", site or "")  # site "" means every site
        scans = [
            dict(r)
            for r in self.db.execute(
                "SELECT id, started, devices, gateway, demo FROM scans s WHERE s.started >= ? AND (? = '' OR s.site = ?) ORDER BY started",
                args,
            )
        ]
        gw_rtt: dict[int, float | None] = {}
        for r in self.db.execute(
            "SELECT g.scan_id, g.rtt_ms FROM sightings g JOIN scans s ON s.id = g.scan_id"
            " WHERE s.started >= ? AND (? = '' OR s.site = ?) AND s.gateway != '' AND g.ip = s.gateway",
            args,
        ):
            gw_rtt[r[0]] = r[1]
        times = [sc["started"] for sc in scans]
        stride = max(1, -(-len(scans) // max(1, max_points)))
        points = [
            {
                "ts": sc["started"],
                "devices": sc["devices"],
                "router_up": sc["id"] in gw_rtt,
                "router_rtt_ms": gw_rtt.get(sc["id"]),
            }
            for sc in scans[::stride]
        ]
        up = [sc for sc in scans if sc["gateway"]]
        router_uptime = round(100 * sum(1 for sc in up if sc["id"] in gw_rtt) / len(up), 1) if up else None
        rtts = [v for v in gw_rtt.values() if v is not None]
        devs = []
        for r in self.db.execute(
            "SELECT g.mac, COUNT(*) AS n, AVG(g.rtt_ms) AS rtt, MIN(s.started) AS first, MAX(s.started) AS last,"
            " MAX(g.name) AS name, MAX(g.ip) AS ip, MAX(g.type) AS type FROM sightings g JOIN scans s ON s.id = g.scan_id"
            " WHERE s.started >= ? AND (? = '' OR s.site = ?) GROUP BY g.mac",
            args,
        ):
            total = len(times) - bisect.bisect_left(times, r["first"])
            devs.append(
                {
                    "mac": r["mac"],
                    "ip": r["ip"],
                    "name": r["name"],
                    "type": r["type"],
                    "scans": r["n"],
                    "uptime": round(100 * r["n"] / total, 1) if total else None,
                    "rtt_ms": round(r["rtt"], 2) if r["rtt"] is not None else None,
                    "first": r["first"],
                    "last": r["last"],
                }
            )
        devs.sort(key=lambda d: (-(d["uptime"] or 0), d["ip"]))
        return {
            "since": since,
            "scans": len(scans),
            "demo": any(sc["demo"] for sc in scans),
            "points": points,
            "router_uptime": router_uptime,
            "router_rtt_ms": round(sum(rtts) / len(rtts), 2) if rtts else None,
            "devices": devs,
            "sensors": self.sensor_summary(since, site),
        }
