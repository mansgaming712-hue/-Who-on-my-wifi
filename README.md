# Who's On My WiFi

**English** · [Bahasa Indonesia](README.id.md)

See every device on your own WiFi: what it probably is, who made it, and whether you've seen it before.
It runs on your computer. No account, no cloud, no root, no dependencies.

> Running a NOC for an ISP or a company network (many sites, SNMPv3, BGP/RPKI, MFA, post-quantum HTTPS)?
> Look at **[NexusNOC](https://github.com/mansgaming712-hue/NexusNOC)**, the bigger sibling. Who's On My WiFi stays the small, zero-dependency tool for homes,
> kos and small offices.

[![CI](https://github.com/mansgaming712-hue/whos-on-my-wifi/actions/workflows/ci.yml/badge.svg)](https://github.com/mansgaming712-hue/whos-on-my-wifi/actions/workflows/ci.yml)
[![CodeQL](https://github.com/mansgaming712-hue/whos-on-my-wifi/actions/workflows/codeql.yml/badge.svg)](https://github.com/mansgaming712-hue/whos-on-my-wifi/actions/workflows/codeql.yml)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3b4a43)
![Zero dependencies](https://img.shields.io/badge/dependencies-0-3b4a43)
![MIT](https://img.shields.io/badge/license-MIT-3b4a43)

<img src="docs/img/demo.gif" alt="The dashboard's radar map: the router in the middle, devices around it, a sweep line passing over them" width="100%">

```bash
pipx install whos-on-my-wifi
wifiwho web        # live map in your browser
wifiwho web --demo # same, with fake devices
```

## What it does

- **Live radar map** in your browser. Devices you haven't named are marked, new ones pulse.
- **Finds the devices on the network you're on**: ping and ARP sweep, names from mDNS, NetBIOS, UPnP and DNS, vendor from the IEEE list (35,000+ makers, bundled).
- **Says how sure it is.** Every type guess is *sure*, *likely* or *a guess*. Phones with a private random MAC are marked as such and never get a made-up vendor.
- **Spots strangers.** Name the devices you know; anything new or unnamed stands out. It also tells you when a device is back after days away, or went offline since the last scan.
- **Watch mode** with a desktop notification when a new device joins, and `--offline-alert` when a device you named drops off.
- **Real per-device traffic** from a MikroTik router (read-only). Without one it says "unavailable" and shows no numbers.
- **Topology view**: router, switches, access points and what's on each port, read from the switches' own LLDP and
  MAC tables over read-only SNMP.
- **Sensors**: ping, TCP port, web page (HTTP/HTTPS) and DNS checks with OK / Warning / Down and an alert when the
  status changes.
- **Prometheus `/metrics` and a Grafana dashboard**, plus the audit report as a PDF by email, daily, weekly or monthly.
- **Speed test** with a local history you can show your ISP.
- **WiFi Report Card**, as a 4:5 post or a 9:16 story. Counts and types only: no IPs, MACs or names.
- **Optional AI guess** for devices the rules can't identify. Off by default.
- **English and Bahasa Indonesia** in the terminal and the dashboard.

<img src="docs/img/dashboard-en.png" alt="Dashboard overview in light mode: radar map, four key figures and the device list, demo data" width="100%">

<p>
<img src="docs/img/devices-dark-en.png" alt="Devices view in dark mode: a sortable table with type, IP, vendor, ping, traffic and status, demo data" width="74%">
<img src="docs/img/phone-en.png" alt="The dashboard on a phone, dark mode, demo data" width="22%">
</p>

<img src="docs/img/topology-en.png" alt="Topology view in dark mode: router, two switches and an access point, with the devices on each port, demo data" width="100%">

All screenshots use the built-in demo data (`--demo`), which the dashboard labels "Demo data" on every view.

## Install

Python 3.9 or newer, on Linux, macOS or Windows.

```bash
pipx install whos-on-my-wifi                                   # recommended
pip install whos-on-my-wifi                                    # or plain pip
pipx install git+https://github.com/mansgaming712-hue/whos-on-my-wifi   # latest development version
```

**Windows, no Python needed:** download [wifiwho-windows-x64.exe](https://github.com/mansgaming712-hue/whos-on-my-wifi/releases/latest/download/wifiwho-windows-x64.exe) from the latest release and
double-click it. The dashboard opens in your browser; close the black window to stop it. The file isn't code-signed
yet, so Windows SmartScreen may say "Windows protected your PC": choose *More info → Run anyway*, or first compare
the file with `SHA256SUMS` on the [release page](https://github.com/mansgaming712-hue/whos-on-my-wifi/releases/latest). From a terminal the .exe works like `wifiwho`
(`wifiwho-windows-x64.exe scan`, `... --demo`).

You get two commands that do the same thing: `whos-on-my-wifi` and the short `wifiwho`.
Every command takes `--demo`, which shows fake devices and scans nothing.

**Docker (Linux only)**, because the container has to share the host's network to see your devices:

```bash
docker build -t wifiwho https://github.com/mansgaming712-hue/whos-on-my-wifi.git
docker run --rm --network host wifiwho --demo
```

The image runs as an unprivileged user (uid 10001), not root. For always-on monitoring there's a `compose.yaml`;
see [Running it with Docker Compose](#running-it-with-docker-compose).

## Usage

```bash
wifiwho                         # scan now, print a table
wifiwho web                     # live map at http://127.0.0.1:8787
wifiwho web --preset kos        # boarding house view: rooms first
wifiwho rooms set 9c:2e:a1:5a:6b:21 Room 3   # put a device in a room
wifiwho path                    # the first 4 hops to the internet, with times
wifiwho watch --notify          # alert me when a new device joins
wifiwho watch --offline-alert   # ...and when a device I named drops off
wifiwho speedtest               # test the internet speed, keep a history
wifiwho speedtest --history     # show past results
wifiwho report -o card.svg      # WiFi Report Card
wifiwho report --story          # same, 1080x1920 for stories
wifiwho known add 9c:2e:a1:5a:6b:21 "Mom's phone"
wifiwho scan --json             # for scripts
wifiwho scan --evidence         # where each fact came from (ARP, ping, router, mDNS...)
wifiwho --lang id               # Bahasa Indonesia
wifiwho update-oui              # refresh the vendor list from IEEE
```

What the terminal shows (demo data):

```
   IP             Name                Type              Vendor                MAC                Traffic ↓/↑
─  ─────────────  ──────────────────  ────────────────  ────────────────────  ─────────────────  ───────────
✓  192.168.88.1   MikroTik-hAP        Router            MikroTik              48:8f:5a:11:22:01  0/0
•  192.168.88.10  Arsya's laptop      Laptop / PC       ASUS                  f0:2f:74:aa:bb:10  2.7M/511k
?  192.168.88.11  Ayu-MacBook-Air     Laptop / PC       Apple                 8c:85:90:33:44:11  3.8M/710k
✓  192.168.88.30  Living room TV      Smart TV          LG                    c8:08:e9:10:20:30  13.2M/430k
!  192.168.88.66  -                   Phone?            Private (random) MAC  de:ad:be:ef:66:66  22.8M/3.3M

Found 13 device(s) in 4.2s.
! 1 device(s) never seen before on this network.
↩ PS5-Kamar is back after 12 day(s) away.
↓ 1 device(s) went offline since the last scan: Dad's laptop
A type ending in ? is a weak guess (only one hint, like the vendor or a private MAC).
```

`✓` named · `•` this computer · `?` not named yet · `!` never seen before on this network.
The first scan of a network only learns what's there, so nothing is "new" until the second scan.

## The dashboard

`wifiwho web` opens six views, plus **Sites** when several sites report to it. Each shows only what was measured;
anything that wasn't is marked as unavailable.

- **Overview:** the map, a few numbers, the sensors and the device list. Tap a device for its details and where each
  fact came from.
- **Devices:** a sortable table with filters (new, unknown, private MAC, offline).
- **Rooms:** for kos and shared houses (`--preset kos`). Which rooms have a device online, and each room's usage
  when a MikroTik router measures it. Only amounts, never what anyone opens. Admins set rooms in a device's details
  or with `wifiwho rooms`.
- **Path:** this computer > your router > a modem/ONT in between > your ISP, from your system's `traceroute`
  (`tracert` on Windows) when you press **Trace the path**. At most 4 hops, at most once every 20 seconds. A hop
  that doesn't answer is shown as no answer, not guessed. Then the router and the modem/ONT are asked once for their
  web page, without signing in, to tell their brand, model and firmware where the box shows them (see below).
- **Live ping** (in Path): press **Start live ping** to measure, about once a second, how long this computer takes
  to reach Cloudflare, Google and Microsoft, plus Quad9, OpenDNS, Amazon Web Services, Akamai and GitHub behind
  *Show more*. Each service shows now, min / avg / max, jitter, lost tries and the last 60 tries as a small chart.
  It's the time to open a TCP connection to port 443 (closed straight away, no data sent), not ICMP ping, so it
  needs no admin rights and works where ICMP is blocked. Only that fixed list is contacted, and it stops when you
  leave the tab. A service that doesn't answer shows as unavailable. The services are shown by name with a neutral
  badge, not their logos: using a brand's logo needs that company's permission.
- **Topology:** the router, switches and access points, and the devices behind each port, from the switches you list
  in monitor.ini (see [Topology](#topology-view-lldp-and-mac-tables)). Read when you open the view, at most every
  30 seconds.
- **Sites:** one row per office or branch that reports to a central server (see *Several sites*): whether it's still
  reporting, devices at its last scan, router uptime and ping, new devices. Open a site to see its history.
- **History:** devices online and router ping over 24 hours or 7 days, uptime per device and each sensor's checks,
  from what `wifiwho monitor` recorded. Nothing is filled in between scans.

Light and dark themes follow your system; the button next to the language switch changes it.

## How detection works, and its limits

Everything it shows comes from a source you can check yourself.

- **Device list:** ping sweep plus the OS's ARP table. On Linux, cached entries for devices that already left are re-checked and dropped. A device that's asleep may be missing until it wakes up.
- **Name:** the device itself (mDNS, NetBIOS, UPnP), then local DNS, then your MikroTik's DHCP leases. The source is shown. Blank when nothing answers.
- **Vendor:** first half of the MAC, from the IEEE list. Blank for private random MACs, which the phone makes up itself.
- **Type:** points from the [fingerprint rules](src/whosonmywifi/data/fingerprints.json) for the name, open ports, vendor and, with a MikroTik router, the DHCP vendor class the device sent (option 60, e.g. `android-dhcp-14` or `MSFT 5.0`). Several hints that agree make it *sure*, one name or port hint *likely*, vendor only or a close call *a guess*. Otherwise "Unknown".
- **Traffic:** your MikroTik router, measured over a few seconds. Without one it says "Unavailable" and never estimates.

**Check it yourself.** `wifiwho scan --evidence` lists, for every device, each fact (IP, MAC, maker, name, type, ports, traffic), the source it came from and when. `wifiwho scan --json` has the same under `evidence`, and the dashboard shows it under "Evidence" when you tap a device. Compare the IPs and MACs with your router's DHCP list or with `arp -a`. A full checklist for your own network is in [docs/TESTING.md](docs/TESTING.md).

What it can't see, so you know where it may be wrong:

- **Private (random) MACs:** most phones make up a MAC per network. The maker can't be known from it, so it's shown as "Private (random) MAC" with no brand, and the type is marked as a guess.
- **Devices that ignore ping:** many phones and smart TVs don't answer ping. They still show up if they're in the ARP table, answer UPnP or appear in your router's DHCP list, but a quiet device that sent nothing recently can be missing.
- **Stale ARP entries:** the OS keeps a device's address for a while after it leaves. On Linux those entries are re-checked and dropped. On macOS and Windows a device that just left can still be listed for a few minutes.
- **Sleeping devices:** a phone with the screen off may be missing until it wakes up. Scan again, or connect your router for its DHCP list.
- **Other networks:** it only sees the network this computer is on. Devices on a guest network or another VLAN aren't visible.
- **IPv6-only networks:** it needs an IPv4 address on this computer. On an IPv6-only network it says it can't find the network.
- **DHCP fingerprints:** only the vendor class (option 60) is read, from MikroTik leases. iPhones, Macs and most smart-home gear send none. The full option 55 list isn't available through the router API, so it isn't used.

## For offices and enterprises: what's there, and what isn't

The same tool scales from one home to several offices. Everything below is free and open source, runs on your own
computers and sends nothing to us. It's built and tested in CI, but it hasn't been run in a large company yet, so
try it on one site first.

<img src="docs/img/sites-en.png" alt="Sites view: each office's status, devices in the last scan, router reachability, ping and new devices, demo data" width="100%">

| Need | What you get | Section |
| --- | --- | --- |
| Watch every site 24/7 | Scheduled scans, history, alerts (Telegram, email, webhook) | [Always-on monitoring](#always-on-monitoring-office-and-up) |
| Who may see the dashboard | Local accounts, admin and viewer roles, audit log, HTTPS on the LAN | [Business mode](#business-mode-sign-in-and-roles) |
| Several offices in one view | Agents report to a central server, one token per site | [Several sites](#several-sites-multi-site) |
| Which switch port a device is on | Read-only SNMP v2c and LLDP | [Switches](#switches-which-port-is-each-device-on-snmp-lldp) |
| A map of the network | Topology view from LLDP and MAC tables | [Topology](#topology-view-lldp-and-mac-tables) |
| Is the server, printer or website up? | Ping, TCP, HTTP(S) and DNS sensors with alerts | [Sensors](#sensors-ping-tcp-http-dns) |
| Graphs in your own Grafana | Prometheus `/metrics` (token in business mode) and a ready dashboard | [Prometheus and Grafana](#prometheus-and-grafana) |
| Logs in your SIEM | Syslog (RFC 5424, CEF, JSON) over udp, tcp or TLS | [SIEM](#logs-to-your-siem-syslog-cef-json) |
| Evidence for an audit | PDF and CSV reports from the history, also by email on a schedule | [Audit report](#audit-report-pdf-and-csv) |
| Run it as a service | Non-root Docker image and Compose file | [Docker Compose](#running-it-with-docker-compose) |

<p align="center"><img src="docs/img/audit-en.png" alt="Top of a network audit report PDF: period, demo-data banner, key figures and the start of the devices table" width="600"></p>

### Not there yet

So you can plan around it:

| Area | Where it stands |
| --- | --- |
| Sign-in | Local accounts per dashboard. No single sign-on (SAML, OIDC, LDAP), no two-factor sign-in. |
| SNMP | v2c only, no v3. The community crosses your LAN in clear text. |
| Real hardware | Switch reads, topology and sensors are tested against fake switches and local test servers in CI, not real switches. Nothing has been tested against real SIEMs or ISP modems from here. |
| Grafana | The dashboard JSON is checked in CI (valid JSON, every query uses a metric `/metrics` really serves). It hasn't been imported into a running Grafana from here. |
| Network size | One scan covers at most 1,024 addresses (bigger ranges are cut to the /24 around the computer). For a bigger network, run one agent per segment with the central server. |
| Topology | At most 64 switches per read. No VLANs, no port speeds or errors, no spanning-tree view. Wireless clients show behind the access point's port, not per access point radio. |
| Sensors | At most 50, checked once per monitor cycle (5 minutes by default), from that one computer. No SNMP interface or bandwidth sensors. |
| Central server | No high availability, no per-agent IP allow-list, no mutual TLS. |
| Releases | The PyPI package and the Windows .exe appear with the first tagged release. The .exe isn't code-signed. |
| Support | No certifications (SOC 2, ISO 27001), no paid support. Security reports go through [SECURITY.md](SECURITY.md). |
| What it is | It sees devices and, with a MikroTik, their traffic. It isn't a firewall, an IDS or a replacement for your NAC. |

Need more than this (SNMPv3, interface counters, BGP/RPKI evidence, Helm/Kubernetes)? That's what
[NexusNOC](https://github.com/mansgaming712-hue/NexusNOC) is built for.

## Always-on monitoring (office and up)

`wifiwho monitor` runs 24/7 on one computer per site, keeps a scan history and sends alerts when a device
joins, drops off or comes back after days away.

```bash
wifiwho monitor --init          # writes monitor.ini to edit
wifiwho monitor --test-alert    # one test message to every channel
wifiwho monitor                 # scan every 5 minutes, forever
wifiwho monitor --once          # one scan, for cron or a systemd timer
wifiwho history events          # what happened (also: devices, scans, --json)
```

- **Authorisation first.** The config names the site's network and must say `authorized = yes`, with who
  approved it. The monitor refuses to run until then, and refuses on any other network than the one named.
- **Alerts** go to Telegram, email (SMTP) or a JSON webhook (Slack, Teams, Mattermost, n8n), in English or
  Bahasa Indonesia. Webhooks can be signed with HMAC-SHA256.
- **Secrets never go in the config file.** Bot token, SMTP password, webhook secret and router password come
  from environment variables, and the config is rejected if it contains one.
- **History** is a local SQLite file, pruned after 90 days by default. Traffic columns stay empty unless a router
  measured them.
- An alert carries the device's name, IP and MAC to the channel you chose, so those details reach that service.

## Business mode: sign-in and roles

Home use needs no login. For an office or a shared computer, turn on sign-in:

```bash
wifiwho users add budi --role admin      # asks for a password (10+ characters)
wifiwho users add sari --role viewer
wifiwho web --business                   # the dashboard now asks to sign in
wifiwho users audit                      # who signed in, who renamed what
```

- **Roles:** an admin can name devices; a viewer can look and rescan. Add, remove, change roles and reset passwords
  with `wifiwho users` on this computer. Changes apply at once, also to people already signed in.
- **Stored locally:** `users.json` (hashes only, readable by your user only) and `audit.log` in the config folder.
  Install `pip install "whos-on-my-wifi[argon2]"` to hash with argon2id; otherwise scrypt is used.
- **Local by default:** the dashboard listens on `127.0.0.1`. The simplest way to reach it from another computer is
  an SSH tunnel (`ssh -L 8787:127.0.0.1:8787 you@that-computer`).
- **Open to your network (optional):** only in business mode, only over HTTPS with your own certificate, and only on
  this computer's private address:
  `wifiwho web --business --lan --tls-cert cert.pem --tls-key key.pem`. Without all three it refuses to start.
  Use a certificate your devices trust (for example from your company's CA or `mkcert`). Never expose it to the
  internet.
- **Sessions** end after 2 hours idle or 12 hours in total, and when the dashboard restarts.

## Several sites (multi-site)

One computer runs the central server; every other site runs `wifiwho monitor` as an agent and sends each scan to it.
The central dashboard then has a **Sites** view.

```bash
# on the central computer
wifiwho central add "Bandung branch"     # prints the site's token once; only its hash is kept
wifiwho central serve                    # listens on 127.0.0.1:8790
wifiwho web --business                   # Sites view, from the same history file

# on each site's computer, in monitor.ini
[central]
url = https://central.example.org        # https, or http://127.0.0.1 through an SSH tunnel
# and the token in the environment: WHOSONMYWIFI_AGENT_TOKEN=...
```

- **One token per site.** The site name comes from the token, never from the report, so one site can't write as
  another. `wifiwho central rotate <site>` makes a new token and the old one stops working; `remove` and `list` do
  the rest.
- **Encrypted, or local.** Agents only send over https (the certificate and its name are checked; `ca =` points at
  your own CA), or plain http to 127.0.0.1 through an SSH tunnel. The server itself listens on 127.0.0.1; put it
  behind your VPN or a TLS reverse proxy, or use `--lan --tls-cert --tls-key` on this computer's private address.
  Don't open it to the internet without one of those.
- **Checked before it's stored.** Reports must be from a private network, with private addresses, valid MACs, sane
  numbers and a recent time, and at most 2 MB. Anything else is refused and written to the audit log. Wrong tokens
  are rate-limited per address; a correct token still gets in.
- **Nothing lost when the link drops.** An agent keeps up to 50 unsent reports and sends them, oldest first, when
  the server is back.
- **Same privacy as one site:** reports carry the scan (names, IPs, MACs) to your own server, nothing else, and
  nothing goes to any third party.

## Switches: which port is each device on? (SNMP, LLDP)

On a managed switch with SNMP turned on, `wifiwho snmp` reads which devices sit behind which port, and which other
switches, routers and access points are plugged in (LLDP).

```bash
export WHOSONMYWIFI_SNMP_COMMUNITY=your-read-only-community
wifiwho snmp 192.168.88.2          # or --json
wifiwho snmp --demo                # a fake switch, nothing is contacted
```

- **Read only.** It only sends Get and GetBulk requests; the code can't build a Set request. Give it a read-only
  community.
- **Your network only.** The switch must have a private IPv4 address. The community comes from the environment,
  never from a file or the command line, and is never saved.
- **SNMP v2c only, for now.** v2c sends the community in clear text across your LAN, so keep SNMP on a management
  network if you can. SNMPv3 isn't supported yet.
- Replies are treated as untrusted: every length is checked, a walk stops at 5,000 rows or 30 seconds, and a switch
  that answers in a loop is caught. It has only been tested against a fake switch, not real hardware.

## Topology view (LLDP and MAC tables)

The dashboard's **Topology** view draws your router, switches and access points as a tree, with each device under
the switch port it was seen on. It uses the same read-only SNMP as `wifiwho snmp`, for the switches you list in
monitor.ini:

```ini
[snmp]
switches = 192.168.88.2, 192.168.88.3
follow_lldp = yes      ; also read switches that LLDP neighbours announce inside your network
max_switches = 16      ; 1 to 64
```

```bash
export WHOSONMYWIFI_SNMP_COMMUNITY=your-read-only-community
wifiwho web                 # open Topology
wifiwho web --demo          # a made-up network, nothing is contacted
```

- **Only when you look.** The switches are read when you open the view or press *Read again*, at most once every 30
  seconds, with a time limit for the whole read. Nothing runs in the background.
- **Only your network.** LLDP neighbours are followed only when their management address is inside `[site] network`
  or the /24 of a switch you listed, and only private IPv4 addresses are contacted.
- **Only what the switches said.** A switch that doesn't answer is drawn as *Not read*, with the reason. A device is
  placed on the port where the fewest MACs were seen, which is usually the port it's plugged into; links between
  switches come from LLDP. Uptime is shown only when the switch reported it.
- Without `[snmp] switches` or the community in the environment, the view says what's missing instead of drawing
  anything.

## Sensors (ping, TCP, HTTP, DNS)

`wifiwho monitor` can also check the things people notice when they break: the router's web page, a file server, a
printer port, the shop's website, the DNS. Add one section per check to monitor.ini:

```ini
[sensor:Router web page]
type = http                   ; ping, tcp, http (http:// or https://) or dns
target = http://192.168.1.1/
warn_ms = 300                 ; slower than this is Warning
down_after = 3                ; this many failed checks in a row is Down

[sensor:File server]
type = tcp
target = 192.168.1.20
port = 445

[sensor:Internet DNS]
type = dns
target = example.com
server = 1.1.1.1              ; optional; else this computer's resolver
```

<img src="docs/img/sensors-en.png" alt="History view, Sensors table: name, what is checked, status, uptime bar, average time and last check, demo data" width="100%">

- **Status:** *OK*; *Warning* when it was slower than `warn_ms` or failed fewer than `down_after` times in a row;
  *Down* after `down_after` failures in a row. An alert goes to your channels (and the SIEM) only when the status
  changes, not on every check, and a restart doesn't repeat it.
- **One target each.** A sensor checks one host, one port, one URL or one name: no ranges, no CIDR, no sweeps, so it
  can't be used to scan a network. An HTTP check reads the status line and headers, not the page.
- **Measured or nothing.** The time is what was measured. A failed check has no time, shown as unavailable, never 0.
- Results go to the history file, the Overview's Sensors card, the History view, `/metrics` and the audit report.

## Prometheus and Grafana

The dashboard serves Prometheus metrics at `/metrics`: devices online, new devices, router up and ping, when each
site last scanned, and each sensor's status and time. In business mode it needs a sign-in or a bearer token
(`WHOSONMYWIFI_METRICS_TOKEN`, 24+ characters). A ready Grafana dashboard is in
[`docs/grafana/whos-on-my-wifi.json`](docs/grafana/whos-on-my-wifi.json). Metric names, a `prometheus.yml` example
and who can read it: [docs/METRICS.md](docs/METRICS.md).

## Logs to your SIEM (syslog, CEF, JSON)

`wifiwho monitor` can send every event (new device, offline, online, back) to a syslog collector or SIEM. Add this
to `monitor.ini`:

```ini
[syslog]
host = 192.168.1.20
protocol = tls          # udp, tcp or tls
format = rfc5424        # rfc5424, cef or json
ca = /config/my-ca.pem  # your own CA, if needed
```

- Plain udp or tcp only go to a private address (the name is resolved once and that address is used). Anything
  else needs `tls`, which checks the certificate and its name and needs TLS 1.2 or newer.
- `rfc5424` puts the fields in structured data; `cef` and `json` are wrapped in a syslog line. Every field is
  escaped for its format, so a device name can't break a log line or fake a field.
- These formats are what tools like Wazuh, Graylog, Splunk or Elastic read, but they haven't been tested against
  any of them. The structured-data ID uses the example enterprise number 32473 from RFC 5612.

To hand history to another tool once, `wifiwho export` prints events (or `--what devices` with `--format csv`):

```bash
wifiwho export --format cef --days 7 -o events.cef      # json | cef | syslog | csv
```

## Audit report (PDF and CSV)

`wifiwho audit` turns the history into a report for an audit or a manager: the period, the site and its
authorisation record, scan counts, every device seen, and every event.

```bash
wifiwho audit --days 30 -o network-audit.pdf
wifiwho audit --format csv --site "Head office" -o devices.csv
wifiwho audit --demo -o sample.pdf     # demo data, marked as a demo on every page
```

- Only what was recorded: counts come straight from the history file, nothing is estimated.
- The report **does** contain names, IPs and MACs, so treat it as internal. Files are written readable by you only.
- The PDF is plain text and boxes: no scripts, links or forms. CSV cells that start with `=`, `+`, `-` or `@` get a
  leading `'`, so a device name can't run as a spreadsheet formula.
- PDFs use the built-in Helvetica font, which covers Western European letters; other characters show as `?`.
- **By email on a schedule:** add `[report] email = daily`, `weekly` or `monthly` to monitor.ini and the monitor
  sends the PDF through your `[email]` server. `wifiwho monitor --send-report` sends one now, to test. Details in
  [docs/METRICS.md](docs/METRICS.md#the-audit-report-by-email).

## Running it with Docker Compose

`compose.yaml` runs the monitor and the dashboard (and, with `--profile central`, the central server):

```bash
mkdir config
docker compose run --rm --no-deps monitor monitor --sample > config/monitor.ini   # then edit it
docker compose up -d
```

- Each container runs as uid 10001 with a read-only root filesystem, every Linux capability dropped and
  `no-new-privileges`. History lives in the `wifiwho-data` volume (mode 0700); `./config` is mounted read-only.
- Secrets go in `.env` (see `.env.example`), never in `monitor.ini` or the image.
- It uses the host's network, so it's Linux only, and the dashboard still listens on 127.0.0.1.
- Without root, `ping` needs the host to allow it (`sysctl net.ipv4.ping_group_range="0 2147483647"`, the default
  on many distributions). Otherwise devices are still found from the ARP table, just less reliably.

## Which box is my router and modem/ONT?

After you trace the path, the router and any modem/ONT on your side are identified **without signing in**: one
`GET /` on port 80 (at most two redirects back to the same address, first 64 KB), plus what the scan already knows
(the device's UPnP description, its network name and the maker of its MAC). It reads the `Server` header, the page
title and a firmware version only if the page shows it openly.

- Every result says where it came from and how sure it is (*sure*, *likely*, *a guess*). When nothing matches it
  says **not detected**.
- It never sends a user name or password, never submits a form, never tries default passwords and never tries
  other ports or pages. Only private addresses are contacted.
- The patterns match brand names and the usual model-number shapes (ZTE, Huawei, FiberHome, Nokia, TP-Link,
  MikroTik and others). They haven't been checked against every firmware's real pages, so a wrong or missing answer
  is possible. Reading the ONT's optical power and line stats still needs sample pages from real devices (help
  welcome).

## Traffic per device (MikroTik)

A computer on WiFi can't see other devices' traffic, and this tool won't pretend it can.
If your router is a MikroTik, it reads per-device traffic straight from RouterOS:

```bash
export WHOSONMYWIFI_ROUTER_PASSWORD='...'   # or you'll be asked
wifiwho web --mikrotik 192.168.88.1 --router-user wifiwho
```

It reads DHCP leases, the ARP table and live traffic (`/tool/torch`, or simple queue counters), and
**never changes anything** on the router. The [MikroTik guide](docs/MIKROTIK.md) shows how to make a read-only user.

## Speed test

`wifiwho speedtest` downloads and uploads for a few seconds against Cloudflare's public speed test
(`speed.cloudflare.com`), only when you run it, and saves the result on your computer.
`--history` shows past runs with a small chart. Use another server with the same endpoints via
`WHOSONMYWIFI_SPEEDTEST_URL`. If a run fails, it says so and saves nothing.

## WiFi Report Card

<p align="center"><img src="docs/img/report-card-en.png" alt="WiFi Report Card with a grade, device counts and types, demo data" width="360"></p>

A grade from A to F: it drops for every device that is still unnamed, and twice as fast for new ones. It has counts and device
types only, so it's safe to post. `wifiwho report --story` makes a 9:16 version.

## Optional AI guess

Off by default. When on, only the devices the rules couldn't identify are sent, with their vendor,
hostname, open ports and the last part of the IP. **Never MAC addresses or full IPs.** An AI answer is
always marked *a guess*.

- **Claude:** `--ai anthropic`, needs `pip install "whos-on-my-wifi[anthropic]"` and `ANTHROPIC_API_KEY`
- **OpenAI:** `--ai openai`, needs `pip install "whos-on-my-wifi[openai]"` and `OPENAI_API_KEY`
- **Gemini:** `--ai gemini`, needs `pip install "whos-on-my-wifi[gemini]"` and `GEMINI_API_KEY`
- **Ollama (local):** `--ai ollama`, needs Ollama running (default model `llama3.2`)
- **Any CLI:** `--ai command` with `WHOSONMYWIFI_AI_CMD="claude -p"` or `"codex exec"`

Set it once with `WHOSONMYWIFI_AI=ollama`. Pick a model with `--ai-model` or `WHOSONMYWIFI_AI_MODEL`.

## Ethics and legal note

**Only scan networks you own or are allowed to manage.**

- It only scans the network your computer is on right now, and only private ranges
  (10.x, 172.16-31.x, 192.168.x, 100.64.x). There's no option to scan anything else, on purpose.
  Large networks are cut down to the /24 around you.
- It does **not** attack, deauth, kick, block or slow down devices, guess passwords, or intercept
  traffic. It sends ordinary pings, one empty UDP packet per address, a check of a few common ports,
  and the standard name queries (mDNS, NetBIOS, one UPnP discovery message).
- Router support is **read-only**.
- Scanning a network that isn't yours (an office, a café, a campus, the neighbour's WiFi) may break
  its rules or the law where you live. If you're not sure, ask whoever runs it.
- Found someone on your WiFi who shouldn't be there? Change the WiFi password in your router's settings.

## Security and privacy

- **Your data stays on your computer.** Labels, history and settings live in local files in your config folder
  (`~/.config/whos-on-my-wifi` on Linux; override with `WHOSONMYWIFI_HOME`).
- **Only your own network.** It scans the network this computer is on, private ranges only. The always-on monitor
  also needs a written authorisation record in its config.
- **No interception.** No ARP spoofing, no traffic capture, nothing that disconnects or slows a device. Routers are
  read-only.
- **Secrets stay out of files.** Router, email, Telegram and webhook secrets come from environment variables, never
  from the config file or logs.
- **Locked-down dashboard.** It listens on `127.0.0.1` unless you open it to your network in business mode over
  HTTPS (`--lan`). It checks the `Host` header, needs a per-run token for changes and sends strict security headers.
- **No secrets in git.** `.gitignore` keeps out `.env` files, keys, certificates, local databases, accounts and
  logs. Use [`.env.example`](.env.example) as the list of settings. CI runs a secret scan on every push.
- **Outside connections only when you ask:** the speed test, `update-oui`, alerts you set up, and the optional AI
  guess (which never gets MACs or full IPs).
- **Checked on every push:** tests on Ubuntu, macOS and Windows, CodeQL code scanning, dependency audits
  (`pip-audit`, `npm audit`), a secret scan and security lint.
- **Optional login (business mode).** Accounts live only on this computer. Passwords are stored as scrypt hashes
  (Python's standard library), or argon2id when the `argon2` extra is installed; never as plain text. Bcrypt isn't
  used because it would need an extra package for every install. Five wrong tries lock that account for five
  minutes, and every sign-in and change goes to a local audit log.

What was checked, the results, and how to report a problem privately: [SECURITY.md](SECURITY.md).
None of this is a promise of zero bugs; if you find one, please report it.

## How it works

1. Reads your IP, subnet and gateway from the OS.
2. Pings every address and sends one empty UDP packet so the OS fills its ARP table, then re-checks stale entries.
3. Sends one UPnP discovery message and asks each device for its name (mDNS, NetBIOS), then local DNS.
4. Looks up the vendor from the MAC and checks a few common ports.
5. Scores each device against the fingerprint rules and records how sure the result is.
6. Optionally merges data from your router and asks an AI about the leftovers.

Python standard library only.

## Contributing

Small, real contributions are welcome:

- **Add a device fingerprint** (one line of JSON): [CONTRIBUTING.md](CONTRIBUTING.md#add-a-device-fingerprint)
- **Add a router plugin** (OpenWrt, TP-Link, ZTE/Huawei ONT): [docs/ROUTER_PLUGINS.md](docs/ROUTER_PLUGINS.md)
- **Add a language**: [CONTRIBUTING.md](CONTRIBUTING.md#add-a-language)
- **Pick a starter issue**: [docs/GOOD_FIRST_ISSUES.md](docs/GOOD_FIRST_ISSUES.md)
- **What's done and what's planned**: [docs/ROADMAP.md](docs/ROADMAP.md)

Using an AI coding agent? [AGENTS.md](AGENTS.md) explains the layout and the rules.

## License

[MIT](LICENSE). The promo video in `promo/` uses [Remotion](https://remotion.dev), which has its own license; see [promo/README.md](promo/README.md).
