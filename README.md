<div align="center">

**English** · [Bahasa Indonesia](README.id.md)

<img src="docs/img/banner-en.png" alt="Who's On My WiFi: see every device on your own WiFi, live radar map dashboard" width="100%">

[![CI](https://github.com/mansgaming712-hue/whos-on-my-wifi/actions/workflows/ci.yml/badge.svg)](https://github.com/mansgaming712-hue/whos-on-my-wifi/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.9%2B-blue)
![Dependencies](https://img.shields.io/badge/dependencies-0-brightgreen)
![License](https://img.shields.io/badge/license-MIT-green)
![Languages](https://img.shields.io/badge/UI-English%20%7C%20Bahasa%20Indonesia-orange)
[![Good first issues](https://img.shields.io/badge/good%20first%20issues-welcome-blueviolet)](docs/GOOD_FIRST_ISSUES.md)

<br><br>

<img src="docs/img/demo.gif" alt="Who's On My WiFi demo: a live radar map of the devices on a home network" width="820">

</div>

```bash
pipx install git+https://github.com/mansgaming712-hue/whos-on-my-wifi
wifiwho web      # live network map in your browser
```

No account, no cloud, no root, no dependencies. Your network data never leaves your computer
(unless you turn on the optional AI guess, see below).

## ✨ What it does

- 🗺️ **Live radar map** in your browser: every device orbits your router, unknown ones pulse, new ones shout `🚨 NEW`.
- 🔍 **Finds everything on your LAN**: ping + ARP sweep, vendor from the MAC address (35,000+ IEEE vendors bundled), names from mDNS and reverse DNS.
- 🧠 **Guesses what each device is**: phone, laptop, smart TV, CCTV, printer, PS5, ESP32 smart plug... from a [community fingerprint list](src/whosonmywifi/data/fingerprints.json) you can grow with one PR.
- 🕵️ **Spots strangers**: label the devices you know, and anything new or unlabeled stands out. Phones with "private" random MACs are recognized too.
- 🚨 **Watch mode**: keeps scanning and pops a desktop notification when a new device joins.
- 📊 **Real per-device bandwidth** from a **MikroTik** router (read-only API). No MikroTik? It tells you so, it never invents numbers.
- 🏅 **WiFi Report Card**: a shareable image with your network's grade (A to F). No IPs, MACs or names on it, so it's safe to post.
- 🤖 **Optional AI guess** for devices the rules can't name: Claude, OpenAI, Gemini, a local Ollama model, or any CLI like `claude -p` / `codex exec`. Off by default.
- 🌏 **English and Bahasa Indonesia** everywhere, picked from your system language. Switch with `--lang` or the EN/ID toggle.
- 🔌 **Router plugins**: MikroTik is built in, other brands are [waiting for you](docs/ROUTER_PLUGINS.md).

<table>
<tr>
<td width="62%"><img src="docs/img/dashboard-en.png" alt="Dashboard with the radar map and the device list"></td>
<td width="38%"><img src="docs/img/report-card-en.png" alt="WiFi Report Card, grade F"></td>
</tr>
</table>

## 🚀 Install

Python 3.9 or newer, on Linux, macOS or Windows.

```bash
# recommended: isolated install
pipx install git+https://github.com/mansgaming712-hue/whos-on-my-wifi

# or with pip
pip install git+https://github.com/mansgaming712-hue/whos-on-my-wifi
```

You get two commands that do the same thing: `whos-on-my-wifi` and the short `wifiwho`.

Want to try it before scanning anything? Every command takes `--demo`, which shows fake devices:

```bash
wifiwho web --demo
```

## 🧭 Usage

```bash
wifiwho                       # scan now, print a table
wifiwho web                   # live map at http://127.0.0.1:8787
wifiwho watch --notify        # alert me when a new device joins
wifiwho report -o card.svg    # make the WiFi Report Card
wifiwho known add 9c:2e:a1:5a:6b:21 "Mom's phone"
wifiwho known list
wifiwho scan --json           # for scripts
wifiwho --lang id             # Bahasa Indonesia
wifiwho update-oui            # refresh the vendor list from IEEE
```

What the terminal shows:

```
   IP             Name                Type              Vendor                MAC                Traffic ↓/↑
─  ─────────────  ──────────────────  ────────────────  ────────────────────  ─────────────────  ───────────
✓  192.168.88.1   MikroTik-hAP        Router            MikroTik              48:8f:5a:11:22:01  0/0
•  192.168.88.10  Arsya's laptop      Laptop / PC       ASUS                  f0:2f:74:aa:bb:10  2.7M/511k
?  192.168.88.11  Ayu-MacBook-Air     Laptop / PC       Apple                 8c:85:90:33:44:11  3.8M/710k
✓  192.168.88.30  Living room TV      Smart TV          LG                    c8:08:e9:10:20:30  13.2M/430k
!  192.168.88.66  -                   Phone             Private (random) MAC  de:ad:be:ef:66:66  22.8M/3.3M

Found 13 device(s) in 4.2s.
! 1 device(s) never seen before on this network.
? 5 device(s) you haven't labeled yet.
```

`✓` known · `•` this computer · `?` not labeled yet · `!` never seen before on this network.

The first scan of a network only learns what's there, so nothing is flagged as new until the second scan.

## 📊 Bandwidth with MikroTik

A normal computer can't see other devices' traffic on WiFi, and this tool won't pretend it can.
If your router is a MikroTik, it can read per-device traffic straight from RouterOS:

```bash
export WHOSONMYWIFI_ROUTER_PASSWORD='...'   # or you'll be asked
wifiwho web --mikrotik 192.168.88.1 --router-user wifiwho
```

It reads DHCP leases (real device names), the ARP table and live traffic (`/tool/torch`, or simple queue counters).
It **never changes anything** on the router. The [MikroTik guide](docs/MIKROTIK.md) shows how to make a read-only user in two lines.

## 🤖 Optional AI guess

Off by default. When you turn it on, only the devices the rules couldn't identify are sent, and only
their vendor, hostname, open ports and the last part of the IP. **Never MAC addresses or full IPs.**

| Provider | Turn it on | Needs |
|---|---|---|
| Claude | `--ai anthropic` | `pip install "whos-on-my-wifi[anthropic]"`, `ANTHROPIC_API_KEY` |
| OpenAI | `--ai openai` | `pip install "whos-on-my-wifi[openai]"`, `OPENAI_API_KEY` |
| Gemini | `--ai gemini` | `pip install "whos-on-my-wifi[gemini]"`, `GEMINI_API_KEY` |
| Ollama (local, free) | `--ai ollama` | Ollama running, default model `llama3.2` |
| Any CLI | `--ai command` | `WHOSONMYWIFI_AI_CMD="claude -p"` or `"codex exec"` |

Set it once with `WHOSONMYWIFI_AI=ollama`. Pick a model with `--ai-model` or `WHOSONMYWIFI_AI_MODEL`.

## ⚖️ Ethics and legal note

**Only scan networks you own or are allowed to manage.** That's the whole point of this tool: knowing
what's on *your* WiFi.

- It only ever scans the network your computer is on right now, and only private home ranges
  (10.x, 172.16-31.x, 192.168.x, 100.64.x). There's no option to scan anything else, on purpose.
  Very large networks are cut down to the /24 around you.
- It does **not** attack, deauth, kick, block or slow down devices, guess passwords, or intercept
  anyone's traffic. It sends ordinary pings, one empty UDP packet per address, and a quick check of
  a few common ports.
- Router support is **read-only**.
- Scanning a network that isn't yours (an office, a café, a campus, the neighbour's WiFi) may break
  its rules or the law where you live. If you're not sure, ask whoever runs it first.
- Found someone on your WiFi who shouldn't be there? Change your WiFi password in your router's settings.

## 🔒 Privacy

- Everything stays on your computer. Labels and "first seen" times live in a small JSON file in
  your config folder (`~/.config/whos-on-my-wifi` on Linux; override with `WHOSONMYWIFI_HOME`).
- The web dashboard listens on `127.0.0.1` only, checks the `Host` header and needs a per-run token for changes.
- The Report Card contains counts and device types only.

## 🛠️ How it works

1. Finds your IP, subnet and gateway from the OS.
2. Pings every address and sends one empty UDP packet to make the OS fill its ARP table.
3. Reads the ARP table: that's the device list (IP + MAC).
4. Looks up the vendor from the first half of the MAC, the name via mDNS / reverse DNS, and checks a few ports.
5. Scores each device against the [fingerprint rules](src/whosonmywifi/data/fingerprints.json). Highest score wins.
6. Optionally merges data from your router plugin and asks an AI about the leftovers.

Standard library only. Zero runtime dependencies.

## 🤝 Contributing

This project is built to be easy to contribute to, even for a first PR:

- 📱 **Add a device fingerprint** (one line of JSON): see [CONTRIBUTING.md](CONTRIBUTING.md#add-a-device-fingerprint)
- 🔌 **Add a router plugin** (OpenWrt, TP-Link, ZTE/Huawei ONT...): see [docs/ROUTER_PLUGINS.md](docs/ROUTER_PLUGINS.md)
- 🌏 **Add a language**: see [CONTRIBUTING.md](CONTRIBUTING.md#add-a-language)
- 🧩 **Pick a good first issue**: [docs/GOOD_FIRST_ISSUES.md](docs/GOOD_FIRST_ISSUES.md)

Using an AI coding agent? [AGENTS.md](AGENTS.md) and [CLAUDE.md](CLAUDE.md) explain the layout and the rules.

## 📄 License

[MIT](LICENSE). The promo video in `promo/` uses [Remotion](https://remotion.dev), which has its own license; see [promo/README.md](promo/README.md).

<div align="center">

If this found a stranger on your WiFi, give it a ⭐ and share your Report Card with **#WhosOnMyWiFi**

</div>
