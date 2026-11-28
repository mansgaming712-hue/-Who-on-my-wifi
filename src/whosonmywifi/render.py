"""Terminal output."""

from __future__ import annotations

import os
import sys
import time
import unicodedata

from .classify import ICONS
from .i18n import T
from .models import Device, ScanResult


def supports_color(stream=None) -> bool:
    stream = stream or sys.stdout
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR"):
        return True
    return hasattr(stream, "isatty") and stream.isatty()


def supports_emoji(stream=None) -> bool:
    if os.environ.get("WHOSONMYWIFI_NO_EMOJI"):
        return False
    enc = (getattr(stream or sys.stdout, "encoding", "") or "").lower()
    return "utf" in enc


class Style:
    def __init__(self, on: bool):
        self.on = on

    def _w(self, code: str, s: str) -> str:
        return f"\033[{code}m{s}\033[0m" if self.on and s else s

    def bold(self, s):
        return self._w("1", s)

    def dim(self, s):
        return self._w("2", s)

    def red(self, s):
        return self._w("1;31", s)

    def green(self, s):
        return self._w("32", s)

    def yellow(self, s):
        return self._w("33", s)

    def cyan(self, s):
        return self._w("36", s)


def width(s: str) -> int:
    w = 0
    for ch in s:
        if ch == "️" or unicodedata.combining(ch):
            continue
        w += 2 if unicodedata.east_asian_width(ch) in ("W", "F") or ord(ch) >= 0x1F300 else 1
    return w


def pad(s: str, n: int) -> str:
    return s + " " * max(0, n - width(s))


def trunc(s: str, n: int) -> str:
    if width(s) <= n:
        return s
    out = ""
    for ch in s:
        if width(out + ch) > n - 1:
            break
        out += ch
    return out + "…"


def fmt_rate(bps: float | None) -> str:
    if bps is None:
        return ""
    if bps >= 1_000_000:
        return f"{bps / 1_000_000:.1f}M"
    if bps >= 1_000:
        return f"{bps / 1_000:.0f}k"
    return f"{bps:.0f}"


def status_of(d: Device, t: T) -> tuple[str, str]:
    """(kind, text) where kind is known/new/unknown/self."""
    if d.is_self:
        return "self", t("you")
    if d.is_new:
        return "new", t("status_new")
    if d.label or d.is_gateway:
        return "known", t("status_known")
    return "unknown", t("status_unknown")


def render_table(result: ScanResult, t: T, color: bool | None = None, emoji: bool | None = None) -> str:
    st = Style(supports_color() if color is None else color)
    use_emoji = supports_emoji() if emoji is None else emoji
    show_bw = bool(result.bandwidth_source)
    headers = ["", t("col_ip"), t("col_name"), t("col_type"), t("col_vendor"), t("col_mac")]
    if show_bw:
        headers.append(t("col_bw") + " ↓/↑")
    rows = []
    for d in result.devices:
        kind, status = status_of(d, t)
        icon = ICONS.get(d.device_type, "?").replace("️", "") if use_emoji else ""
        typ = f"{icon} {t.type_label(d.device_type)}".strip() + ("?" if d.type_confidence == "low" else "")
        name = d.display_name or (d.ai_guess and f"~{d.ai_guess}") or "-"
        if d.is_gateway and not d.label:
            name = d.hostname or t("router")
        vendor = d.vendor or (t("randomized") if d.randomized_mac else "-")
        mark = {"self": "•", "new": "!", "known": "✓", "unknown": "?"}[kind]
        row = [mark, d.ip, trunc(name, 24), trunc(typ, 22), trunc(vendor, 22), d.mac or "-"]
        if show_bw:
            rx, tx = fmt_rate(d.rx_bps), fmt_rate(d.tx_bps)
            row.append(f"{rx or '-'}/{tx or '-'}")
        rows.append((kind, row))
    widths = [max(width(h), *(width(r[i]) for _, r in rows)) if rows else width(h) for i, h in enumerate(headers)]
    lines = ["  ".join(st.bold(pad(h, widths[i])) for i, h in enumerate(headers))]
    lines.append(st.dim("  ".join("─" * w for w in widths)))
    paint = {"new": st.red, "unknown": st.yellow, "known": st.green, "self": st.cyan}
    for kind, row in rows:
        cells = [pad(c, widths[i]) for i, c in enumerate(row)]
        cells[0] = paint[kind](cells[0])
        if kind in ("new", "unknown"):
            cells[2] = paint[kind](cells[2])
        lines.append("  ".join(cells))
    return "\n".join(lines)


def render_summary(result: ScanResult, t: T, color: bool | None = None) -> str:
    st = Style(supports_color() if color is None else color)
    out = []
    unknown = [d for d in result.devices if status_of(d, t)[0] == "unknown"]
    new = [d for d in result.devices if d.is_new]
    if new:
        out.append(st.red("! " + t("new_since", n=len(new))))
    for d in result.devices:
        if d.back_after_days:
            name = d.display_name or d.vendor or d.mac or d.ip
            out.append(st.cyan("↩ " + t("back_after", name=name, days=d.back_after_days)))
    if result.gone:
        names = ", ".join(g.get("name") or g.get("mac", "?") for g in result.gone[:5])
        if len(result.gone) > 5:
            names += ", ..."
        out.append(st.dim("↓ " + t("gone_since", n=len(result.gone), names=names)))
    if unknown:
        out.append(st.yellow("? " + t("summary_unknown", n=len(unknown))))
    else:
        out.append(st.green("✓ " + t("summary_all_known")))
    if any(d.type_confidence == "low" for d in result.devices):
        out.append(st.dim(t("low_conf_note")))
    if result.bandwidth_source:
        out.append(st.dim(t("bw_mikrotik", source=result.bandwidth_source, secs=result.bandwidth_seconds)))
    else:
        out.append(st.dim(t("bw_unavailable")))
    for n in result.notes:
        out.append(st.dim("· " + n))
    return "\n".join(out)


EVIDENCE_ORDER = ("ip", "mac", "vendor", "name", "model", "vendor_class", "type", "ports", "latency", "traffic", "role")


def render_evidence(result: ScanResult, t: T, color: bool | None = None) -> str:
    """Per device: every fact, where it came from and when. Lets anyone check the table against the raw sources."""
    st = Style(supports_color() if color is None else color)
    out = [st.bold(t("evi_title"))]
    if result.demo:
        out.append(st.dim(t("evi_demo")))
    for d in result.devices:
        name = d.display_name or (t("router") if d.is_gateway else "") or d.vendor or "-"
        out += ["", st.bold(f"{d.ip}  {d.mac or '-'}  {name}")]
        if d.last_seen:
            out.append("  " + st.dim(f"{t('evi_last_seen')}: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(d.last_seen))}"))
        if not d.evidence:
            out.append("  " + st.dim(t("evi_none")))
            continue
        rank = {f: i for i, f in enumerate(EVIDENCE_ORDER)}
        rows = sorted(d.evidence, key=lambda e: (rank.get(e["field"], 99), e["at"]))
        fw = max(width(t("evf_" + e["field"])) for e in rows)
        vw = min(30, max(width(e["value"] or "-") for e in rows))
        for e in rows:
            src = t("evs_" + e["source"])
            extra = f" ({e['detail']})" if e["detail"] and e["detail"] != "demo" else ""
            when = time.strftime("%H:%M:%S", time.localtime(e["at"]))
            value = t.type_label(e["value"]) if e["field"] == "type" else e["value"]
            value = trunc(value or "-", 30)
            out.append(f"  {pad(t('evf_' + e['field']), fw)}  {pad(value, vw)}  {st.dim(when)}  {src}{extra}")
    out += ["", st.dim(t("evi_hint"))]
    return "\n".join(out)
