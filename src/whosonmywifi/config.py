"""Config file for the always-on monitor (``wifiwho monitor``) and, later, the central server.

INI format, read with the standard library's configparser. Secrets (bot tokens, SMTP and router passwords,
webhook secrets) never go in this file: they come from environment variables, so the file can be checked into
an ops repo or shown to an auditor.

The ``[site]`` section is an authorisation record. The monitor refuses to run until ``authorized = yes`` and only
on the network named there, which must also be the network this computer is on. It never scans anything else.
"""

from __future__ import annotations

import configparser
import ipaddress
from dataclasses import dataclass, field
from pathlib import Path

from . import netinfo
from .schedule import EVERY, WEEKDAYS
from .sensors import MAX_SENSORS, Sensor, SensorError
from .sensors import make as make_sensor
from .store import config_dir

SECRET_ENV = {
    "telegram": "WHOSONMYWIFI_TELEGRAM_TOKEN",
    "smtp": "WHOSONMYWIFI_SMTP_PASSWORD",
    "webhook": "WHOSONMYWIFI_WEBHOOK_SECRET",
    "router": "WHOSONMYWIFI_ROUTER_PASSWORD",
    "central": "WHOSONMYWIFI_AGENT_TOKEN",
}

SAMPLE = """\
# Who's On My WiFi: monitor config. Secrets come from environment variables, never from this file.

[site]
# A name for this location, shown in alerts and reports.
name = Head office
# The network this site is allowed to scan, as CIDR. The monitor refuses to run on any other network.
network = 192.168.1.0/24
# Set to yes only if your organisation owns this network or you have written permission to monitor it.
authorized = no
# Who gave the permission and where it is recorded (shown in reports), e.g. "IT manager, ticket OPS-142".
authorized_by =

[scan]
# Seconds between scans. For fixed times, use --once from cron or a systemd timer instead.
interval = 300
ports = yes
names = yes
upnp = yes

[alerts]
# Language of alert messages: en or id.
language = en
on_new = yes
# Alert when a device drops off: known (only labeled devices), all, or no.
on_offline = known
# Scans in a row a device must be missing before it counts as offline.
offline_after = 2

[telegram]
# Chat or group id that receives alerts. Bot token: WHOSONMYWIFI_TELEGRAM_TOKEN.
chat_id =

[email]
# SMTP server for alert mail. Password: WHOSONMYWIFI_SMTP_PASSWORD.
host =
port = 587
starttls = yes
user =
from =
# Comma-separated recipients.
to =

[webhook]
# POSTs JSON to this URL (works with Slack, Teams, Mattermost, n8n...).
# Optional HMAC-SHA256 signature header with WHOSONMYWIFI_WEBHOOK_SECRET.
url =

[syslog]
# Send every event to a syslog collector or SIEM (Wazuh, Graylog, Splunk, Elastic, QRadar...).
# protocol: udp, tcp or tls. Plain udp/tcp only to a private address; anything else needs tls.
host =
port =
protocol = udp
# format: rfc5424 (fields in structured data), cef, or json
format = rfc5424
# Your own CA certificate (PEM) for tls, if the collector's certificate isn't from a public CA.
ca =

[router]
# Optional, read-only: per-device traffic from a MikroTik. Password: WHOSONMYWIFI_ROUTER_PASSWORD.
type = mikrotik
host =
user = wifiwho
port =
ssl = no
insecure = no
sample = 3

[central]
# Optional, multi-site: send every scan to a central server (`wifiwho central serve`). Must be https://, or
# http://127.0.0.1 through an SSH tunnel. Token: WHOSONMYWIFI_AGENT_TOKEN (from `wifiwho central add <site>`).
url =
# Only if the server uses your own certificate authority: its certificate file (PEM).
ca =

[snmp]
# Optional, read-only (SNMP v2c Get/GetBulk only): switches drawn in the dashboard's Topology view.
# Community string: WHOSONMYWIFI_SNMP_COMMUNITY. Comma-separated private IPv4 addresses.
switches =
# Also read LLDP neighbours that announce a management address inside [site] network or the /24 of a switch above.
follow_lldp = yes
# Stop after this many switches in one read.
max_switches = 16

[report]
# Email the audit report (PDF, from the history) to the [email] recipients: no, daily, weekly or monthly.
# The first one goes out at the next scheduled time. `wifiwho monitor --send-report` sends one now, to test.
email = no
# Hour of the day to send it (0-23, this computer's local time).
hour = 8
# Weekly reports: the day (mon, tue, wed, thu, fri, sat, sun). Monthly reports go out on the 1st.
weekday = mon
# Other recipients for the report only (comma-separated). Empty = [email] to.
to =

# Sensors: one [sensor:Name] section per check, run on every scan cycle. Each checks exactly one target.
#   type = ping (host), tcp (host + port), http (http:// or https:// URL; 2xx/3xx = working), dns (name to look up,
#   optionally on server = a DNS server's address).
#   warn_ms: slower than this is Warning. down_after: this many failed checks in a row is Down (fewer is Warning).
#   timeout: seconds per check. Alerts go to the channels above only when a sensor's status changes.
# [sensor:Router web page]
# type = http
# target = http://192.168.1.1/
# warn_ms = 300
# down_after = 3
#
# [sensor:File server]
# type = tcp
# target = 192.168.1.20
# port = 445
#
# [sensor:Internet DNS]
# type = dns
# target = example.com
# server = 1.1.1.1

[history]
# Where scan history is kept (SQLite). Empty = history.db in the app's config folder.
path =
retain_days = 90
"""


class ConfigError(ValueError):
    pass


@dataclass
class SiteConfig:
    name: str = "Home"
    network: str = ""
    authorized: bool = False
    authorized_by: str = ""


@dataclass
class EmailConfig:
    host: str = ""
    port: int = 587
    starttls: bool = True
    user: str = ""
    sender: str = ""
    to: list[str] = field(default_factory=list)


@dataclass
class SyslogConfig:
    host: str = ""
    port: int = 514
    protocol: str = "udp"  # udp | tcp | tls
    format: str = "rfc5424"  # rfc5424 | cef | json
    ca: str = ""


@dataclass
class RouterConfig:
    type: str = "mikrotik"
    host: str = ""
    user: str = "wifiwho"
    port: int | None = None
    ssl: bool = False
    insecure: bool = False
    sample: int = 3


@dataclass
class SnmpConfig:
    switches: list[str] = field(default_factory=list)
    follow_lldp: bool = True
    max_switches: int = 16


@dataclass
class ReportConfig:
    every: str = "no"  # one of schedule.EVERY
    hour: int = 8
    weekday: int = 0  # 0 = Monday
    to: list[str] = field(default_factory=list)


@dataclass
class MonitorConfig:
    path: Path | None = None
    site: SiteConfig = field(default_factory=SiteConfig)
    interval: int = 300
    ports: bool = True
    names: bool = True
    upnp: bool = True
    language: str = "en"
    on_new: bool = True
    on_offline: str = "known"
    offline_after: int = 2
    telegram_chat: str = ""
    email: EmailConfig = field(default_factory=EmailConfig)
    webhook_url: str = ""
    router: RouterConfig = field(default_factory=RouterConfig)
    history_path: Path | None = None
    retain_days: int = 90
    central_url: str = ""
    central_ca: str = ""
    syslog: SyslogConfig = field(default_factory=SyslogConfig)
    snmp: SnmpConfig = field(default_factory=SnmpConfig)
    sensors: list[Sensor] = field(default_factory=list)
    report: ReportConfig = field(default_factory=ReportConfig)

    def history_file(self) -> Path:
        return self.history_path or (config_dir() / "history.db")


def default_path() -> Path:
    return config_dir() / "monitor.ini"


def write_sample(path: Path) -> bool:
    """Write the sample config. Returns False if the file already exists (it is never overwritten)."""
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(SAMPLE, encoding="utf-8")
    return True


def _bool(sec: configparser.SectionProxy, key: str, default: bool) -> bool:
    try:
        return sec.getboolean(key, fallback=default)
    except ValueError as exc:
        raise ConfigError(f"[{sec.name}] {key}: expected yes or no") from exc


def _int(sec: configparser.SectionProxy, key: str, default: int, lo: int, hi: int) -> int:
    raw = sec.get(key, fallback="").strip()
    if not raw:
        return default
    try:
        val = int(raw)
    except ValueError as exc:
        raise ConfigError(f"[{sec.name}] {key}: expected a whole number") from exc
    if not lo <= val <= hi:
        raise ConfigError(f"[{sec.name}] {key}: must be between {lo} and {hi}")
    return val


def parse(text: str, path: Path | None = None) -> MonitorConfig:
    cp = configparser.ConfigParser(interpolation=None, inline_comment_prefixes=(";",))
    try:
        cp.read_string(text)
    except configparser.Error as exc:
        raise ConfigError(str(exc).splitlines()[0]) from exc
    for name in (
        "site",
        "scan",
        "alerts",
        "telegram",
        "email",
        "webhook",
        "syslog",
        "router",
        "central",
        "snmp",
        "report",
        "history",
    ):
        if not cp.has_section(name):
            cp.add_section(name)
    for sec in cp.sections():
        for key in cp[sec]:
            if any(word in key for word in ("password", "token", "secret")):
                raise ConfigError(f"[{sec}] {key}: secrets don't go in the config file, use the environment variable")

    s = cp["site"]
    network = s.get("network", fallback="").strip()
    if network:
        try:
            net = ipaddress.IPv4Network(network, strict=False)
        except ValueError as exc:
            raise ConfigError(f"[site] network: {network!r} is not a valid IPv4 network") from exc
        if not netinfo.is_home_range(net):
            raise ConfigError(f"[site] network: {net} is not a private range (10.x, 172.16-31.x, 192.168.x, 100.64.x)")
        network = str(net)
    cfg = MonitorConfig(path=path)
    cfg.site = SiteConfig(
        name=s.get("name", fallback="").strip() or "Home",
        network=network,
        authorized=_bool(s, "authorized", False),
        authorized_by=s.get("authorized_by", fallback="").strip(),
    )
    sc = cp["scan"]
    cfg.interval = _int(sc, "interval", 300, 30, 86400)
    cfg.ports, cfg.names, cfg.upnp = _bool(sc, "ports", True), _bool(sc, "names", True), _bool(sc, "upnp", True)

    a = cp["alerts"]
    cfg.language = a.get("language", fallback="en").strip() or "en"
    if cfg.language not in ("en", "id"):
        raise ConfigError("[alerts] language: en or id")
    cfg.on_new = _bool(a, "on_new", True)
    cfg.on_offline = (a.get("on_offline", fallback="known").strip() or "known").lower()
    if cfg.on_offline not in ("known", "all", "no"):
        raise ConfigError("[alerts] on_offline: known, all or no")
    cfg.offline_after = _int(a, "offline_after", 2, 1, 100)

    cfg.telegram_chat = cp["telegram"].get("chat_id", fallback="").strip()
    e = cp["email"]
    cfg.email = EmailConfig(
        host=e.get("host", fallback="").strip(),
        port=_int(e, "port", 587, 1, 65535),
        starttls=_bool(e, "starttls", True),
        user=e.get("user", fallback="").strip(),
        sender=e.get("from", fallback="").strip(),
        to=[x.strip() for x in e.get("to", fallback="").split(",") if x.strip()],
    )
    if cfg.email.host and not cfg.email.to:
        raise ConfigError("[email] to: at least one recipient is needed when host is set")
    cfg.webhook_url = cp["webhook"].get("url", fallback="").strip()
    if cfg.webhook_url and not cfg.webhook_url.startswith(("https://", "http://")):
        raise ConfigError("[webhook] url: must start with https:// or http://")

    sy = cp["syslog"]
    cfg.syslog = SyslogConfig(
        host=sy.get("host", fallback="").strip(),
        port=_int(sy, "port", 0, 1, 65535) or 0,
        protocol=(sy.get("protocol", fallback="udp").strip() or "udp").lower(),
        format=(sy.get("format", fallback="rfc5424").strip() or "rfc5424").lower(),
        ca=sy.get("ca", fallback="").strip(),
    )
    if cfg.syslog.protocol not in ("udp", "tcp", "tls"):
        raise ConfigError("[syslog] protocol: udp, tcp or tls")
    if cfg.syslog.format not in ("rfc5424", "cef", "json"):
        raise ConfigError("[syslog] format: rfc5424, cef or json")
    if not cfg.syslog.port:
        cfg.syslog.port = 6514 if cfg.syslog.protocol == "tls" else 514

    r = cp["router"]
    port = r.get("port", fallback="").strip()
    cfg.router = RouterConfig(
        type=r.get("type", fallback="mikrotik").strip() or "mikrotik",
        host=r.get("host", fallback="").strip(),
        user=r.get("user", fallback="wifiwho").strip() or "wifiwho",
        port=_int(r, "port", 0, 1, 65535) if port else None,
        ssl=_bool(r, "ssl", False),
        insecure=_bool(r, "insecure", False),
        sample=_int(r, "sample", 3, 0, 30),
    )
    c = cp["central"]
    cfg.central_url = c.get("url", fallback="").strip()
    cfg.central_ca = c.get("ca", fallback="").strip()
    if cfg.central_url:
        from .central import check_url

        try:
            cfg.central_url = check_url(cfg.central_url)
        except ValueError:
            raise ConfigError("[central] url: must start with https:// (or http://127.0.0.1 through a tunnel)") from None
    sn = cp["snmp"]
    switches: list[str] = []
    for raw in sn.get("switches", fallback="").split(","):
        if not raw.strip():
            continue
        from .snmp import SnmpError, check_host

        try:
            host = check_host(raw)
        except SnmpError:
            raise ConfigError(f"[snmp] switches: {raw.strip()!r} is not a private IPv4 address") from None
        if host not in switches:
            switches.append(host)
    cfg.snmp = SnmpConfig(
        switches=switches[:64],
        follow_lldp=_bool(sn, "follow_lldp", True),
        max_switches=_int(sn, "max_switches", 16, 1, 64),
    )
    cfg.sensors = _sensors(cp)
    rp = cp["report"]
    every = rp.get("email", fallback="no").strip().lower() or "no"
    if every not in EVERY:
        raise ConfigError("[report] email: expected no, daily, weekly or monthly")
    day = rp.get("weekday", fallback="mon").strip().lower()[:3] or "mon"
    if day not in WEEKDAYS:
        raise ConfigError("[report] weekday: expected mon, tue, wed, thu, fri, sat or sun")
    report_to = [a.strip() for a in rp.get("to", fallback="").split(",") if a.strip()]
    if every != "no" and not cfg.email.host:
        raise ConfigError("[report] email: needs [email] host to send the report")
    if every != "no" and not (report_to or cfg.email.to):
        raise ConfigError("[report] email: needs recipients in [report] to or [email] to")
    cfg.report = ReportConfig(every, _int(rp, "hour", 8, 0, 23), WEEKDAYS.index(day), report_to)
    h = cp["history"]
    hp = h.get("path", fallback="").strip()
    cfg.history_path = Path(hp).expanduser() if hp else None
    cfg.retain_days = _int(h, "retain_days", 90, 1, 3650)
    return cfg


def _sensors(cp: configparser.ConfigParser) -> list[Sensor]:
    from .models import safe_text

    out: list[Sensor] = []
    seen: set[str] = set()
    for sec_name in cp.sections():
        if not sec_name.lower().startswith("sensor:"):
            continue
        name = safe_text(sec_name.split(":", 1)[1].strip(), 60)
        if not name:
            raise ConfigError(f"[{sec_name}]: give the sensor a name, e.g. [sensor:Router]")
        if name.lower() in seen:
            raise ConfigError(f"[{sec_name}]: another sensor already has this name")
        seen.add(name.lower())
        sec = cp[sec_name]
        try:
            sensor = make_sensor(
                name,
                sec.get("type", fallback=""),
                sec.get("target", fallback=""),
                port=_int(sec, "port", 0, 1, 65535),
                server=sec.get("server", fallback=""),
                warn_ms=_int(sec, "warn_ms", 500, 1, 60000),
                down_after=_int(sec, "down_after", 3, 1, 20),
                timeout=_int(sec, "timeout", 5, 1, 30),
            )
        except SensorError as exc:
            raise ConfigError(f"[{sec_name}] {exc}") from None
        out.append(sensor)
        if len(out) > MAX_SENSORS:
            raise ConfigError(f"at most {MAX_SENSORS} sensors")
    return out


def load(path: Path) -> MonitorConfig:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"can't read {path}: {exc.strerror or exc}") from exc
    return parse(text, path)


def check_authorized(cfg: MonitorConfig, local_cidr: str) -> str:
    """Return "" when this computer may scan ``local_cidr`` under ``cfg``, otherwise a reason key for i18n."""
    if not cfg.site.authorized:
        return "mon_not_authorized"
    if not cfg.site.network:
        return "mon_no_network"
    if str(ipaddress.IPv4Network(local_cidr, strict=False)) != cfg.site.network:
        return "mon_wrong_network"
    return ""
