"""Command line: ``whos-on-my-wifi`` (short alias: ``wifiwho``)."""

from __future__ import annotations

import argparse
import getpass
import json
import os
import shutil
import subprocess
import sys
import time

from . import APP_NAME, __version__
from .i18n import T, detect_lang
from .models import ScanResult, safe_text
from .monitor import PresenceTracker
from .oui import normalize_mac
from .render import Style, render_evidence, render_summary, render_table, supports_color
from .store import Store

COMMANDS = (
    "scan", "web", "watch", "monitor", "history", "export", "audit", "report", "known", "rooms", "users", "path", "snmp",
    "central", "speedtest", "update-oui", "plugins",
)  # fmt: skip


def _ranged(kind, lo, hi, zero_ok: bool = False):
    """argparse type that refuses values outside [lo, hi] (optionally 0 too) with a clear message."""

    def parse(text: str):
        try:
            val = kind(text)
        except ValueError:
            raise argparse.ArgumentTypeError(f"{text!r} is not a number") from None
        if not (lo <= val <= hi or (zero_ok and val == 0)):
            raise argparse.ArgumentTypeError(f"must be between {lo} and {hi}" + (" (or 0)" if zero_ok else ""))
        return val

    return parse


def _add_scan_args(p: argparse.ArgumentParser) -> None:
    g = p.add_argument_group("scan")
    g.add_argument("--demo", action="store_true", help="show fake demo devices, no scan")
    g.add_argument("--no-ports", action="store_true", help="skip the quick check of common ports")
    g.add_argument("--no-names", action="store_true", help="skip hostname lookups (mDNS / reverse DNS)")
    g.add_argument("--timeout", type=_ranged(float, 0.1, 10), default=1.0, help="ping timeout per host in seconds (default 1)")
    r = p.add_argument_group("router (optional, read-only)")
    r.add_argument("--mikrotik", metavar="HOST", help="read DHCP names and per-device traffic from a MikroTik router")
    r.add_argument("--router", default="mikrotik", help="router plugin to use with --router-host (default mikrotik)")
    r.add_argument("--router-host", metavar="HOST", help="router address for the chosen --router plugin")
    r.add_argument("--router-user", default=os.environ.get("WHOSONMYWIFI_ROUTER_USER", "admin"))
    r.add_argument("--router-port", type=_ranged(int, 1, 65535), help="API port (MikroTik: 8728, or 8729 with --router-ssl)")
    r.add_argument("--router-ssl", action="store_true", help="use the TLS API (MikroTik api-ssl)")
    r.add_argument("--router-insecure", action="store_true", help="accept the router's self-signed TLS certificate")
    r.add_argument("--router-interface", help="interface for the traffic sample (default: auto, usually 'bridge')")
    r.add_argument(
        "--sample",
        type=_ranged(int, 1, 30, zero_ok=True),
        default=3,
        help="seconds of live traffic to sample (default 3, 0 = off)",
    )
    a = p.add_argument_group("AI (optional, off by default)")
    a.add_argument(
        "--ai", metavar="PROVIDER", default=None, help="anthropic | openai | gemini | ollama | command (or set WHOSONMYWIFI_AI)"
    )
    a.add_argument("--ai-model", default=None, help="model name for the AI provider")


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--lang", choices=["en", "id"], default=argparse.SUPPRESS, help="language (default: your system language)"
    )
    common.add_argument("--no-color", action="store_true", default=argparse.SUPPRESS, help="plain output")

    p = argparse.ArgumentParser(
        prog="whos-on-my-wifi",
        description=f"{APP_NAME}: see every device on your own WiFi. Only scans the network you are on.",
        parents=[common],
    )
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="cmd")

    s = sub.add_parser("scan", parents=[common], help="scan your network and print a table (default)")
    _add_scan_args(s)
    s.add_argument("--json", action="store_true", help="print JSON instead of a table")
    s.add_argument("--evidence", action="store_true", help="also show where each fact came from (ARP, ping, router, mDNS...)")

    w = sub.add_parser("web", parents=[common], help="open the live network map in your browser")
    _add_scan_args(w)
    w.add_argument("--port", type=_ranged(int, 1, 65535), default=8787)
    w.add_argument(
        "--interval", type=_ranged(int, 10, 86400, zero_ok=True), default=60, help="rescan every N seconds (0 = only on demand)"
    )
    w.add_argument("--no-open", action="store_true", help="don't open the browser automatically")
    w.add_argument("--notify", action="store_true", help="desktop notification when a new device joins")
    w.add_argument("--business", action="store_true", help="require a login (accounts from `wifiwho users add`)")
    w.add_argument(
        "--lan",
        action="store_true",
        help="open the dashboard to other computers on this network (needs --business, --tls-cert and --tls-key)",
    )
    w.add_argument("--tls-cert", default="", metavar="FILE", help="your HTTPS certificate (PEM) for --lan")
    w.add_argument("--tls-key", default="", metavar="FILE", help="its private key (PEM) for --lan; never logged or copied")
    w.add_argument(
        "--preset",
        choices=["home", "kos", "office"],
        default="home",
        help="kos: rooms view for a boarding house (rooms online, per-room traffic); office: sites view first",
    )

    wa = sub.add_parser("watch", parents=[common], help="keep scanning and alert when a new device joins")
    _add_scan_args(wa)
    wa.add_argument("--interval", type=_ranged(int, 10, 86400), default=120, help="seconds between scans (default 120)")
    wa.add_argument("--notify", action="store_true", help="desktop notification too")
    wa.add_argument(
        "--offline-alert",
        action="store_true",
        help="also alert when a labeled device (e.g. your CCTV) drops off the network, and when it's back",
    )

    mo = sub.add_parser("monitor", parents=[common], help="always-on monitoring with history and alerts (needs a config)")
    mo.add_argument("--config", metavar="FILE", help="config file (default: monitor.ini in the app's config folder)")
    mo.add_argument("--init", action="store_true", help="write a sample config to edit, then exit")
    mo.add_argument("--sample", action="store_true", help="print the sample config (e.g. > config/monitor.ini), then exit")
    mo.add_argument("--once", action="store_true", help="scan once and exit (for cron or a systemd timer)")
    mo.add_argument("--test-alert", action="store_true", help="send one test message to every configured channel")
    mo.add_argument("--send-report", action="store_true", help="email the audit report for the last [report] period now")
    mo.add_argument("--demo", action="store_true", help="use fake demo devices instead of scanning")

    hi = sub.add_parser("history", parents=[common], help="devices and events recorded by the monitor")
    hi.add_argument("what", nargs="?", choices=["devices", "events", "scans"], default="events")
    hi.add_argument("--config", metavar="FILE", help="read the history path from this config")
    hi.add_argument("--days", type=_ranged(float, 0.01, 3650), default=7, help="how far back for events and scans (default 7)")
    hi.add_argument("--json", action="store_true", help="print JSON")

    ex = sub.add_parser("export", parents=[common], help="monitor events for a SIEM (JSON lines, CEF, syslog) or CSV")
    ex.add_argument("--format", choices=["json", "cef", "syslog", "csv"], default="json", help="output format (default json)")
    ex.add_argument(
        "--what", choices=["events", "devices"], default="events", help="csv only: events or devices (default events)"
    )
    ex.add_argument("--days", type=_ranged(float, 0.01, 3650), default=7, help="how far back (default 7)")
    ex.add_argument("--site", default="", help="only this site (central server history)")
    ex.add_argument("--config", metavar="FILE", help="read the history path from this config")
    ex.add_argument("-o", "--output", default="", metavar="FILE", help="write to a file instead of the screen")
    ex.add_argument("--demo", action="store_true", help="export made-up demo history")

    au = sub.add_parser("audit", parents=[common], help="audit report from the monitor's history (PDF or CSV)")
    au.add_argument("--format", choices=["pdf", "csv"], default="pdf", help="pdf (default) or csv (one row per device)")
    au.add_argument("--days", type=_ranged(float, 0.01, 3650), default=30, help="how far back (default 30)")
    au.add_argument("--site", default="", help="only this site (central server history)")
    au.add_argument("--config", metavar="FILE", help="config with the [site] record and history path")
    au.add_argument("-o", "--output", default="", metavar="FILE", help="file name (default network-audit.pdf or .csv)")
    au.add_argument("--demo", action="store_true", help="a report from made-up demo history")

    rp = sub.add_parser("report", parents=[common], help="make a shareable WiFi Report Card (SVG)")
    _add_scan_args(rp)
    rp.add_argument("-o", "--output", default=None, help="file name (default wifi-report-card.svg)")
    rp.add_argument("--story", action="store_true", help="1080x1920 story size for Instagram / TikTok / WhatsApp")

    sp = sub.add_parser("speedtest", parents=[common], help="test your internet speed and keep a history")
    sp.add_argument("--history", action="store_true", help="only show past results, don't run a test")
    sp.add_argument("--seconds", type=_ranged(float, 0.2, 60), default=6.0, help="download time budget in seconds (default 6)")
    sp.add_argument("--json", action="store_true", help="print the result as JSON")

    us = sub.add_parser("users", parents=[common], help="accounts for the business-mode dashboard login")
    us.add_argument("action", choices=["list", "add", "remove", "passwd", "role", "audit"])
    us.add_argument("name", nargs="?", help="user name (lowercase letters, digits, . _ -)")
    us.add_argument("--role", choices=["admin", "viewer"], help="admin can name devices; viewer only looks")
    us.add_argument("--password-stdin", action="store_true", help="read the password from the first line of stdin")
    us.add_argument("--limit", type=_ranged(int, 1, 10000), default=50, help="audit: how many recent entries")

    k = sub.add_parser("known", parents=[common], help="label the devices you recognize")
    ksub = k.add_subparsers(dest="kcmd")
    ksub.add_parser("list", parents=[common])
    ka = ksub.add_parser("add", parents=[common])
    ka.add_argument("mac")
    ka.add_argument("name", nargs="+")
    kr = ksub.add_parser("remove", parents=[common])
    kr.add_argument("mac")

    ro = sub.add_parser("rooms", parents=[common], help="kos preset: which room each device belongs to")
    ro.add_argument("action", nargs="?", choices=["list", "set", "remove"], default="list")
    ro.add_argument("mac", nargs="?")
    ro.add_argument("room", nargs="*")

    pa = sub.add_parser("path", parents=[common], help="trace the first hops to the internet (router, ISP modem/ONT, ISP)")
    pa.add_argument("--json", action="store_true", help="print JSON")
    pa.add_argument("--demo", action="store_true", help="show a made-up example path")

    sn = sub.add_parser("snmp", parents=[common], help="read-only: a switch's LLDP neighbours and which port each device is on")
    sn.add_argument("host", nargs="?", default="", help="the switch's private IPv4 address")
    sn.add_argument("--json", action="store_true", help="print JSON")
    sn.add_argument("--demo", action="store_true", help="show a made-up switch")

    ce = sub.add_parser("central", parents=[common], help="multi-site: receive scans from each site's monitor")
    ce.add_argument("action", choices=["serve", "add", "rotate", "remove", "list"])
    ce.add_argument("site", nargs="*", help="site name, as the dashboard should show it")
    ce.add_argument("--port", type=_ranged(int, 1, 65535), default=8790)
    ce.add_argument(
        "--lan", action="store_true", help="listen on this computer's private address (needs --tls-cert and --tls-key)"
    )
    ce.add_argument("--tls-cert", default="", metavar="FILE", help="HTTPS certificate (PEM) for --lan")
    ce.add_argument("--tls-key", default="", metavar="FILE", help="its private key (PEM); never logged or copied")
    ce.add_argument("--history", default="", metavar="FILE", help="history database to write (default: the monitor's)")

    sub.add_parser("update-oui", parents=[common], help="download the latest vendor list from IEEE")
    sub.add_parser("plugins", parents=[common], help="list router plugins")
    return p


# --- helpers ---------------------------------------------------------------


def make_router(args, lan):
    host = args.mikrotik or args.router_host
    if not host:
        return None
    from .routers import get

    name = "mikrotik" if args.mikrotik else args.router
    password = os.environ.get("WHOSONMYWIFI_ROUTER_PASSWORD")
    if password is None:
        if not sys.stdin.isatty():
            raise SystemExit("set WHOSONMYWIFI_ROUTER_PASSWORD to use the router API non-interactively")
        password = getpass.getpass(T(args.lang)("mikrotik_password", user=args.router_user, host=host))
    return get(name)(
        host,
        args.router_user,
        password,
        port=args.router_port,
        ssl=args.router_ssl,
        insecure=args.router_insecure,
        interface=args.router_interface,
        lan=lan,
    )


def make_scanner(args, t: T, store: Store | None, quiet: bool = False):
    """Return a zero-arg function that performs one scan."""
    if args.demo:
        from .demo import demo_result

        return lambda: demo_result(args.lang, preset=getattr(args, "preset", "home"))

    from . import netinfo
    from .scan import ScanOptions, run_scan

    local = netinfo.detect()
    if local is None:
        raise SystemExit(t("no_network"))
    if not netinfo.is_home_range(local.network):
        raise SystemExit(t("not_private", net=local.cidr))
    notes = []
    if local.clamped_from:
        notes.append(t("too_big", net=local.clamped_from, small=local.cidr))
    from .ai import resolve_provider

    try:
        provider = resolve_provider(args.ai)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    if provider and not quiet:
        print(t("ai_on", provider=provider), file=sys.stderr)
    router = make_router(args, local.network)
    opts = ScanOptions(
        ports=not args.no_ports,
        names=not args.no_names,
        ping_timeout=args.timeout,
        router=router,
        router_sample=args.sample,
        ai_provider=provider,
        ai_model=args.ai_model,
        lang=args.lang,
        notes=notes,
    )

    def once() -> ScanResult:
        if not quiet:
            print(t("scanning", net=local.cidr), file=sys.stderr)
        return run_scan(opts, store, local)

    return once


def notify(title: str, body: str) -> None:
    try:
        # Device names come from the network, so they're passed as data (argv / environment), never spliced
        # into a script where quotes or $(...) could run code.
        if sys.platform == "darwin":
            script = [
                "-e",
                "on run argv",
                "-e",
                "display notification (item 2 of argv) with title (item 1 of argv)",
                "-e",
                "end run",
            ]
            # Title first: it is our app name, so the first argument never starts with "-" and is never read as an option.
            subprocess.run(["osascript", *script, title, body], timeout=5, check=False)
        elif sys.platform.startswith("linux") and shutil.which("notify-send"):
            subprocess.run(["notify-send", "--", title, body], timeout=5, check=False)
        elif sys.platform == "win32":
            ps = (
                "[reflection.assembly]::loadwithpartialname('System.Windows.Forms') | Out-Null;"
                "$n=New-Object System.Windows.Forms.NotifyIcon;$n.Icon=[System.Drawing.SystemIcons]::Information;"
                "$n.Visible=$true;$n.ShowBalloonTip(8000,$env:WIFIWHO_TITLE,$env:WIFIWHO_BODY,'Warning');Start-Sleep 9"
            )
            env = {**os.environ, "WIFIWHO_TITLE": title, "WIFIWHO_BODY": body}
            subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], env=env)
    except Exception:
        pass


def _new_device_line(d, t: T) -> str:
    name = d.display_name or d.vendor or t("t_unknown")
    return f"{name} · {d.ip} · {t.type_label(d.device_type)} · {d.mac}"


# --- commands --------------------------------------------------------------


def cmd_scan(args, t: T) -> int:
    store = None if args.demo else Store()
    res = make_scanner(args, t, store, quiet=args.json)()
    if args.json:
        print(json.dumps(res.to_dict(), indent=2, ensure_ascii=False))
        return 0
    color = False if args.no_color else None
    st = Style(supports_color() if color is None else False)
    if res.demo:
        print(st.dim(t("demo_note")))
    print()
    print(render_table(res, t, color=color))
    print()
    print(t("scan_done", n=len(res.devices), secs=res.duration))
    print(render_summary(res, t, color=color))
    if getattr(args, "evidence", False):
        print()
        print(render_evidence(res, t, color=color))
    return 0


def cmd_web(args, t: T) -> int:
    from .web import Dashboard, serve

    store = None if args.demo else Store()
    scan = make_scanner(args, t, store, quiet=False)

    def on_new(devs):
        for d in devs:
            line = _new_device_line(d, t)
            print("🚨 " + t("status_new") + ": " + line, file=sys.stderr)
            if args.notify:
                notify(APP_NAME, line)

    if args.lan and not args.business:
        raise SystemExit(t("lan_needs_business"))
    if args.lan and not (args.tls_cert and args.tls_key):
        raise SystemExit(t("lan_needs_tls"))
    users = None
    if args.business:
        from .auth import UserStore, audit, users_path

        try:
            users = UserStore()
        except ValueError:
            raise SystemExit(t("users_file_bad", path=str(users_path()))) from None
        if not users.admins():
            raise SystemExit(t("business_no_admin"))
        audit("dashboard_started", client="local", port=args.port)
    topo_fn, topo_note = _topology_source(args)
    dash = Dashboard(
        scan,
        store,
        args.lang if args.lang_explicit else None,
        interval=args.interval,
        on_new=on_new,
        users=users,
        history_fn=_history_source(args),
        sites_fn=_sites_source(args),
        path_fn=_path_demo if args.demo else _trace,
        identify_fn=_identify_demo if args.demo else _identify,
        preset=args.preset,
        extra_rooms=_demo_rooms(args),
        ping=_pingwatch(args),
        topology_fn=topo_fn,
        topology_note=topo_note,
        sensors_fn=_sensors_source(args),
        metrics_fn=_metrics_source(args),
        site_name=_site_name(args),
        metrics_token=_metrics_token(t),
    )
    try:
        if args.lan:
            from .netinfo import local_ip
            from .web import LanError, lan_server

            try:
                httpd, url = lan_server(dash, local_ip(), args.port, args.tls_cert, args.tls_key)
            except LanError as exc:
                raise SystemExit(t(exc.args[0])) from None
            from .auth import audit

            audit("dashboard_lan", client="local", port=args.port)
        else:
            httpd, url = serve(dash, port=args.port, open_browser=not args.no_open)
    except OSError as exc:
        raise SystemExit(f"port {args.port}: {exc}") from exc
    print(t("dashboard_at", url=url))
    if users is not None:
        print(t("business_on", n=len(users.users)))
    if args.lan:
        print(t("lan_on"))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


def _topology_source(args):
    """The Topology view's reader and, when it's off, why: made-up switches with --demo, otherwise the switches in
    monitor.ini [snmp] (read-only SNMP, community from the environment, only when someone opens the view)."""
    if args.demo:
        from .demo import demo_topology

        return (lambda: demo_topology(args.lang)), ""
    from . import config as cfgmod
    from . import netinfo, snmp, topology

    try:
        cfg = cfgmod.load(cfgmod.default_path()) if cfgmod.default_path().exists() else cfgmod.MonitorConfig()
    except cfgmod.ConfigError:
        return None, "config_error"
    switches = cfg.snmp.switches
    if not switches:
        return None, "not_configured"
    try:
        community = snmp.community_from_env()
    except snmp.SnmpError:
        return None, "no_community"
    local = netinfo.detect()
    nets = topology.allowed_networks(cfg.site.network, str(local.network) if local else "", switches)

    def read() -> list[dict]:
        return topology.crawl(
            switches,
            lambda host: snmp.read_switch(host, community),
            nets,
            follow=cfg.snmp.follow_lldp,
            max_switches=cfg.snmp.max_switches,
        )

    return read, ""


def _sensors_source(args):
    """What the dashboard's Sensors card reads: each sensor's latest check from the monitor's history file (read per
    request, only if the file exists), or made-up checks in --demo. None when there's no history file to read."""
    if args.demo:
        from .demo import demo_db

        cache: dict = {}

        def demo() -> list[dict]:
            if "rows" not in cache or time.time() - cache["at"] > 300:
                hist = demo_db(args.lang, hours=24)
                cache["rows"], cache["at"] = hist.latest_sensors(), time.time()
                hist.close()
            return cache["rows"]

        return demo
    from . import config as cfgmod
    from .history import History

    try:
        cfg = cfgmod.load(cfgmod.default_path()) if cfgmod.default_path().exists() else cfgmod.MonitorConfig()
    except cfgmod.ConfigError:
        cfg = cfgmod.MonitorConfig()
    db = cfg.history_file()

    def read() -> list[dict] | None:
        if not db.exists():
            return None
        hist = History(db)
        try:
            return hist.latest_sensors()
        finally:
            hist.close()

    return read


def _site_name(args) -> str:
    """The site label of the dashboard's own scan in /metrics: [site] name from monitor.ini, else "local"."""
    if args.demo:
        return "demo"
    from . import config as cfgmod

    try:
        return cfgmod.load(cfgmod.default_path()).site.name if cfgmod.default_path().exists() else "local"
    except cfgmod.ConfigError:
        return "local"


def _metrics_token(t: T) -> str:
    """Bearer token for Prometheus in business mode, from WHOSONMYWIFI_METRICS_TOKEN. Short tokens are ignored."""
    token = os.environ.get("WHOSONMYWIFI_METRICS_TOKEN", "").strip()
    if token and len(token) < 24:
        print(t("metrics_short_token"), file=sys.stderr)
        return ""
    return token


def _metrics_source(args):
    """What /metrics reads from the monitor's history: (latest scan per site, latest check per sensor), read per
    scrape and only if the history file exists. Made-up history in --demo."""
    if args.demo:
        from .demo import demo_db

        cache: dict = {}

        def demo() -> tuple[list[dict], list[dict]]:
            if "v" not in cache or time.time() - cache["at"] > 300:
                hist = demo_db(args.lang, hours=24, preset=args.preset)
                cache["v"], cache["at"] = (hist.latest_scans(), hist.latest_sensors()), time.time()
                hist.close()
            return cache["v"]

        return demo
    from . import config as cfgmod
    from .history import History

    try:
        cfg = cfgmod.load(cfgmod.default_path()) if cfgmod.default_path().exists() else cfgmod.MonitorConfig()
    except cfgmod.ConfigError:
        cfg = cfgmod.MonitorConfig()
    db = cfg.history_file()

    def read() -> tuple[list[dict], list[dict]] | None:
        if not db.exists():
            return None
        hist = History(db)
        try:
            return hist.latest_scans(), hist.latest_sensors()
        finally:
            hist.close()

    return read


def _pingwatch(args):
    """Live ping for the Path view: made-up numbers with --demo, otherwise the real thing (runs only when asked)."""
    if args.demo:
        from .demo import demo_pingwatch

        return demo_pingwatch()
    from .pingwatch import PingWatch

    return PingWatch()


def _demo_rooms(args) -> tuple[str, ...]:
    if not (args.demo and args.preset == "kos"):
        return ()
    from .demo import DEMO_EMPTY_ROOMS, room_name

    return tuple(room_name(n, args.lang) for n in DEMO_EMPTY_ROOMS)


def _sites_source(args):
    """The Sites view: one row per site in the history file, shown when it holds more than one site (a central
    server's), or made-up sites with --demo --preset office."""
    if args.demo:
        if args.preset != "office":
            return None
        from .demo import demo_db

        cache: dict[int, list] = {}

        def demo(hours: int) -> list:
            h = min(hours, 24)
            if h not in cache:
                hist = demo_db(args.lang, hours=24, preset="office")
                cache[h] = hist.sites(time.time() - h * 3600)
                hist.close()
            return cache[h]

        return demo
    from . import config as cfgmod
    from .history import History

    try:
        cfg = cfgmod.load(cfgmod.default_path()) if cfgmod.default_path().exists() else cfgmod.MonitorConfig()
        db = cfg.history_file()
    except cfgmod.ConfigError:
        db = cfgmod.MonitorConfig().history_file()

    def read(hours: int) -> list | None:
        if not db.exists():
            return None
        hist = History(db)
        try:
            rows = hist.sites(time.time() - hours * 3600)
        finally:
            hist.close()
        return rows if len(rows) > 1 else None

    return read


def _history_source(args):
    """What the dashboard's History view reads: the monitor's history file (read per request, only if it exists),
    or a made-up day in --demo."""
    if args.demo:
        from .demo import demo_history

        cache: dict[tuple, dict] = {}

        def demo(hours: int, site: str = "") -> dict:
            key = (min(hours, 24), site)
            if key not in cache:
                cache[key] = demo_history(args.lang, hours=key[0], preset=args.preset, site=site)
            return cache[key]

        return demo
    from . import config as cfgmod
    from .history import History

    try:
        cfg = cfgmod.load(cfgmod.default_path()) if cfgmod.default_path().exists() else cfgmod.MonitorConfig()
        db = cfg.history_file()
    except cfgmod.ConfigError:
        db = cfgmod.MonitorConfig().history_file()

    def read(hours: int, site: str = "") -> dict | None:
        if not db.exists():
            return None
        hist = History(db)
        try:
            return hist.overview(time.time() - hours * 3600, site=site or None)
        finally:
            hist.close()

    return read


def cmd_watch(args, t: T) -> int:
    store = None if args.demo else Store()
    scan = make_scanner(args, t, store, quiet=True)
    st = Style(False if args.no_color else supports_color())
    seen: set[str] = set()
    first = True
    presence = PresenceTracker()
    if args.offline_alert and store is not None:
        print(st.dim(t("watch_offline_on", n=len(store.known))))
    try:
        while True:
            res = scan()
            stamp = time.strftime("%H:%M:%S")
            current = {d.mac or d.ip for d in res.devices}
            fresh = [d for d in res.devices if (d.mac or d.ip) not in seen and (not first or d.is_new)]
            if first:
                print(st.dim(f"[{stamp}] {t('scan_done', n=len(res.devices), secs=res.duration)}"))
            for d in fresh:
                line = _new_device_line(d, t)
                print(st.red(f"[{stamp}] 🚨 {t('status_new')}: {line}") + "\a")
                if args.notify:
                    notify(APP_NAME, line)
            if args.offline_alert and store is not None:
                watched = set(store.known)
                went, back = presence.update({d.mac.lower() for d in res.devices if d.mac}, watched)
                for mac in went:
                    line = t("went_offline", name=store.known.get(mac, mac))
                    print(st.yellow(f"[{stamp}] 📴 {line}") + "\a")
                    if args.notify:
                        notify(APP_NAME, line)
                for mac in back:
                    line = t("online_again", name=store.known.get(mac, mac))
                    print(st.green(f"[{stamp}] ✅ {line}"))
                    if args.notify:
                        notify(APP_NAME, line)
            seen |= current
            first = False
            if args.demo:
                return 0
            time.sleep(max(10, args.interval))
    except KeyboardInterrupt:
        return 0


def _load_config(args, t: T):
    from pathlib import Path

    from . import config as cfgmod

    path = Path(args.config).expanduser() if getattr(args, "config", None) else cfgmod.default_path()
    try:
        return path, cfgmod.load(path)
    except cfgmod.ConfigError as exc:
        hint = "" if path.exists() else "\n" + t("cfg_missing", path=path)
        raise SystemExit(t("cfg_error", path=path, err=exc) + hint) from None


def _monitor_scanner(cfg, t: T, store: Store, demo: bool):
    if demo:
        from .demo import demo_result

        return lambda: demo_result(cfg.language)
    from . import config as cfgmod
    from . import netinfo
    from .scan import ScanOptions, run_scan

    local = netinfo.detect()
    if local is None:
        raise SystemExit(t("no_network"))
    if not netinfo.is_home_range(local.network):
        raise SystemExit(t("not_private", net=local.cidr))
    problem = cfgmod.check_authorized(cfg, local.cidr)
    if problem:
        raise SystemExit(t(problem, path=cfg.path, net=local.cidr, expected=cfg.site.network))
    router = None
    if cfg.router.host:
        from .routers import get

        password = os.environ.get(cfgmod.SECRET_ENV["router"])
        if password is None:
            raise SystemExit(t("cfg_router_password", env=cfgmod.SECRET_ENV["router"]))
        r = cfg.router
        router = get(r.type)(
            r.host, r.user, password, port=r.port, ssl=r.ssl, insecure=r.insecure, interface=None, lan=local.network
        )
    opts = ScanOptions(
        ports=cfg.ports,
        names=cfg.names,
        upnp=cfg.upnp,
        router=router,
        router_sample=cfg.router.sample,
        lang=cfg.language,
    )
    return lambda: run_scan(opts, store, local)


def cmd_monitor(args, t: T) -> int:
    from pathlib import Path

    from . import alerts
    from . import config as cfgmod
    from .history import History
    from .monitor import Monitor

    if args.sample:
        sys.stdout.write(cfgmod.SAMPLE)
        return 0
    if args.init:
        path = Path(args.config).expanduser() if args.config else cfgmod.default_path()
        if not cfgmod.write_sample(path):
            print(t("cfg_exists", path=path), file=sys.stderr)
            return 1
        print(t("cfg_written", path=path))
        return 0
    path, cfg = _load_config(args, t)
    t = T(cfg.language)
    channels, problems = alerts.channels_from_config(cfg)
    for p in problems:
        print(t("alert_missing_secret", what=p), file=sys.stderr)
    if args.test_alert:
        if not channels:
            print(t("alert_none"), file=sys.stderr)
            return 1
        ok, failed = alerts.deliver(
            channels,
            t("alert_test_subject", site=cfg.site.name),
            t("alert_test", site=cfg.site.name),
            {"test": True, "site": cfg.site.name},
        )
        for name in ok:
            print(t("alert_sent", channel=name))
        for name, err in failed.items():
            print(t("alert_failed", channel=name, err=err), file=sys.stderr)
        return 0 if not failed else 1
    # Demo runs keep their own files, so fake devices never mix into a real site's history.
    db = cfg.history_file()
    if args.demo:
        db = db.with_name(db.stem + "-demo" + db.suffix)
    store = Store(db.with_suffix(".state.json")) if args.demo else Store()
    scan = _monitor_scanner(cfg, t, store, args.demo)
    hist = History(db)

    def log(line: str) -> None:
        print(line, flush=True)

    reporter = None
    if cfg.central_url:
        import os

        from .central import AGENT_ENV, Reporter

        token = os.environ.get(AGENT_ENV, "")
        if not token:
            print(t("agent_no_token", env=AGENT_ENV), file=sys.stderr)
        else:
            try:
                reporter = Reporter(cfg.central_url, token, cfg.central_ca)
            except (OSError, ValueError):
                raise SystemExit(t("agent_bad_ca", path=cfg.central_ca)) from None
    mon = Monitor(cfg, scan, hist, channels, known=lambda: store.known, log=log, demo=args.demo, reporter=reporter)
    if args.demo:
        from .demo import demo_check, demo_sensors

        mon.check = demo_check()  # demo sensors never touch the network
        if not cfg.sensors:
            cfg.sensors = demo_sensors(cfg.language)
    email = next((c for c in channels if isinstance(c, alerts.Email)), None)
    if email is not None:
        rcpt = cfg.report.to or None
        mon.send_report = lambda subject, text, name, pdf: email.send_file(subject, text, name, pdf, rcpt)
    elif cfg.report.every != "no" or args.send_report:
        print(t("report_no_email"), file=sys.stderr)
    if args.send_report:
        if mon.send_report is None:
            return 1
        from . import schedule

        every = cfg.report.every if cfg.report.every != "no" else "weekly"
        now = time.time()
        subject, text, name, pdf = mon.build_report(now - schedule.DAYS[every] * 86400, now)
        try:
            mon.send_report(subject, text, name, pdf)
        except alerts.AlertError as exc:
            print(t("report_failed", err=exc), file=sys.stderr)
            return 1
        print(t("report_sent", to=", ".join(cfg.report.to or cfg.email.to)))
        return 0
    names = ", ".join(c.name for c in channels) or t("mon_no_channels")
    print(t("mon_started", site=cfg.site.name, net=cfg.site.network or "-", secs=cfg.interval, channels=names))
    if args.demo:
        print(t("demo_note"))
    if args.once or args.demo:
        mon.run_once()
        return 0
    try:
        mon.run_forever()
    except KeyboardInterrupt:
        pass
    return 0


def cmd_history(args, t: T) -> int:
    from pathlib import Path

    from . import config as cfgmod
    from .history import History

    if args.config or cfgmod.default_path().exists():
        _, cfg = _load_config(args, t)
        db = cfg.history_file()
    else:
        db = cfgmod.MonitorConfig().history_file()
    if not Path(db).exists():
        print(t("hist_empty"))
        return 0
    hist = History(db)
    since = time.time() - args.days * 86400
    if args.what == "devices":
        rows = hist.devices()
    elif args.what == "scans":
        rows = hist.scans(since)
    else:
        rows = [e.to_dict() for e in hist.events(since)]
    if args.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
        return 0
    if not rows:
        print(t("hist_empty"))
        return 0

    def stamp(ts) -> str:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(float(ts)))

    for r in rows:
        if args.what == "devices":
            print(
                f"{stamp(r['first_seen'])} → {stamp(r['last_seen'])}  {r['mac']:17}  {r['last_ip']:15}  {r['last_name'] or r['vendor'] or '-'}"
            )
        elif args.what == "scans":
            demo = "  [demo]" if r["demo"] else ""
            print(f"{stamp(r['started'])}  {r['site']}  {r['network']}  {t('hist_scan_devices', n=r['devices'])}{demo}")
        else:
            sent = f"  → {r['delivered']}" if r["delivered"] else ""
            print(f"{stamp(r['ts'])}  {t('ev_' + r['kind']):<14} {r['name'] or '-'}  {r['ip']}  {r['mac']}{sent}")
    return 0


def _open_history(args, t: T):
    """(History or None, [site] record) for export and audit. Demo history is made up and in memory."""
    from pathlib import Path

    from . import config as cfgmod
    from .history import History

    if args.demo:
        from .demo import demo_db

        return demo_db(args.lang, hours=24, preset="office"), {}
    record: dict = {}
    if args.config or cfgmod.default_path().exists():
        _, cfg = _load_config(args, t)
        db = cfg.history_file()
        record = {"authorized": cfg.site.authorized, "authorized_by": cfg.site.authorized_by, "network": cfg.site.network}
    else:
        db = cfgmod.MonitorConfig().history_file()
    if not Path(db).exists():
        return None, record
    return History(db), record


def _write_private(path: str, data: bytes) -> None:
    """Write a report that names devices: readable by this user only, like the history file itself."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    if hasattr(os, "fchmod"):
        os.fchmod(fd, 0o600)  # also when the file was already there with a wider mode
    with os.fdopen(fd, "wb") as f:
        f.write(data)


def cmd_export(args, t: T) -> int:
    from . import siem
    from .auditreport import collect, to_csv

    hist, _ = _open_history(args, t)
    if hist is None:
        print(t("hist_empty"), file=sys.stderr)
        return 1
    since = time.time() - args.days * 86400
    site = args.site or None
    if args.format == "csv":
        data = collect(hist, since, site=site)
        empty = not data["devices"] if args.what == "devices" else not data["events"]
        text = to_csv(data, args.what)
    else:
        events = [e.to_dict() for e in hist.events(since, site=site, limit=1_000_000)]
        demo = bool(args.demo or hist.db.execute("SELECT MAX(demo) FROM scans WHERE started >= ?", (since,)).fetchone()[0])
        empty = not events
        text = "".join(
            line + "\n" for line in siem.export_lines(events, "rfc5424" if args.format == "syslog" else args.format, demo)
        )
    hist.close()
    if empty:
        print(t("export_none"), file=sys.stderr)
    if args.output:
        _write_private(args.output, text.encode("utf-8"))
        print(t("audit_written", path=args.output), file=sys.stderr)
    else:
        sys.stdout.write(text)
    return 0


def cmd_audit(args, t: T) -> int:
    from .auditreport import collect, to_csv, to_pdf

    hist, record = _open_history(args, t)
    if hist is None:
        print(t("hist_empty"), file=sys.stderr)
        return 1
    data = collect(hist, time.time() - args.days * 86400, site=args.site or None)
    hist.close()
    if args.demo:
        data["demo"] = True
    out = args.output or ("network-audit.csv" if args.format == "csv" else "network-audit.pdf")
    body = to_csv(data, "devices").encode("utf-8-sig") if args.format == "csv" else to_pdf(data, t, record)
    _write_private(out, body)
    print(t("audit_written", path=out))
    return 0


def cmd_report(args, t: T) -> int:
    from .report import report_svg

    store = None if args.demo else Store()
    res = make_scanner(args, t, store)()
    output = args.output or ("wifi-report-story.svg" if args.story else "wifi-report-card.svg")
    with open(output, "w", encoding="utf-8") as f:
        f.write(report_svg(res, t, story=args.story))
    print(output)
    return 0


def cmd_speedtest(args, t: T) -> int:
    from . import speedtest as sp

    st = Style(False if args.no_color else supports_color())
    if not args.history:
        base = sp.server()
        if not args.json:
            print(st.dim(t("speed_running", server=sp.server_name(base), secs=round(args.seconds * 5 / 3 + 1))), file=sys.stderr)
        try:
            result = sp.run(base, seconds=args.seconds)
        except Exception as exc:  # network errors, server down, proxy...
            print(t("speed_failed", err=exc), file=sys.stderr)
            return 1
        rows = sp.save_result(result)
        if args.json:
            print(json.dumps(result, indent=2))
            return 0
        line = t("speed_result", down=sp.fmt_mbps(result["down_bps"]), up=sp.fmt_mbps(result["up_bps"]), ping=result["ping_ms"])
        print(st.bold(line))
    else:
        rows = sp.load_history()
        if args.json:
            print(json.dumps(rows, indent=2))
            return 0
        if not rows:
            print(t("speed_none"))
            return 0
        for r in rows[-10:]:
            stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(r.get("time", 0)))
            down, up = sp.fmt_mbps(r.get("down_bps")), sp.fmt_mbps(r.get("up_bps"))
            print(f"{stamp}  ↓ {down:>11}  ↑ {up:>11}  {r.get('ping_ms', '-')} ms")
    last = rows[-20:]
    downs = [r["down_bps"] for r in last]
    if len(downs) > 1:
        avg = sp.fmt_mbps(sum(downs) / len(downs))
        print(st.dim(t("speed_history", n=len(downs), spark=sp.sparkline(downs), avg=avg)))
    if not args.history:
        print(st.dim(t("speed_privacy", server=last[-1].get("server", ""))))
    return 0


def cmd_known(args, t: T) -> int:
    store = Store()
    if args.kcmd == "add":
        try:
            mac = normalize_mac(args.mac)
        except ValueError:
            print(t("bad_mac", mac=args.mac), file=sys.stderr)
            return 2
        name = " ".join(args.name)
        store.add_known(mac, name)
        store.save()
        print(t("known_added", mac=mac, name=name))
        return 0
    if args.kcmd == "remove":
        try:
            mac = normalize_mac(args.mac)
        except ValueError:
            print(t("bad_mac", mac=args.mac), file=sys.stderr)
            return 2
        ok = store.remove_known(mac)
        store.save()
        print(t("known_removed", mac=mac) if ok else t("known_missing", mac=mac))
        return 0
    if not store.known:
        print(t("known_empty"))
    for mac, name in sorted(store.known.items(), key=lambda kv: kv[1].lower()):
        print(f"{mac}  {name}")
    return 0


def cmd_rooms(args, t: T) -> int:
    store = Store()
    if args.action in ("set", "remove"):
        try:
            mac = normalize_mac(args.mac or "")
        except ValueError:
            print(t("bad_mac", mac=args.mac or ""), file=sys.stderr)
            return 2
        room = safe_text(" ".join(args.room), 40) if args.action == "set" else ""
        if args.action == "set" and not room:
            print(t("room_need_name"), file=sys.stderr)
            return 2
        store.set_room(mac, room)
        store.save()
        print(t("room_set", mac=mac, room=room) if room else t("room_removed", mac=mac))
        return 0
    if not store.rooms:
        print(t("rooms_empty"))
        return 0
    by_room: dict[str, list[str]] = {}
    for mac, room in store.rooms.items():
        by_room.setdefault(room, []).append(mac)
    for room in sorted(by_room, key=lambda r: (len(r), r.lower())):
        names = [store.label_for(m) or m for m in sorted(by_room[room])]
        print(f"{room}: {', '.join(names)}")
    return 0


def _path_demo(gateway: str = "") -> dict:
    """A made-up path for --demo and screenshots: documentation and private addresses only."""
    hops = [("192.168.88.1", 0.6, "router"), ("192.168.1.1", 1.9, "lan"), ("", None, "none"), ("203.0.113.9", 9.4, "isp")]
    return {
        "hops": [{"n": i + 1, "ip": ip, "rtt_ms": rtt, "kind": kind} for i, (ip, rtt, kind) in enumerate(hops)],
        "tool": "traceroute",
        "error": "",
        "at": time.time(),
        "max": 4,
        "demo": True,
    }


def _identify(ip: str, dev=None) -> dict:
    """Which box is at ``ip``: read-only, from its own web page and what the scan knows. See ontdetect."""
    from . import ontdetect

    found = ontdetect.detect(
        ip, vendor=dev.vendor if dev else "", name=dev.hostname if dev else "", upnp=dev.model if dev else ""
    )
    return found.to_dict()


def _identify_demo(ip: str, dev=None) -> dict:
    """Made-up answers for --demo: the router names itself, the ONT shows its model and firmware on its login page."""
    from . import ontdetect

    if ip.endswith(".1") and ip.startswith("192.168.88."):
        found = ontdetect.identify({}, vendor="Routerboard.com", name="MikroTik-hAP")
    else:
        found = ontdetect.identify(
            ontdetect.page_facts("Mini web server 1.0 ZTE corp 2005.", "<title>F670L</title>Software Version: V9.0.11P1N12")
        )
    return dict(found.to_dict(), demo=True)


def _trace(gateway: str) -> dict:
    from . import netpath

    return netpath.trace(gateway).to_dict()


def cmd_path(args, t: T) -> int:
    from . import netinfo, netpath

    if args.demo:
        res = _path_demo()
    else:
        local = netinfo.detect()
        if local is None:
            print(t("no_network"), file=sys.stderr)
            return 1
        res = _trace(local.gateway)
    from .ontdetect import boxes

    ident = _identify_demo if args.demo else _identify
    for h in boxes(res["hops"]):
        h["device"] = ident(h["ip"])
    if args.json:
        print(json.dumps(res, indent=2))
        return 0 if not res["error"] else 1
    if res["error"]:
        print(t(res["error"]), file=sys.stderr)
        return 1
    print(t("path_title", n=res["max"]) + (f"  [{t('demo_badge')}]" if res.get("demo") else ""))
    for h in res["hops"]:
        rtt = f"{h['rtt_ms']:g} ms" if h["rtt_ms"] is not None else "-"
        print(f"  {h['n']}  {h['ip'] or '*':<15}  {rtt:>9}  {t('hop_' + h['kind'])}")
        if "device" in h:
            print("     " + _device_line(h["device"], t))
    print(t("path_note", target=netpath.TARGET, n=res["max"]))
    return 0


def _device_line(d: dict, t: T) -> str:
    if not d.get("detected"):
        return t("ont_none")
    what = " ".join(x for x in (d.get("brand"), d.get("model")) if x)
    if d.get("firmware"):
        what += "  " + t("ont_fw", fw=d["firmware"])
    how = ", ".join(t("ont_src_" + s) for s in d.get("sources", []))
    return t("ont_line", what=what, how=how, conf=t("conf_" + d.get("confidence", "low")))


def _read_new_password(args, t: T) -> str:
    if args.password_stdin:
        return sys.stdin.readline().rstrip("\r\n")
    first = getpass.getpass(t("user_pw_prompt", name=args.name))
    if getpass.getpass(t("user_pw_again")) != first:
        raise SystemExit(t("user_pw_mismatch"))
    return first


def _device_names(store: Store | None) -> dict[str, str]:
    """MAC -> the name a person would recognise: their label first, then the name the monitor last saw."""
    names: dict[str, str] = {}
    try:
        from . import config as cfgmod
        from .history import History

        db = cfgmod.MonitorConfig().history_file()
        if db.exists():
            hist = History(db)
            names.update({d["mac"]: d["last_name"] for d in hist.devices() if d["last_name"]})
            hist.close()
    except Exception:  # names are a nicety; a damaged history file must not stop the command
        pass
    if store is not None:
        names.update({normalize_mac(m) or m: v for m, v in store.known.items()})
    return names


def cmd_snmp(args, t: T) -> int:
    from . import snmp

    reasons = {"not an IPv4 address": "snmp_e_ip", "not a private address": "snmp_e_private", "timed out": "snmp_e_timeout"}

    def why(exc: Exception) -> str:
        msg = str(exc)
        if msg.startswith("no answer"):
            return t("snmp_e_noanswer")
        return t(reasons[msg]) if msg in reasons else safe_text(msg, 120)

    if args.demo:
        from .demo import demo_result, demo_switch

        info = demo_switch(args.lang)
        names = {d.mac: d.display_name for d in demo_result(args.lang, with_bandwidth=False).devices}
    else:
        try:
            host = snmp.check_host(args.host)
        except snmp.SnmpError as exc:
            print(t("snmp_err", host=safe_text(args.host, 60) or "-", err=why(exc)), file=sys.stderr)
            return 1
        try:
            community = snmp.community_from_env()
        except snmp.SnmpError:
            print(t("snmp_no_community", env=snmp.COMMUNITY_ENV), file=sys.stderr)
            return 1
        try:
            info = snmp.read_switch(host, community)
        except (snmp.SnmpError, OSError) as exc:
            print(t("snmp_err", host=host, err=why(exc)), file=sys.stderr)
            return 1
        names = _device_names(Store())
    for port in info["ports"]:
        port["devices"] = [{"mac": m, "name": names.get(m, "")} for m in port["macs"]]
    if args.json:
        print(json.dumps(info, indent=2, ensure_ascii=False))
        return 0
    up = info.get("uptime_s")
    name = info["name"] or info["host"]
    title = (
        t("snmp_title", name=name, host=info["host"], days=up // 86400, hours=up % 86400 // 3600)
        if up is not None
        else t("snmp_title_noup", name=name, host=info["host"])
    )
    print(title + (f"  [{t('demo_badge')}]" if info.get("demo") else ""))
    if info["description"]:
        print(f"  {info['description']}")
    print()
    print(t("snmp_neigh_h"))
    for n in info["neighbours"]:
        print(
            t(
                "snmp_neigh_line",
                local=n["local_port"],
                name=n.get("name") or n.get("chassis") or "-",
                port=n.get("port_desc") or n.get("port") or "-",
            )
        )
    if not info["neighbours"]:
        print(t("snmp_neigh_none"))
    print()
    print(t("snmp_ports_h"))
    for port in info["ports"]:
        devs = port["devices"]
        if len(devs) > 4:
            print(t("snmp_port_many", port=port["name"], n=len(devs)))
        else:
            print(t("snmp_port_line", port=port["name"], devices=", ".join(d["name"] or d["mac"] for d in devs)))
    if not info["ports"]:
        print(t("snmp_ports_none"))
    print()
    print(t("snmp_note"))
    return 0


def cmd_central(args, t: T) -> int:
    from .auth import audit
    from .central import AGENT_ENV, AgentStore, Central, central_server

    agents = AgentStore()
    site = " ".join(args.site)
    if args.action in ("add", "rotate"):
        try:
            token = agents.add(site, replace=args.action == "rotate")
        except ValueError as exc:
            print(t(exc.args[0], site=site), file=sys.stderr)
            return 2
        audit("agent_" + ("added" if args.action == "add" else "rotated"), client="local", site=site)
        print(t("central_added", site=site, env=AGENT_ENV))
        print(token)  # shown once, never stored
        return 0
    if args.action == "remove":
        if not agents.remove(site):
            print(t("central_unknown_site", site=site), file=sys.stderr)
            return 1
        audit("agent_removed", client="local", site=site)
        print(t("central_removed", site=site))
        return 0
    if args.action == "list":
        if not agents.sites:
            print(t("central_none"))
        for name, rec in sorted(agents.sites.items()):
            print(f"{name}  ({time.strftime('%Y-%m-%d', time.localtime(rec['created']))})")
        return 0
    # serve
    from pathlib import Path

    from . import config as cfgmod
    from .history import History
    from .web import LanError

    if args.lan and not (args.tls_cert and args.tls_key):
        raise SystemExit(t("lan_needs_tls"))
    if not agents.sites:
        raise SystemExit(t("central_none"))
    db = Path(args.history).expanduser() if args.history else cfgmod.MonitorConfig().history_file()
    if not args.history and cfgmod.default_path().exists():
        try:
            db = cfgmod.load(cfgmod.default_path()).history_file()
        except cfgmod.ConfigError:
            pass
    central = Central(
        History(db), agents, log=lambda s: print(t("central_got", site=s, when=time.strftime("%H:%M:%S")), flush=True)
    )
    try:
        if args.lan:
            from .netinfo import local_ip

            httpd, url = central_server(central, args.port, local_ip(), args.tls_cert, args.tls_key)
        else:
            httpd, url = central_server(central, args.port)
    except LanError as exc:
        raise SystemExit(t(exc.args[0])) from None
    except OSError as exc:
        raise SystemExit(f"port {args.port}: {exc}") from exc
    audit("central_started", client="local", port=args.port, lan=bool(args.lan))
    print(t("central_serving", url=url, n=len(agents.sites), db=str(db)))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


def cmd_users(args, t: T) -> int:
    from .auth import AuthError, UserStore, audit, read_audit, users_path

    try:
        users = UserStore()
    except ValueError:
        print(t("users_file_bad", path=str(users_path())), file=sys.stderr)
        return 1
    try:
        if args.action == "list":
            if not users.users:
                print(t("user_none"))
            for name, u in sorted(users.users.items()):
                print(f"{name:20} {u['role']:7} {time.strftime('%Y-%m-%d', time.localtime(u.get('created') or 0))}")
            return 0
        if args.action == "audit":
            for r in read_audit(args.limit):
                when = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(r.get("at", 0)))
                rest = " ".join(
                    f"{k}={safe_text(str(v), 80)}" for k, v in r.items() if k not in ("at", "event", "user", "client")
                )
                print(f"{when}  {safe_text(str(r.get('event', '')), 40):18} {safe_text(str(r.get('user', '')), 32):14} {rest}")
            return 0
        if not args.name:
            print(t("user_need_name"), file=sys.stderr)
            return 2
        if args.action == "add":
            name = users.add(args.name, _read_new_password(args, t), args.role or "viewer")
            users.save()
            audit("user_added", name, "cli", role=args.role or "viewer")
            print(t("user_added", name=name, role=args.role or "viewer"))
        elif args.action == "remove":
            users.remove(args.name)
            users.save()
            audit("user_removed", args.name.lower(), "cli")
            print(t("user_removed", name=args.name.lower()))
        elif args.action == "passwd":
            if args.name.lower() not in users.users:
                raise AuthError("user_unknown", name=args.name.lower())
            users.set_password(args.name, _read_new_password(args, t))
            users.save()
            audit("user_password_changed", args.name.lower(), "cli")
            print(t("user_pw_changed", name=args.name.lower()))
        elif args.action == "role":
            if not args.role:
                print(t("user_need_role"), file=sys.stderr)
                return 2
            users.set_role(args.name, args.role)
            users.save()
            audit("user_role_changed", args.name.lower(), "cli", role=args.role)
            print(t("user_role_changed", name=args.name.lower(), role=args.role))
    except AuthError as exc:
        print(t(exc.key, **exc.kw), file=sys.stderr)
        return 1
    return 0


def cmd_update_oui(args, t: T) -> int:
    from .oui import update_oui

    try:
        n = update_oui()
    except (OSError, RuntimeError, ValueError) as exc:  # offline, proxy, a truncated or changed download
        print(t("oui_failed", err=safe_text(str(exc), 200)), file=sys.stderr)
        return 1
    print(t("oui_updated", n=n))
    return 0


def cmd_plugins(args, t: T) -> int:
    from .routers import available

    for name, cls in sorted(available().items()):
        doc = (cls.__doc__ or "").strip().splitlines()
        print(f"{name:12} {doc[0] if doc else ''}")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    # A console or a redirected file that can't show a character gets "?" instead of a crash (e.g. Windows cp1252).
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    # `whos-on-my-wifi` alone, or with only flags, means `scan`
    if not any(a in COMMANDS for a in argv) and not any(a in ("-h", "--help", "--version") for a in argv):
        argv = ["scan", *argv]
    parser = build_parser()
    args = parser.parse_args(argv)
    args.lang = getattr(args, "lang", None)
    args.no_color = getattr(args, "no_color", False)
    args.lang_explicit = bool(args.lang)
    args.lang = detect_lang(args.lang)
    t = T(args.lang)
    handlers = {
        "scan": cmd_scan,
        "web": cmd_web,
        "watch": cmd_watch,
        "monitor": cmd_monitor,
        "history": cmd_history,
        "export": cmd_export,
        "audit": cmd_audit,
        "report": cmd_report,
        "known": cmd_known,
        "users": cmd_users,
        "rooms": cmd_rooms,
        "path": cmd_path,
        "snmp": cmd_snmp,
        "central": cmd_central,
        "speedtest": cmd_speedtest,
        "update-oui": cmd_update_oui,
        "plugins": cmd_plugins,
    }
    if args.cmd is None:
        parser.print_help()
        return 0
    try:
        return handlers[args.cmd](args, t)
    except KeyboardInterrupt:
        return 130
    except BrokenPipeError:  # e.g. `whos-on-my-wifi | head`
        try:
            sys.stdout = open(os.devnull, "w")  # noqa: SIM115
        except OSError:
            pass
        return 0
    except OSError as exc:  # unwritable folder, full disk, missing permission: one clear line, no traceback
        print(t("os_error", err=f"{exc.strerror or exc}" + (f": {exc.filename}" if exc.filename else "")), file=sys.stderr)
        return 1
