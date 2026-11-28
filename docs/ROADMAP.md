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

### Next

1. **ONT lease plugins:** read-only plugins for common fibre ONTs (Huawei, ZTE, FiberHome). Their web pages
   differ per ISP firmware and have no documented API, so each one needs pages captured from a real ONT first.
   Samples are welcome in an issue (with addresses and MACs removed).
2. **Reaching the dashboard from another computer:** only with business mode on and HTTPS with your own
   certificate. Until then, use an SSH tunnel.
3. **New interface:** device list and cards with clear status, a topology view
   (internet, ONT, router, access points and switches, devices) built from real data (traceroute hops, LLDP and
   SNMP where the gear supports it), light and dark modes, phone and desktop.
4. **Kos preset:** the owner names rooms and assigns devices to them, then sees which rooms are online and, with
   router access, traffic totals per room. Counts and volumes only, never what anyone is doing.
5. **Uptime and latency monitoring:** ping and port checks with history and charts, per device and per site.

### Planned

- Multi-site: lightweight agents at each site report to a central server (token auth, login required).
- SNMP v2c/v3 polling (read-only) for interface counters, uptime and LLDP neighbours.
- Syslog intake and SIEM export (JSON lines, CEF, syslog).
- PDF and CSV audit reports.
- Docker Compose for the monitor and central server.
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

### Berikutnya

1. **Plugin lease ONT:** plugin baca-saja untuk ONT fiber yang umum (Huawei, ZTE, FiberHome). Halaman web-nya
   beda-beda per firmware ISP dan nggak punya API resmi, jadi tiap plugin butuh contoh halaman dari ONT asli dulu.
   Contohnya boleh dikirim lewat issue (alamat dan MAC dihapus dulu).
2. **Buka dashboard dari komputer lain:** cuma dengan mode bisnis nyala dan HTTPS pakai sertifikat kamu sendiri.
   Sementara itu, pakai SSH tunnel.
3. **Tampilan baru:** daftar dan kartu perangkat dengan status yang jelas, peta topologi
   (internet, ONT, router, access point dan switch, perangkat) dari data asli (hop traceroute, LLDP dan SNMP kalau
   perangkatnya mendukung), mode terang dan gelap, HP dan desktop.
4. **Preset kos:** pemilik kasih nama kamar dan masukkan perangkat ke kamarnya, lalu lihat kamar mana yang online
   dan, kalau ada akses router, total pemakaian per kamar. Cuma jumlah dan volume, nggak pernah isi aktivitasnya.
5. **Pantau uptime dan latency:** cek ping dan port dengan riwayat dan grafik, per perangkat dan per lokasi.

### Direncanakan

- Multi-lokasi: agen ringan di tiap lokasi lapor ke server pusat (pakai token, wajib login).
- Polling SNMP v2c/v3 (cuma baca) untuk counter interface, uptime dan tetangga LLDP.
- Terima syslog dan ekspor ke SIEM (JSON lines, CEF, syslog).
- Laporan audit PDF dan CSV.
- Docker Compose untuk monitor dan server pusat.
- Plugin router lain (OpenWrt, TP-Link, controller yang kompatibel UniFi) lewat sistem plugin.

### Nggak akan dibuat

- Membaca isi trafik siapa pun, ARP spoofing, deauth, memblokir atau menendang perangkat.
- Scan jaringan selain jaringan tempat komputer ini nyambung.
- Melacak pergerakan atau kebiasaan seseorang.
