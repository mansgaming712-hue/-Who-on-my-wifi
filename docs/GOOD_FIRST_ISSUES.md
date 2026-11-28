# Good first issues

**English** · [Bahasa Indonesia](#bahasa-indonesia)

Pick one, comment on (or open) the matching GitHub issue so nobody doubles up, and send a PR.
New here? Start with the 🟢 ones. Read [CONTRIBUTING.md](../CONTRIBUTING.md) first.

## 🟢 Easy

- **More device fingerprints.** Your smart plug, CCTV, TV box or phone shows up as `unknown`? Add a rule to
  `data/fingerprints.json` and a test. Popular wishes: Xiaomi Mi Box, IndiHome STB, Tapo cameras, Imou, Tuya bulbs,
  Huawei/Honor phones, Kindle, Steam Deck, Nintendo Switch.
- **Better short vendor names.** Teach `oui.short_vendor()` to turn long IEEE names into the brand people know.
- **Another language.** Javanese, Sundanese, Malay, Spanish... see "Add a language" in CONTRIBUTING.md.
- **Typos and wording** in either README or the UI. Native Indonesian speakers: make it sound less stiff!
- **Dark/light theme toggle** for the dashboard.

## 🟡 Medium

- **NetBIOS / LLMNR names** for Windows PCs that don't answer mDNS (stdlib only).
- **SSDP / UPnP discovery** to name smart TVs and media boxes.
- **Export to CSV** (`wifiwho scan --csv`).
- **PNG export of the Report Card** without extra dependencies, or a "copy to clipboard" button in the dashboard.
- **Per-device history**: how long a device has been online today, from the scans the watcher already does.
- **Sort and filter buttons** in the dashboard list (new first, unknown first, most traffic).
- **Desktop notification icons** and click-to-open-dashboard on each OS.

## 🔴 Bigger

- **Router plugins**: OpenWrt, TP-Link, ZTE / Huawei / FiberHome ONTs, UniFi, ASUSWRT, pfSense / OPNsense.
  See [ROUTER_PLUGINS.md](ROUTER_PLUGINS.md). Read-only, always.
- **MikroTik extras**: read Kid Control / per-device rate limits and show them next to traffic (read-only).
- **IPv6 neighbours** (`ip -6 neigh`) shown alongside IPv4.
- **A small history chart** in the dashboard of how many devices were on over the day.

Out of scope, please don't send these: scanning other networks or public IPs, kicking/blocking/deauth,
password guessing, traffic sniffing, anything that writes to a router.

---

## Bahasa Indonesia

Pilih satu, komen di issue GitHub-nya (atau bikin issue baru) biar nggak dobel, terus kirim PR.
Baru pertama kali? Mulai dari yang 🟢. Baca [CONTRIBUTING.md](../CONTRIBUTING.md) dulu.

- 🟢 **Tambah fingerprint perangkat**: colokan pintar, CCTV, STB IndiHome, TV box atau HP kamu kebaca `unknown`?
  Tambah aturan di `data/fingerprints.json` plus tesnya.
- 🟢 **Rapikan nama vendor** di `oui.short_vendor()`.
- 🟢 **Bahasa baru**: Jawa, Sunda, Melayu, dll.
- 🟢 **Perbaiki kata-kata** di README atau UI biar lebih luwes.
- 🟡 **Nama NetBIOS / LLMNR** buat PC Windows, **SSDP / UPnP** buat smart TV, **export CSV**, **export PNG Rapor WiFi**,
  **riwayat per perangkat**, **tombol urut dan filter** di dashboard.
- 🔴 **Plugin router**: OpenWrt, TP-Link, ONT ZTE / Huawei / FiberHome, UniFi, ASUSWRT, pfSense / OPNsense (read-only).
- 🔴 **Fitur MikroTik**: tampilkan Kid Control / limit per perangkat (cuma baca), **IPv6**, **grafik riwayat**.

Yang nggak bakal diterima: scan jaringan lain atau IP publik, nendang/blokir/deauth, nebak password, nyadap trafik,
dan apa pun yang nulis ke router.
