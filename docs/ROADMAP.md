# Roadmap

[English](#english) · [Bahasa Indonesia](#bahasa-indonesia)

## English

The goal: a free, open-source network monitor that a home, a boarding house (kos), an office or a multi-site
business can run on their own hardware, with the depth of a commercial monitoring suite and a calm, clean
interface. Advanced options stay tucked away until you need them.

The rules don't change as it grows: it only looks at networks you own or are allowed to monitor, it never attacks
or disconnects a device, routers are read-only, and a number it can't measure is shown as unavailable, never
estimated.

### Done

- Device discovery: ping sweep, ARP table (stale entries re-checked on Linux), UPnP, mDNS, NetBIOS, reverse DNS.
- Brand from the IEEE vendor list (`wifiwho update-oui`), private random MACs labeled as such.
- DHCP host names and vendor class (option 60) from MikroTik leases, used for the device type; names typed on
  the router are marked as such.
- Device type with a confidence level (sure, likely, a guess).
- Evidence for every device: each fact with its source and time (`wifiwho scan --evidence`, `--json`, dashboard).
- Per-device traffic from a MikroTik router (read-only API).
- Local dashboard, terminal table, JSON output, English and Bahasa Indonesia.
- Alerts when a new device joins or a named device drops off (`watch`).
- Always-on monitor with an authorisation record, SQLite history, retention, and alerts by Telegram, email or
  webhook (`monitor`, `history`).
- Speed test with history, WiFi Report Card, Dockerfile.
- Business mode: local accounts (admin, viewer), hashed passwords, sign-in lockout, audit log (`users`,
  `web --business`). Home mode stays login-free.
- Dashboard from another computer: business mode with HTTPS and your own certificate (`web --lan`).
- New dashboard: overview, sortable device table, light and dark modes, phone and desktop.
- Path to the internet: this computer, router, modem/ONT and the ISP's first hops with times, from traceroute.
- Kos preset: rooms, rooms online and traffic per room from the router (`web --preset kos`, `rooms`).
- Ping time per device on every scan; History view with devices online, router uptime and ping, and uptime per
  device from the monitor's history.
- Multi-site: agents report to a central server with a token per site; Sites view with each site's state
  (`central`, `[central]`).
- Router and modem/ONT brand, model and firmware, read without signing in, with source and confidence.
- Switches over SNMP v2c (read only): which port each device is on, and LLDP neighbours (`snmp`).
- Events to syslog or a SIEM (RFC 5424, CEF or JSON over udp, tcp or TLS), and `export` for history.
- PDF and CSV audit reports (`audit`).
- Docker image as a non-root user, and Docker Compose for the monitor, dashboard and central server.
- Topology view: router, switches, access points and the devices on each port, from LLDP and MAC tables over
  read-only SNMP, following LLDP neighbours inside your own network (`[snmp]`).
- Sensors: ping, TCP port, HTTP(S) and DNS checks with OK / Warning / Down thresholds and alerts on status changes
  (`[sensor:...]`).
- Prometheus `/metrics` (bearer token in business mode) and a ready Grafana dashboard.
- The audit report by email, daily, weekly or monthly (`[report]`, `monitor --send-report`).
- Install from PyPI (`pipx install whos-on-my-wifi`), a release workflow with trusted publishing, and a Windows
  .exe that needs no Python.

### Next

1. **ONT stats plugins:** read-only optical power, line state and leases for common fibre ONTs (Huawei, ZTE,
   FiberHome). Their pages differ per ISP firmware and need a sign-in, so each one needs pages captured from a real
   ONT first. Samples are welcome in an issue (with addresses, MACs and serial numbers removed).
2. **SNMPv3** (read only, with authentication and encryption), for `snmp` and the Topology view.
3. **Testing against real hardware:** switch reads, topology and sensors are only tested against fakes so far.
   Reports from real switches (with addresses and MACs removed) are welcome.

### Planned

- Interface counters from switches, and SNMP sensors for bandwidth and errors.
- VLANs in the Topology view.
- A code-signed Windows .exe.
- Receiving syslog from routers and access points.
- More router plugins (OpenWrt, TP-Link, UniFi-compatible controllers) through the plugin system.

### Won't do

- Reading the content of anyone's traffic, ARP spoofing, deauth, blocking or kicking devices.
- Scanning networks other than the one this computer is on.
- Tracking a person's movements or habits.

## Bahasa Indonesia

Tujuannya: alat pantau jaringan gratis dan open source yang bisa dipakai di rumah, kos, kantor, sampai bisnis
dengan banyak cabang, di perangkat sendiri, dengan fitur selengkap software monitoring berbayar dan tampilan yang
tenang dan bersih. Opsi lanjutan disimpan rapi sampai kamu butuh.

Aturannya tetap sama walaupun fiturnya nambah: cuma melihat jaringan milik kamu atau yang kamu diizinkan pantau,
nggak pernah menyerang atau memutus perangkat, router cuma dibaca, dan angka yang nggak bisa diukur ditulis
"nggak tersedia", nggak pernah dikira-kira.

### Sudah jadi

- Pencarian perangkat: ping sweep, tabel ARP (entri lama dicek ulang di Linux), UPnP, mDNS, NetBIOS, reverse DNS.
- Merek dari daftar vendor IEEE (`wifiwho update-oui`), MAC acak ditandai jelas.
- Nama host dan vendor class DHCP (option 60) dari lease MikroTik, dipakai untuk menebak jenis; nama yang diketik
  di router ditandai.
- Jenis perangkat dengan tingkat keyakinan (yakin, kemungkinan, tebakan).
- Bukti untuk tiap perangkat: tiap data dengan sumber dan waktunya (`wifiwho scan --evidence`, `--json`, dashboard).
- Pemakaian per perangkat dari router MikroTik (API, cuma baca).
- Dashboard lokal, tabel terminal, output JSON, Bahasa Inggris dan Indonesia.
- Notifikasi waktu ada perangkat baru atau perangkat yang dikasih nama hilang (`watch`).
- Monitor nonstop dengan catatan izin, riwayat SQLite, batas simpan, dan alert lewat Telegram, email atau webhook
  (`monitor`, `history`).
- Tes kecepatan dengan riwayat, Rapor WiFi, Dockerfile.
- Mode bisnis: akun lokal (admin, viewer), password di-hash, akun dikunci setelah salah berkali-kali, log audit
  (`users`, `web --business`). Mode rumah tetap tanpa login.
- Dashboard dari komputer lain: mode bisnis dengan HTTPS dan sertifikat sendiri (`web --lan`).
- Dashboard baru: ringkasan, tabel perangkat yang bisa diurutkan, mode terang dan gelap, HP dan desktop.
- Jalur ke internet: komputer ini, router, modem/ONT dan hop pertama ISP beserta waktunya, dari traceroute.
- Preset kos: kamar, kamar yang online dan pemakaian per kamar dari router (`web --preset kos`, `rooms`).
- Waktu ping tiap perangkat di tiap scan; tampilan Riwayat dengan perangkat online, uptime dan ping router, dan
  uptime tiap perangkat dari riwayat monitor.
- Multi-lokasi: agen lapor ke server pusat dengan token per lokasi; tampilan Lokasi dengan keadaan tiap lokasi
  (`central`, `[central]`).
- Merek, model dan firmware router dan modem/ONT, dibaca tanpa login, beserta sumber dan tingkat keyakinannya.
- Switch lewat SNMP v2c (cuma baca): perangkat ada di port mana, dan tetangga LLDP (`snmp`).
- Kejadian ke syslog atau SIEM (RFC 5424, CEF atau JSON lewat udp, tcp atau TLS), dan `export` untuk riwayat.
- Laporan audit PDF dan CSV (`audit`).
- Image Docker sebagai user biasa (bukan root), dan Docker Compose untuk monitor, dashboard dan server pusat.
- Tampilan Topologi: router, switch, access point dan perangkat di tiap port, dari LLDP dan tabel MAC lewat SNMP
  cuma-baca, sambil mengikuti tetangga LLDP di dalam jaringan kamu sendiri (`[snmp]`).
- Sensor: cek ping, port TCP, HTTP(S) dan DNS dengan batas OK / Peringatan / Mati dan alert waktu statusnya berubah
  (`[sensor:...]`).
- `/metrics` Prometheus (bearer token di mode bisnis) dan dashboard Grafana siap pakai.
- Laporan audit lewat email, harian, mingguan atau bulanan (`[report]`, `monitor --send-report`).
- Instal dari PyPI (`pipx install whos-on-my-wifi`), workflow rilis dengan trusted publishing, dan .exe Windows yang
  nggak butuh Python.

### Berikutnya

1. **Plugin statistik ONT:** baca-saja untuk daya optik, status jalur dan lease ONT fiber yang umum (Huawei, ZTE,
   FiberHome). Halamannya beda per firmware ISP dan butuh login, jadi tiap plugin butuh contoh halaman dari ONT asli
   dulu. Contohnya boleh dikirim lewat issue (alamat, MAC dan nomor seri dihapus dulu).
2. **SNMPv3** (cuma baca, dengan autentikasi dan enkripsi), untuk `snmp` dan tampilan Topologi.
3. **Tes ke perangkat asli:** pembacaan switch, topologi dan sensor sejauh ini cuma dites ke perangkat palsu.
   Laporan dari switch asli (alamat dan MAC dihapus dulu) sangat membantu.

### Direncanakan

- Counter interface dari switch, dan sensor SNMP untuk bandwidth dan error.
- VLAN di tampilan Topologi.
- File .exe Windows yang ditandatangani (code-signed).
- Menerima syslog dari router dan access point.
- Plugin router lain (OpenWrt, TP-Link, controller yang kompatibel UniFi) lewat sistem plugin.

### Nggak akan dibuat

- Membaca isi trafik siapa pun, ARP spoofing, deauth, memblokir atau menendang perangkat.
- Scan jaringan selain jaringan tempat komputer ini nyambung.
- Melacak pergerakan atau kebiasaan seseorang.
