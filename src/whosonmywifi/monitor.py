"""Always-on monitor: scheduled scans, history, and alerts for new, offline and returning devices.

Run with ``wifiwho monitor --config monitor.ini`` (forever) or ``--once`` from cron or a systemd timer.
It scans only the network this computer is on, and only when the config's [site] section authorises it.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable

from . import schedule
from . import sensors as sensmod
from .alerts import Channel, deliver
from .config import MonitorConfig
from .history import Event, History
from .i18n import T
from .models import Device, ScanResult


class PresenceTracker:
    """Notices when a watched device drops off the network and when it comes back.

    A device counts as offline only after ``misses`` scans in a row without it, so one lost ping isn't an alarm.
    """

    def __init__(self, misses: int = 2):
        self.misses = misses
        self.missed: dict[str, int] = {}
        self.offline: set[str] = set()
        self.ever_seen: set[str] = set()

    def update(self, present: set[str], watched: set[str]) -> tuple[list[str], list[str]]:
        went, back = [], []
        for key in sorted(watched):
            if key in present:
                self.missed[key] = 0
                if key in self.offline:
                    self.offline.discard(key)
                    back.append(key)
                self.ever_seen.add(key)
            elif key in self.ever_seen and key not in self.offline:
                self.missed[key] = self.missed.get(key, 0) + 1
                if self.missed[key] >= self.misses:
                    self.offline.add(key)
                    went.append(key)
        return went, back


def _key(d: Device) -> str:
    return (d.mac or d.ip).lower()


def _name(d: Device, t: T) -> str:
    return d.display_name or d.vendor or t("t_unknown")


@dataclass
class Monitor:
    cfg: MonitorConfig
    scan_fn: Callable[[], ScanResult]
    history: History
    channels: list[Channel] = field(default_factory=list)
    known: Callable[[], dict[str, str]] = dict  # mac -> label, read fresh each scan
    log: Callable[[str], None] = print
    demo: bool = False
    reporter: object = None  # central.Reporter when [central] is set: each scan also goes to the central server
    check: Callable[[sensmod.Sensor], sensmod.Check] = sensmod.run_check  # one sensor check; swapped in tests and --demo
    # Emails the scheduled audit report: (subject, text, filename, pdf). None when [report] is off or email isn't ready.
    send_report: Callable[[str, str, str, bytes], None] | None = None

    def __post_init__(self):
        self.t = T(self.cfg.language)
        self.presence = PresenceTracker(self.cfg.offline_after)
        self.last: dict[str, Device] = {}
        self.scans = 0
        self._report_tried = 0.0
        # Pick up where the last run left off, so restarting the monitor doesn't alert again for the same status.
        self.sensor_state: dict[str, sensmod.State] = {}
        try:
            for r in self.history.latest_sensors(self.cfg.site.name):
                self.sensor_state[r["name"]] = sensmod.State(r["status"], r["fails"], r["latency_ms"], r["detail"], r["at"])
        except Exception:  # an unreadable history row never stops the monitor
            self.sensor_state = {}

    # sensors -----------------------------------------------------------------
    def run_sensors(self) -> list[Event]:
        """Check every sensor once, record each result, and return an event for each status change worth an alert."""
        sensors = self.cfg.sensors
        if not sensors:
            return []
        checks = sensmod.run_all(sensors, self.check)
        now = time.time()
        rows, events = [], []
        for s, c in zip(sensors, checks):
            prev = self.sensor_state.get(s.name, sensmod.State())
            new = sensmod.next_state(s, prev, c, now)
            self.sensor_state[s.name] = new
            rows.append({"ts": now, "name": s.name, "kind": s.kind, "target": s.describe(), "status": new.status,
                         "latency_ms": new.latency_ms, "detail": new.detail, "fails": new.fails})  # fmt: skip
            if sensmod.worth_alert(prev.status, new.status):
                detail = f"{prev.status}>{new.status}" + (f" {new.detail}" if new.detail else "")
                events.append(Event("sensor", "", s.describe(), s.name, detail, now, self.cfg.site.name))
        self.history.record_checks(self.cfg.site.name, rows, demo=self.demo)
        return events

    # scheduled audit report ------------------------------------------------
    def build_report(self, since: float, until: float) -> tuple[str, str, str, bytes]:
        """(subject, text, filename, pdf) of the audit report for this site between ``since`` and ``until``."""
        from .auditreport import _when, collect, to_pdf

        site = self.cfg.site
        data = collect(self.history, since, until, site=site.name)
        if self.demo:
            data["demo"] = True
        record = {"authorized": site.authorized, "authorized_by": site.authorized_by, "network": site.network}
        pdf = to_pdf(data, self.t, record)
        every = self.cfg.report.every if self.cfg.report.every != "no" else "daily"
        subject = ("[DEMO] " if data["demo"] else "") + self.t("report_subject", site=site.name, period=self.t(f"report_{every}"))
        down = sum(1 for s in self.sensor_state.values() if s.status == "down")
        text = self.t(
            "report_body",
            site=site.name,
            since=_when(since),
            until=_when(until),
            scans=data["scans"],
            devices=len(data["devices"]),
            new=sum(1 for d in data["devices"] if d["new"]),
            down=down,
        )
        slug = "".join(ch if ch.isalnum() else "-" for ch in site.name.lower()).strip("-") or "site"
        stamp = time.strftime("%Y-%m-%d", time.localtime(until))
        return subject, text, f"network-audit-{slug}-{stamp}.pdf", pdf

    def maybe_report(self, now: float | None = None) -> bool:
        """Email the audit report when a scheduled time has passed since the last one. True when one was sent."""
        rp = self.cfg.report
        if rp.every == "no" or self.send_report is None:
            return False
        now = now or time.time()
        slot = schedule.last_slot(now, rp.every, rp.hour, rp.weekday)
        key = f"report_sent:{self.cfg.site.name}"
        last = self.history.get_meta(key)
        if not last:
            self.history.set_meta(key, repr(slot))  # switched on just now: the first report goes out at the next slot
            return False
        if slot <= float(last) or now - self._report_tried < 3600:
            return False
        self._report_tried = now
        since, until = schedule.period(slot, rp.every)
        try:
            subject, text, name, pdf = self.build_report(since, until)
            self.send_report(subject, text, name, pdf)
        except Exception as exc:  # SMTP down, disk full...: logged, tried again in an hour
            self.log(self.t("report_failed", err=str(exc)[:200]))
            return False
        self.history.set_meta(key, repr(slot))
        self.log(self.t("report_sent", to=", ".join(rp.to or self.cfg.email.to)))
        return True

    def sensor_line(self, e: Event) -> str:
        t = self.t
        change, _, reason = e.detail.partition(" ")
        old, _, new = change.partition(">")
        bits = [t("ev_sensor"), e.name, t(f"sens_st_{new}") if new in sensmod.STATUSES else new]
        if old in sensmod.STATUSES and old != "unknown":
            bits.append(t("sens_was", s=t(f"sens_st_{old}")))
        if reason:
            bits.append(t("sens_slow") if reason == "slow" else reason)
        if e.ip:
            bits.append(e.ip)
        return " · ".join(bits)

    # one cycle ---------------------------------------------------------------
    def detect(self, res: ScanResult) -> list[Event]:
        site = self.cfg.site.name
        events: list[Event] = []
        now = time.time()
        for d in res.devices:
            if d.is_new and self.cfg.on_new:
                detail = f"{self.t.type_label(d.device_type)}" + ("?" if d.type_confidence == "low" else "")
                events.append(Event("new", _key(d), d.ip, _name(d, self.t), detail, now, site))
            elif d.back_after_days:
                events.append(Event("back", _key(d), d.ip, _name(d, self.t), str(d.back_after_days), now, site))
        if self.cfg.on_offline != "no":
            present = {_key(d) for d in res.devices}
            known = {k.lower(): v for k, v in self.known().items()}
            watched = set(known) if self.cfg.on_offline == "known" else present | set(self.presence.ever_seen)
            went, back = self.presence.update(present, watched)
            by_key = {_key(d): d for d in res.devices}
            for key in went:
                last = self.last.get(key)
                events.append(
                    Event(
                        "offline",
                        key,
                        last.ip if last else "",
                        known.get(key) or (last and _name(last, self.t)) or key,
                        "",
                        now,
                        site,
                    )
                )
            for key in back:
                d = by_key[key]
                events.append(Event("online", key, d.ip, known.get(key) or _name(d, self.t), "", now, site))
        self.last.update({_key(d): d for d in res.devices})
        return events

    def message(self, events: list[Event], network: str) -> tuple[str, str]:
        t, site = self.t, self.cfg.site.name
        counts = {k: sum(1 for e in events if e.kind == k) for k in ("new", "offline", "online", "back", "sensor")}
        parts = [t(f"alert_{k}", n=n) for k, n in counts.items() if n]
        subject = ("[DEMO] " if self.demo else "") + f"{site}: " + ", ".join(parts)
        lines = []
        for e in events:
            if e.kind == "sensor":
                lines.append(self.sensor_line(e))
                continue
            bits = [t(f"ev_{e.kind}"), e.name]
            if e.kind == "back":
                bits.append(t("ev_days", days=e.detail))
            elif e.detail:
                bits.append(e.detail)
            bits += [x for x in (e.ip, e.mac if ":" in e.mac else "") if x]
            lines.append(" · ".join(bits))
        lines += ["", t("alert_footer", net=network, when=time.strftime("%Y-%m-%d %H:%M"))]
        return subject, "\n".join(lines)

    def run_once(self) -> list[Event]:
        res = self.scan_fn()
        self.history.record_scan(self.cfg.site.name, res)
        found = self.detect(res)
        try:
            found += self.run_sensors()
        except Exception as exc:  # sensors never stop the scan's own alerts
            self.log(self.t("sens_failed", err=exc))
        events = [self.history.add_event(e) for e in found]
        self.scans += 1
        self.log(self.t("mon_scan_line", when=time.strftime("%H:%M:%S"), n=len(res.devices), events=len(events)))
        if events and self.channels:
            subject, text = self.message(events, res.network)
            payload = {
                "site": self.cfg.site.name,
                "network": res.network,
                "demo": res.demo,
                "events": [e.to_dict() for e in events],
            }
            ok, failed = deliver(self.channels, subject, text, payload)
            self.history.mark_delivered([e.id for e in events if e.id is not None], ok)
            for name in ok:
                self.log(self.t("alert_sent", channel=name))
            for name, err in failed.items():
                self.log(self.t("alert_failed", channel=name, err=err))
        if self.reporter is not None:
            from .central import build_report

            queued, err = self.reporter.send(build_report(res, events))  # type: ignore[attr-defined]
            if err:
                self.log(self.t("agent_failed", err=err, n=queued))
        if self.scans % 50 == 1:
            self.history.prune(self.cfg.retain_days)
        try:
            self.maybe_report()
        except Exception as exc:  # the report never stops monitoring
            self.log(self.t("report_failed", err=str(exc)[:200]))
        return events

    def run_forever(self, sleep: Callable[[float], None] = time.sleep) -> None:
        while True:
            started = time.time()
            try:
                self.run_once()
            except Exception as exc:  # a failed scan is logged; the monitor keeps going
                self.log(self.t("mon_scan_failed", err=exc))
            sleep(max(5.0, self.cfg.interval - (time.time() - started)))
