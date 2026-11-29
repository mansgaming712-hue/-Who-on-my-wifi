# AGENTS.md

Guide for AI coding agents (Codex, Claude Code, Cursor, Gemini CLI, Aider...) and humans working on this repo.

## What this is

**Who's On My WiFi** (`whos-on-my-wifi`, commands `whos-on-my-wifi` / `wifiwho`): a Python CLI + local web
dashboard that lists the devices on the user's **own** current network, guesses what each one is, flags
unknown/new devices, and optionally reads per-device traffic from a MikroTik router. UI in English and
Bahasa Indonesia.

## Hard rules (never break these)

1. **Own network only.** The scan target always comes from `netinfo.detect()`: the network this computer is on,
   private home ranges only (`netinfo.HOME_RANGES`), clamped to a /24 when bigger than `MAX_HOSTS`.
   Never add an option to scan an arbitrary range or a public IP. The dashboard binds to 127.0.0.1; `--lan` (business
   mode + HTTPS + this computer's private address) is the only exception. Never bind to 0.0.0.0.
2. **Look, don't touch.** No attacks, deauth, kicking/blocking devices, ARP spoofing, password guessing, traffic
   interception or sniffing. Router plugins are **read-only**: no command that changes router config. SNMP sends
   only Get/GetNext/GetBulk (`snmp.request` refuses anything else); never add a Set. Router/ONT identification
   never signs in or tries passwords.
3. **No fake numbers.** If something can't be measured (bandwidth without a router plugin), show that it's
   unavailable. Never estimate or invent values. Fake data only in `demo.py`, and the UI says it's a demo
   (the dashboard header on every view, a "Demo mode" line in the terminal, a banner in audit PDFs, `demo` in
   SIEM events).
4. **i18n: every user-facing string in English AND Bahasa Indonesia.** That means `i18n.STRINGS["en"]` and
   `["id"]`, the `WEB` object in `static/index.html`, and `report.TEXT`. Placeholders must match.
   `tests/test_i18n.py` enforces it. Don't hard-code English in output.
5. **Privacy.** Never send MAC addresses or full IPs to an AI provider (`ai.build_payload` only sends vendor,
   hostname, ports and `.last-octet`). The Report Card has no IPs, MACs, hostnames or labels. Never log or save
   router passwords or API keys. The dashboard binds to `127.0.0.1`, checks `Host`, needs `X-Token` on POST.
   Secrets (router, SMTP, Telegram, webhook, SNMP community, agent token) come only from environment variables;
   `config.py` rejects them in monitor.ini. Plain syslog only to private addresses, otherwise TLS. Audit reports
   and exports contain MACs and IPs, so they're written with mode 0600.
6. **Zero runtime dependencies.** Core = Python standard library only, Python ≥ 3.9. AI SDKs are optional extras
   imported lazily inside their functions.
7. Never put real MAC addresses, public IPs, passwords or keys in code, tests, fixtures or screenshots.

## Layout

```
src/whosonmywifi/
  cli.py          argparse entry point: scan (default), web, watch, monitor, history, report, known, rooms, users, central, path, speedtest, export, audit, snmp, update-oui, plugins
  netinfo.py      local IP, prefix, gateway; HOME_RANGES; clamp to /24
  discover.py     ping + UDP poke sweep, ARP table parsers (Linux/macOS/Windows), reverse DNS, port check
  mdns.py         tiny unicast mDNS PTR lookup (names like "Ayu-MacBook-Air")
  netpath.py      opt-in path to the internet: traceroute/tracepath/tracert parsers, at most 4 hops, hop kinds
  pingwatch.py    opt-in live ping for the Path view: TCP connect to :443 of a fixed hostname list, 1 round/s max, stats
  ontdetect.py    router/modem/ONT brand, model, firmware from one GET / (no login), UPnP, name, OUI; with confidence
  netbios.py      NetBIOS node-status name lookup (Windows PCs), UDP 137, reply must come from the same IP
  ssdp.py         one UPnP M-SEARCH on the local network; friendly name + model from the device's own description
  oui.py          MAC helpers, vendor lookup from data/oui.tsv.gz, randomized-MAC detection
  classify.py     device type scoring from data/fingerprints.json (+ user rules); guess() also returns a confidence
  scan.py         run_scan(): orchestration, router merge, labels, first/last seen, sorting
  models.py       Device and ScanResult dataclasses (to_dict() feeds --json and the dashboard)
  store.py        JSON state in the config dir (WHOSONMYWIFI_HOME overrides): labels, seen times
  ai.py           optional AI guess: anthropic | openai | gemini | ollama | command
  render.py       terminal table and summary (NO_COLOR, FORCE_COLOR, WHOSONMYWIFI_NO_EMOJI)
  report.py       WiFi Report Card SVG, post and --story sizes (privacy-safe), and the A-F grade
  glyphs.py       line icons shared by the report card (same paths as the dashboard's GLYPH)
  speedtest.py    `speedtest` command: download/upload/ping against one server, local history
  config.py       monitor.ini (configparser): [site] authorisation record, alerts, router, history; no secrets
  history.py      SQLite history: scans, sightings, devices, events (traffic NULL unless a router measured it)
  alerts.py       Telegram / email (SMTP) / JSON webhook channels; secrets only from env vars
  siem.py         event formats (JSON, CEF, RFC 5424) and the syslog channel (udp/tcp to private addresses, or TLS)
  snmp.py         read-only SNMP v2c client (Get/GetBulk only): switch ports, MAC table, LLDP neighbours
  auditreport.py  audit report data from history, CSV (formula-safe) and PDF
  pdf.py          tiny dependency-free PDF writer (Helvetica, text, boxes, lines; no active content)
  monitor.py      `monitor` command: scheduled scans, PresenceTracker, events, alert delivery
  central.py      multi-site: agent tokens (hash only), report checks, central server, agent reporter with queue
  web.py          ThreadingHTTPServer dashboard + JSON API (login checks when --business; lan_server() = --lan, HTTPS only)
  auth.py         business mode: local accounts (scrypt, or argon2id if installed), sessions, lockout, audit log
  demo.py         13 fake devices for --demo, screenshots and the promo video
  i18n.py         STRINGS (en/id), detect_lang(), T translator
  routers/        plugin system: base.py (RouterSource, RouterData), mikrotik.py (RouterOS API client)
  static/index.html   single-file dashboard (canvas radar map, no build step, no CDN)
  data/           oui.tsv.gz (IEEE vendors), fingerprints.json (community rules)
tests/            pytest, no network needed (conftest isolates WHOSONMYWIFI_HOME)
docs/             MIKROTIK.md, ROUTER_PLUGINS.md, GOOD_FIRST_ISSUES.md, ROADMAP.md, TESTING.md, img/
promo/            Remotion promo video source (Node; not part of the Python package)
Dockerfile        multi-stage image, runs as uid 10001; compose.yaml: monitor, dashboard, central (read-only, no caps)
```

## Commands

```bash
pip install -e ".[dev]"     # set up
pytest                      # all tests, ~1 s, no network
ruff check .                # lint (must be clean)
ruff format .               # format (CI runs ruff format --check)
wifiwho --demo              # terminal table with fake devices
wifiwho web --demo          # dashboard with fake devices: use this for any UI work
```

CI runs ruff + pytest on Ubuntu, macOS and Windows for Python 3.9 to 3.13.

## Conventions

- `from __future__ import annotations` at the top of modules; type hints everywhere; line length 130.
- Parsers are pure functions that take command output as a string, so they can be tested with sample text.
  Shelling out is kept in small `_run()` helpers. Add a test with a real-looking sample for any new parser.
- Subprocess calls always have a timeout and never `shell=True`.
- A new CLI message: add a key to both languages in `i18n.py`, then use `t("key", ...)`.
- A new device type: add it to `classify.DEVICE_TYPES` and `ICONS`, plus `t_<type>` strings in both languages.
- A new fingerprint: edit `data/fingerprints.json`, add a case in `tests/test_classify.py`.
- A new router: see `docs/ROUTER_PLUGINS.md`; test against a fake server like `tests/test_mikrotik.py`.
- Keep the dashboard a single dependency-free HTML file served from the package.
- Docs that users read come in both languages (README.md + README.id.md; MIKROTIK.md has both sections).
- Screenshots and GIFs in `docs/img/` come only from `--demo` (`wifiwho web --demo`, `--preset office` for the Sites
  view), in both languages, with the demo label visible. Re-record them when the dashboard's look changes.
- Claims in docs stay honest: say what hasn't been tested on real hardware (switches, SIEMs, ISP ONTs), and never
  claim "zero bugs", "unhackable" or a certification. The README's "For offices and enterprises" section lists
  what isn't there yet; keep it current.
- Untrusted binary input (SNMP replies) is parsed with explicit bounds and size limits, and fuzzed in tests.

## Before you finish

- `pytest` and `ruff check .` pass, `ruff format --check .` is clean.
- `mypy src/whosonmywifi --ignore-missing-imports --check-untyped-defs` is clean.
- Text from the network (names, UPnP fields, router data) goes through `models.safe_text` before it's stored or shown.
- Security-relevant change? Update the checklist in SECURITY.md.
- Re-read the hard rules above against your diff.
