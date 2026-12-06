"""Prometheus metrics for the dashboard's ``/metrics`` (text exposition format 0.0.4). Standard library only.

Only measured numbers are exported. When something wasn't measured (the router gave no ping time, a sensor's check
failed), its sample is left out rather than written as 0, so Grafana shows a gap instead of a made-up value.

Series, each labelled by ``site``:

- from the dashboard's own last scan: ``wifiwho_devices_online``, ``wifiwho_devices_new``, ``wifiwho_router_up``,
  ``wifiwho_router_ping_ms``, ``wifiwho_scan_timestamp_seconds``;
- from the monitor's history, for every other site it recorded (one series per site, the dashboard's own wins):
  ``wifiwho_devices_online``, ``wifiwho_router_up``, ``wifiwho_router_ping_ms``, ``wifiwho_scan_timestamp_seconds``,
  and for every site ``wifiwho_new_devices_24h`` (new-device events of the last 24 hours);
- sensors: ``wifiwho_sensor_status`` (1 for the current status, 0 for the others: ok, warn, down, unknown),
  ``wifiwho_sensor_state`` (the same as one number: 0 ok, 1 warn, 2 down, 3 unknown),
  ``wifiwho_sensor_up`` (1 unless down), ``wifiwho_sensor_latency_ms`` and ``wifiwho_sensor_timestamp_seconds``.
"""

from __future__ import annotations

from typing import Mapping

from . import __version__
from .models import ScanResult

STATUSES = ("ok", "warn", "down", "unknown")
CONTENT_TYPE = "text/plain; version=0.0.4; charset=utf-8"

HELP = {
    "wifiwho_info": ("gauge", 'Who\'s On My WiFi version; demo="true" when the numbers are made-up demo data.'),
    "wifiwho_devices_online": ("gauge", "Devices found in the site's latest scan."),
    "wifiwho_devices_new": ("gauge", "Devices never seen before, in the site's latest scan."),
    "wifiwho_new_devices_24h": ("gauge", "New-device events recorded for the site in the last 24 hours."),
    "wifiwho_router_up": ("gauge", "1 if the router answered in the site's latest scan, 0 if it didn't."),
    "wifiwho_router_ping_ms": (
        "gauge",
        "Router round-trip time in the site's latest scan, in milliseconds (left out when not measured).",
    ),
    "wifiwho_scan_timestamp_seconds": ("gauge", "When the site's latest scan started (Unix time)."),
    "wifiwho_sensor_status": ("gauge", "1 for the sensor's current status, 0 for the others."),
    "wifiwho_sensor_state": ("gauge", "The sensor's status as a number: 0 ok, 1 warn, 2 down, 3 unknown."),
    "wifiwho_sensor_up": ("gauge", "1 unless the sensor is down."),
    "wifiwho_sensor_latency_ms": ("gauge", "The sensor's last measured time in milliseconds (left out when not measured)."),
    "wifiwho_sensor_timestamp_seconds": ("gauge", "When the sensor was last checked (Unix time)."),
}


def _label(value: object) -> str:
    text = str(value)[:120]
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def _num(v: float) -> str:
    if float(v).is_integer():
        return str(int(v))
    return repr(round(float(v), 3))


class _Out:
    def __init__(self) -> None:
        self.samples: dict[str, list[str]] = {name: [] for name in HELP}

    def add(self, name: str, labels: Mapping[str, object], value: float | int | bool | None) -> None:
        if value is None:
            return  # not measured: no sample, never a 0
        lab = ",".join(f'{k}="{_label(v)}"' for k, v in labels.items())
        self.samples[name].append(f"{name}{{{lab}}} {_num(float(value))}")

    def text(self) -> str:
        lines = []
        for name, rows in self.samples.items():
            if not rows:
                continue
            kind, help_ = HELP[name]
            lines += [f"# HELP {name} {help_}", f"# TYPE {name} {kind}", *rows]
        return "\n".join(lines) + "\n"


def render(site: str, result: ScanResult | None, scans: list[dict] | None = None, sensors: list[dict] | None = None) -> str:
    """The /metrics page. ``site`` names the dashboard's own scan; ``scans`` and ``sensors`` come from
    ``History.latest_scans()`` and ``History.latest_sensors()`` (None when there's no history)."""
    out = _Out()
    demo = bool(result is not None and result.demo) or any(x.get("demo") for x in [*(scans or []), *(sensors or [])])
    out.add("wifiwho_info", {"version": __version__, "demo": "true" if demo else "false"}, 1)
    if result is not None:
        lab = {"site": site}
        gw = next((d for d in result.devices if d.is_gateway or (result.gateway and d.ip == result.gateway)), None)
        out.add("wifiwho_devices_online", lab, len(result.devices))
        out.add("wifiwho_devices_new", lab, sum(1 for d in result.devices if d.is_new))
        if result.gateway:
            out.add("wifiwho_router_up", lab, gw is not None)
        out.add("wifiwho_router_ping_ms", lab, gw.rtt_ms if gw is not None else None)
        out.add("wifiwho_scan_timestamp_seconds", lab, result.started_at)
    for sc in scans or []:
        lab = {"site": sc["site"]}
        out.add("wifiwho_new_devices_24h", lab, sc["new_24h"])
        if result is not None and sc["site"] == site:
            continue  # the dashboard's own, fresher scan is already there
        out.add("wifiwho_devices_online", lab, sc["devices"])
        out.add("wifiwho_router_up", lab, sc["router_up"])
        out.add("wifiwho_router_ping_ms", lab, sc["router_rtt_ms"])
        out.add("wifiwho_scan_timestamp_seconds", lab, sc["ts"])
    for s in sensors or []:
        lab = {"site": s["site"], "sensor": s["name"], "kind": s["kind"]}
        status = s["status"] if s["status"] in STATUSES else "unknown"
        for st in STATUSES:
            out.add("wifiwho_sensor_status", {**lab, "status": st}, st == status)
        out.add("wifiwho_sensor_state", lab, STATUSES.index(status))
        out.add("wifiwho_sensor_up", lab, status != "down")
        out.add("wifiwho_sensor_latency_ms", lab, s.get("latency_ms"))
        out.add("wifiwho_sensor_timestamp_seconds", lab, s.get("at"))
    return out.text()
