"""Scan history in a local SQLite file: every scan, every device sighting, and events (new, offline, back).

Standard library only (sqlite3). Bandwidth columns stay NULL unless a router measured them, so a history
query never shows a number that wasn't measured.
"""

from __future__ import annotations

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
    demo INTEGER NOT NULL DEFAULT 0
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
    tx_bps REAL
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
"""

EVENT_KINDS = ("new", "offline", "online", "back")


@dataclass
class Event:
    kind: str  # one of EVENT_KINDS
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
        self.db.commit()

    def close(self) -> None:
        self.db.close()

    # writing ---------------------------------------------------------------
    def record_scan(self, site: str, res: ScanResult) -> int:
        with self.db:
            cur = self.db.execute(
                "INSERT INTO scans (site, network, started, duration, devices, bandwidth_source, demo) VALUES (?,?,?,?,?,?,?)",
                (site, res.network, res.started_at, res.duration, len(res.devices), res.bandwidth_source, int(res.demo)),
            )
            scan_id = int(cur.lastrowid or 0)
            for d in res.devices:
                key = (d.mac or d.ip).lower()
                name = d.display_name
                self.db.execute(
                    "INSERT INTO sightings (scan_id, mac, ip, name, vendor, type, confidence, rx_bps, tx_bps)"
                    " VALUES (?,?,?,?,?,?,?,?,?)",
                    (scan_id, key, d.ip, name, d.vendor, d.device_type, d.type_confidence, d.rx_bps, d.tx_bps),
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
        return n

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

    def device_timeline(self, mac: str, since: float = 0.0, limit: int = 500) -> list[dict]:
        """Every sighting of one device, newest first, with the scan time. Traffic is NULL when not measured."""
        rows = self.db.execute(
            "SELECT s.started AS ts, s.site, g.ip, g.name, g.rx_bps, g.tx_bps FROM sightings g"
            " JOIN scans s ON s.id = g.scan_id WHERE g.mac = ? AND s.started >= ? ORDER BY s.started DESC LIMIT ?",
            (mac.lower(), since, limit),
        )
        return [dict(r) for r in rows]
