# Who's On My WiFi

[English](README.md) · **Bahasa Indonesia**

Lihat semua perangkat di WiFi kamu sendiri: kira-kira itu apa, buatan siapa, dan pernah kelihatan sebelumnya atau belum.
Jalan di komputer kamu. Tanpa akun, tanpa cloud, tanpa root, tanpa dependency.

> Mau ngurus NOC untuk ISP atau jaringan perusahaan (banyak lokasi, SNMPv3, BGP/RPKI, MFA, HTTPS post-quantum)?
> Lihat **[NexusNOC](https://github.com/mansgaming712-hue/NexusNOC)**, saudaranya yang lebih besar. Who's On My WiFi tetap jadi alat kecil tanpa dependency
> untuk rumah, kos dan kantor kecil.

[![CI](https://github.com/mansgaming712-hue/whos-on-my-wifi/actions/workflows/ci.yml/badge.svg)](https://github.com/mansgaming712-hue/whos-on-my-wifi/actions/workflows/ci.yml)
[![CodeQL](https://github.com/mansgaming712-hue/whos-on-my-wifi/actions/workflows/codeql.yml/badge.svg)](https://github.com/mansgaming712-hue/whos-on-my-wifi/actions/workflows/codeql.yml)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3b4a43)
![Tanpa dependency](https://img.shields.io/badge/dependencies-0-3b4a43)
![MIT](https://img.shields.io/badge/license-MIT-3b4a43)

<img src="docs/img/demo.gif" alt="Peta radar di dashboard: router di tengah, perangkat di sekelilingnya, garis sapuan lewat di atasnya" width="100%">

```bash
pipx install whos-on-my-wifi
wifiwho web --lang id        # peta live di browser
wifiwho web --demo --lang id # sama, pakai perangkat palsu
```

## Bisa apa aja

- **Peta radar live** di browser. Perangkat yang belum kamu kasih nama ditandai, yang baru berdenyut.
- **Nemuin perangkat di jaringan tempat kamu nyambung**: ping dan ARP sweep, nama dari mDNS, NetBIOS, UPnP dan DNS, merek dari daftar IEEE (35.000+ pembuat, sudah dibundel).
- **Bilang seberapa yakin.** Tiap tebakan jenis ditandai *yakin*, *kemungkinan* atau *tebakan*. HP yang pakai MAC acak (privat) ditandai begitu dan nggak pernah dikasih merek karangan.
- **Nangkep orang asing.** Kasih nama ke perangkat yang kamu kenal; yang baru atau belum dikenal langsung kelihatan. Juga ngasih tahu kalau ada perangkat yang muncul lagi setelah berhari-hari, atau yang offline sejak scan terakhir.
- **Mode pantau (watch)** dengan notifikasi desktop kalau ada perangkat baru masuk, plus `--offline-alert` kalau perangkat yang sudah kamu kasih nama hilang.
- **Pemakaian per perangkat yang beneran** dari router MikroTik (cuma baca). Tanpa itu, ditulis "nggak tersedia" dan nggak ada angka.
- **Tampilan Topologi**: router, switch, access point dan perangkat di tiap port, dibaca dari tabel LLDP dan MAC
  milik switch-nya sendiri lewat SNMP yang cuma baca.
- **Sensor**: cek ping, port TCP, halaman web (HTTP/HTTPS) dan DNS, dengan status OK / Peringatan / Mati dan
  notifikasi kalau statusnya berubah.
- **`/metrics` Prometheus dan dashboard Grafana**, plus laporan audit PDF lewat email, harian, mingguan atau bulanan.
- **Tes kecepatan internet** dengan riwayat lokal yang bisa kamu tunjukin ke ISP.
- **Rapor WiFi**, ukuran post 4:5 atau story 9:16. Cuma jumlah dan jenis: nggak ada IP, MAC atau nama.
- **Tebakan AI opsional** buat perangkat yang nggak ketebak aturan. Mati secara bawaan.
- **Bahasa Inggris dan Bahasa Indonesia** di terminal dan dashboard.

<img src="docs/img/dashboard-id.png" alt="Ringkasan dashboard mode terang: peta radar, empat angka utama dan daftar perangkat, data demo" width="100%">

<p>
<img src="docs/img/devices-dark-id.png" alt="Tampilan Perangkat mode gelap: tabel yang bisa diurutkan berisi jenis, IP, merek, ping, pemakaian dan status, data demo" width="74%">
<img src="docs/img/phone-id.png" alt="Dashboard di HP, mode gelap, data demo" width="22%">
</p>

<img src="docs/img/topology-id.png" alt="Tampilan Topologi mode gelap: router, dua switch dan satu access point, dengan perangkat di tiap port, data demo" width="100%">

Semua screenshot pakai data demo bawaan (`--demo`), yang ditandai "Data demo" oleh dashboard di setiap tampilan.

## Instal

Python 3.9 atau lebih baru, di Linux, macOS atau Windows.

```bash
pipx install whos-on-my-wifi                                   # disarankan
pip install whos-on-my-wifi                                    # atau pip biasa
pipx install git+https://github.com/mansgaming712-hue/whos-on-my-wifi   # versi pengembangan terbaru
```

**Windows, tanpa install Python:** download [wifiwho-windows-x64.exe](https://github.com/mansgaming712-hue/whos-on-my-wifi/releases/latest/download/wifiwho-windows-x64.exe) dari rilis terbaru, lalu
klik dua kali. Dashboard kebuka di browser; tutup jendela hitamnya untuk berhenti. File-nya belum ditandatangani
(code-signed), jadi Windows SmartScreen bisa muncul "Windows protected your PC": pilih *More info → Run anyway*, atau
cocokkan dulu file-nya dengan `SHA256SUMS` di [halaman rilis](https://github.com/mansgaming712-hue/whos-on-my-wifi/releases/latest). Dari terminal, .exe-nya bisa dipakai
seperti `wifiwho` (`wifiwho-windows-x64.exe scan`, `... --demo`).

Kamu dapat dua perintah yang sama persis: `whos-on-my-wifi` dan versi pendeknya `wifiwho`.
Semua perintah bisa pakai `--demo`, yang nampilin perangkat palsu dan nggak nge-scan apa pun.

**Docker (cuma Linux)**, karena container-nya harus pakai jaringan host supaya bisa lihat perangkat kamu:

```bash
docker build -t wifiwho https://github.com/mansgaming712-hue/whos-on-my-wifi.git
docker run --rm --network host wifiwho --demo --lang id
```

Image-nya jalan sebagai user biasa (uid 10001), bukan root. Untuk pemantauan nonstop ada `compose.yaml`; lihat
[Jalan pakai Docker Compose](#jalan-pakai-docker-compose).

## Cara pakai

```bash
wifiwho                         # scan sekarang, tampilkan tabel
wifiwho web                     # peta live di http://127.0.0.1:8787
wifiwho web --preset kos        # tampilan kos: kamar duluan
wifiwho rooms set 9c:2e:a1:5a:6b:21 Kamar 3  # masukkan perangkat ke kamar
wifiwho path                    # 4 lompatan pertama ke internet, plus waktunya
wifiwho watch --notify          # kasih tahu kalau ada perangkat baru masuk
wifiwho watch --offline-alert   # ...dan kalau perangkat yang kukasih nama hilang
wifiwho speedtest               # tes kecepatan internet, simpan riwayatnya
wifiwho speedtest --history     # lihat hasil sebelumnya
wifiwho report -o rapor.svg     # Rapor WiFi
wifiwho report --story          # sama, 1080x1920 buat story
wifiwho known add 9c:2e:a1:5a:6b:21 "HP Mama"
wifiwho scan --json             # buat script
wifiwho scan --evidence         # sumber tiap data (ARP, ping, router, mDNS...)
wifiwho --lang en               # Bahasa Inggris
wifiwho update-oui              # perbarui daftar merek dari IEEE
```

Yang tampil di terminal (data demo):

```
   IP             Nama             Jenis                Merek              MAC                Pemakaian ↓/↑
─  ─────────────  ───────────────  ───────────────────  ─────────────────  ─────────────────  ─────────────
✓  192.168.88.1   MikroTik-hAP     Router               MikroTik           48:8f:5a:11:22:01  0/0
•  192.168.88.10  Laptop Arsya     Laptop / PC          ASUS               f0:2f:74:aa:bb:10  2.7M/508k
?  192.168.88.11  Ayu-MacBook-Air  Laptop / PC          Apple              8c:85:90:33:44:11  5.3M/992k
✓  192.168.88.30  TV Ruang Tamu    Smart TV             LG                 c8:08:e9:10:20:30  15.6M/505k
!  192.168.88.66  -                HP?                  MAC acak (privat)  de:ad:be:ef:66:66  34.5M/4.9M

Ketemu 13 perangkat dalam 4.2 detik.
! 1 perangkat belum pernah kelihatan sebelumnya di jaringan ini.
↩ PS5-Kamar muncul lagi setelah 12 hari menghilang.
↓ 1 perangkat offline sejak scan terakhir: Laptop Papa
Jenis yang ada ? di belakangnya cuma tebakan lemah (petunjuknya cuma satu, misal merek atau MAC acak).
```

`✓` sudah dikasih nama · `•` komputer ini · `?` belum dikasih nama · `!` belum pernah kelihatan di jaringan ini.
Scan pertama di sebuah jaringan cuma mencatat apa yang ada, jadi belum ada yang "baru" sampai scan kedua.

## Dashboard

`wifiwho web` punya enam tampilan, plus **Lokasi** kalau ada beberapa lokasi yang lapor ke situ. Tiap tampilan
cuma menunjukkan yang diukur; yang nggak diukur ditandai nggak tersedia.

- **Ringkasan:** peta, beberapa angka, sensor dan daftar perangkat. Klik perangkat untuk detail dan asal tiap
  datanya.
- **Perangkat:** tabel yang bisa diurutkan, dengan filter (baru, belum dikenal, MAC privat, offline).
- **Kamar:** untuk kos dan rumah bersama (`--preset kos`). Kamar mana yang ada perangkat online, dan pemakaian tiap
  kamar kalau diukur router MikroTik. Cuma jumlahnya, nggak pernah apa yang dibuka orang. Admin mengatur kamar di
  detail perangkat atau pakai `wifiwho rooms`.
- **Jalur:** komputer ini > router kamu > modem/ONT di antaranya > ISP, dari `traceroute` sistem kamu (`tracert`
  di Windows) waktu kamu tekan **Lacak jalurnya**. Paling banyak 4 lompatan, paling sering sekali tiap 20 detik.
  Lompatan yang nggak menjawab ditampilkan nggak menjawab, nggak ditebak. Lalu router dan modem/ONT dimintai halaman
  web-nya sekali, tanpa login, untuk tahu merek, model dan firmware-nya kalau perangkatnya menampilkan itu (lihat di
  bawah).
- **Ping live** (di Jalur): tekan **Mulai ping live** untuk mengukur, kira-kira sedetik sekali, berapa lama komputer
  ini butuh buat nyampe ke Cloudflare, Google dan Microsoft, plus Quad9, OpenDNS, Amazon Web Services, Akamai dan
  GitHub di *Tampilkan layanan lain*. Tiap layanan menampilkan nilai sekarang, min / rata-rata / maks, jitter,
  percobaan yang hilang dan 60 percobaan terakhir sebagai grafik kecil. Yang diukur itu waktu membuka koneksi TCP ke
  port 443 (langsung ditutup, tanpa kirim data), bukan ping ICMP, jadi nggak butuh hak admin dan tetap jalan kalau
  ICMP diblok. Cuma daftar tetap itu yang dihubungi, dan berhenti sendiri kalau kamu pindah tab. Layanan yang nggak
  menjawab tampil nggak tersedia. Layanannya ditampilkan pakai nama dan lencana netral, bukan logonya: logo merek
  butuh izin dari perusahaannya.
- **Topologi:** router, switch dan access point, plus perangkat di balik tiap port, dari switch yang kamu tulis di
  monitor.ini (lihat [Topologi](#tampilan-topologi-lldp-dan-tabel-mac)). Dibaca waktu tampilannya kamu buka, paling
  sering sekali tiap 30 detik.
- **Lokasi:** satu baris per kantor atau cabang yang lapor ke server pusat (lihat *Banyak lokasi*): masih lapor atau
  nggak, jumlah perangkat di scan terakhirnya, uptime dan ping router, perangkat baru. Buka satu lokasi untuk lihat
  riwayatnya.
- **Riwayat:** jumlah perangkat online dan ping router selama 24 jam atau 7 hari, uptime tiap perangkat dan hasil cek
  tiap sensor, dari yang dicatat `wifiwho monitor`. Nggak ada yang diisi-isi di antara scan.

Tema terang dan gelap ikut sistem; tombol di sebelah pilihan bahasa buat menggantinya.

## Cara deteksinya, dan batasannya

Semua yang ditampilkan ada sumbernya, dan bisa kamu cek sendiri.

- **Daftar perangkat:** ping sweep plus tabel ARP dari OS. Di Linux, entri lama dari perangkat yang sudah pergi dicek ulang lalu dibuang. Perangkat yang lagi tidur bisa belum muncul sampai bangun.
- **Nama:** dari perangkatnya sendiri (mDNS, NetBIOS, UPnP), lalu DNS lokal, lalu DHCP lease MikroTik kamu. Sumbernya ditampilkan. Kosong kalau nggak ada yang jawab.
- **Merek:** separuh awal MAC, dari daftar IEEE. Kosong buat MAC acak (privat), karena itu dikarang sendiri sama HP-nya.
- **Jenis:** poin dari [aturan fingerprint](src/whosonmywifi/data/fingerprints.json) untuk nama, port terbuka, merek dan, kalau ada router MikroTik, vendor class DHCP yang dikirim perangkatnya (option 60, misalnya `android-dhcp-14` atau `MSFT 5.0`). Beberapa petunjuk yang cocok jadi *yakin*, satu petunjuk nama atau port *kemungkinan*, cuma merek atau skornya mepet *tebakan*. Selain itu "Nggak dikenal".
- **Pemakaian:** dari router MikroTik kamu, diukur beberapa detik. Tanpa itu ditulis "Nggak tersedia" dan nggak pernah dikira-kira.

**Cek sendiri.** `wifiwho scan --evidence` nampilin, untuk tiap perangkat, tiap data (IP, MAC, merek, nama, jenis, port, pemakaian), sumbernya dari mana, dan kapan. `wifiwho scan --json` isinya sama di bagian `evidence`, dan di dashboard ada di "Bukti" waktu kamu klik perangkatnya. Cocokkan IP dan MAC-nya dengan daftar DHCP di router atau dengan `arp -a`. Daftar cek lengkap untuk jaringan kamu ada di [docs/TESTING.md](docs/TESTING.md#bahasa-indonesia).

Yang nggak bisa dilihat, biar kamu tahu di mana bisa salah:

- **MAC privat (acak):** kebanyakan HP bikin MAC sendiri untuk tiap jaringan. Mereknya nggak bisa diketahui dari situ, jadi ditulis "MAC acak (privat)" tanpa merek, dan jenisnya ditandai sebagai tebakan.
- **Perangkat yang nggak balas ping:** banyak HP dan smart TV nggak jawab ping. Tetap muncul kalau ada di tabel ARP, jawab UPnP, atau ada di daftar DHCP router, tapi perangkat yang diam dan belum kirim apa-apa bisa nggak kelihatan.
- **Entri ARP lama:** OS nyimpen alamat perangkat sebentar setelah perangkatnya pergi. Di Linux entri itu dicek ulang lalu dibuang. Di macOS dan Windows, perangkat yang baru pergi bisa masih muncul beberapa menit.
- **Perangkat yang lagi tidur:** HP yang layarnya mati bisa nggak muncul sampai bangun. Scan lagi, atau sambungkan router supaya daftar DHCP-nya ikut dibaca.
- **Jaringan lain:** cuma jaringan tempat komputer ini nyambung yang kelihatan. Perangkat di jaringan tamu atau VLAN lain nggak kelihatan.
- **Jaringan yang cuma IPv6:** komputer ini butuh alamat IPv4. Di jaringan yang cuma IPv6, ditulis jaringannya nggak kedeteksi.
- **Fingerprint DHCP:** yang dibaca cuma vendor class (option 60), dari lease MikroTik. iPhone, Mac dan kebanyakan perangkat smart home nggak ngirim itu. Daftar option 55 nggak tersedia lewat API router, jadi nggak dipakai.

## Untuk kantor dan perusahaan: apa yang ada, dan apa yang belum

Alat yang sama bisa dipakai dari satu rumah sampai beberapa kantor. Semua di bawah ini gratis dan open source,
jalan di komputer kamu sendiri dan nggak mengirim apa pun ke kami. Sudah di-build dan dites di CI, tapi belum
pernah dijalankan di perusahaan besar, jadi coba dulu di satu lokasi.

<img src="docs/img/sites-id.png" alt="Tampilan Lokasi: status tiap kantor, perangkat di scan terakhir, router bisa dijangkau, ping dan perangkat baru, data demo" width="100%">

| Kebutuhan | Yang kamu dapat | Bagian |
| --- | --- | --- |
| Pantau tiap lokasi 24/7 | Scan terjadwal, riwayat, notifikasi (Telegram, email, webhook) | [Pemantauan nonstop](#pemantauan-nonstop-kantor-ke-atas) |
| Siapa yang boleh lihat dashboard | Akun lokal, peran admin dan viewer, audit log, HTTPS di LAN | [Mode bisnis](#mode-bisnis-login-dan-peran) |
| Banyak kantor dalam satu tampilan | Agen lapor ke server pusat, satu token per lokasi | [Banyak lokasi](#banyak-lokasi-multi-site) |
| Perangkat nyambung ke port switch mana | SNMP v2c dan LLDP, cuma baca | [Switch](#switch-perangkat-ada-di-port-mana-snmp-lldp) |
| Peta jaringan | Tampilan Topologi dari LLDP dan tabel MAC | [Topologi](#tampilan-topologi-lldp-dan-tabel-mac) |
| Server, printer atau website masih jalan? | Sensor ping, TCP, HTTP(S) dan DNS dengan notifikasi | [Sensor](#sensor-ping-tcp-http-dns) |
| Grafik di Grafana sendiri | `/metrics` Prometheus (pakai token di mode bisnis) dan dashboard siap pakai | [Prometheus dan Grafana](#prometheus-dan-grafana) |
| Log masuk ke SIEM | Syslog (RFC 5424, CEF, JSON) lewat udp, tcp atau TLS | [SIEM](#log-ke-siem-syslog-cef-json) |
| Bukti untuk audit | Laporan PDF dan CSV dari riwayat, bisa juga dikirim terjadwal lewat email | [Laporan audit](#laporan-audit-pdf-dan-csv) |
| Jalan sebagai layanan | Image Docker tanpa root dan file Compose | [Docker Compose](#jalan-pakai-docker-compose) |

<p align="center"><img src="docs/img/audit-id.png" alt="Bagian atas laporan audit jaringan PDF: periode, tanda data demo, angka utama dan awal tabel perangkat" width="600"></p>

### Yang belum ada

Supaya bisa kamu rencanakan:

| Bagian | Kondisinya sekarang |
| --- | --- |
| Login | Akun lokal di tiap dashboard. Belum ada single sign-on (SAML, OIDC, LDAP) dan login dua langkah. |
| SNMP | Baru v2c, belum v3. Community-nya lewat LAN tanpa enkripsi. |
| Perangkat asli | Pembacaan switch, topologi dan sensor dites di CI ke switch palsu dan server tes lokal, belum ke switch asli. Belum ada yang dites ke SIEM asli atau modem ISP dari sini. |
| Grafana | JSON dashboard-nya dicek di CI (JSON valid, tiap query pakai metrik yang memang ada di `/metrics`). Belum pernah di-import ke Grafana yang jalan dari sini. |
| Ukuran jaringan | Satu scan maksimal 1.024 alamat (range yang lebih besar dipotong ke /24 di sekitar komputer). Untuk jaringan yang lebih besar, jalankan satu agen per segmen dengan server pusat. |
| Topologi | Maksimal 64 switch sekali baca. Belum ada VLAN, kecepatan atau error port, dan tampilan spanning-tree. Perangkat WiFi tampil di balik port access point-nya, bukan per radio access point. |
| Sensor | Maksimal 50, dicek sekali tiap siklus monitor (bawaannya 5 menit), dari satu komputer itu saja. Belum ada sensor interface atau bandwidth lewat SNMP. |
| Server pusat | Belum ada high availability, allow-list IP per agen, atau mutual TLS. |
| Rilis | Paket PyPI dan .exe Windows baru muncul di rilis bertag yang pertama. File .exe-nya belum ditandatangani (code-signed). |
| Dukungan | Nggak ada sertifikasi (SOC 2, ISO 27001) dan nggak ada dukungan berbayar. Laporan keamanan lewat [SECURITY.md](SECURITY.md). |
| Alat apa ini | Alat ini melihat perangkat dan, dengan MikroTik, pemakaiannya. Ini bukan firewall, IDS, atau pengganti NAC kamu. |

Butuh lebih dari ini (SNMPv3, counter interface, bukti BGP/RPKI, Helm/Kubernetes)? Itu yang jadi fokus
[NexusNOC](https://github.com/mansgaming712-hue/NexusNOC).

## Pemantauan nonstop (kantor ke atas)

`wifiwho monitor` jalan 24 jam di satu komputer per lokasi, nyimpen riwayat scan, dan ngirim notifikasi kalau
ada perangkat masuk, hilang, atau muncul lagi setelah berhari-hari.

```bash
wifiwho monitor --init          # nulis monitor.ini buat diedit
wifiwho monitor --test-alert    # satu pesan tes ke tiap saluran
wifiwho monitor                 # scan tiap 5 menit, terus-terusan
wifiwho monitor --once          # sekali scan, buat cron atau systemd timer
wifiwho history events          # apa aja yang terjadi (juga: devices, scans, --json)
```

- **Izin dulu.** Config-nya harus nyebut jaringan lokasi itu dan `authorized = yes`, plus siapa yang ngizinin.
  Sebelum itu monitor nolak jalan, dan nolak juga di jaringan selain yang disebut.
- **Notifikasi** lewat Telegram, email (SMTP) atau webhook JSON (Slack, Teams, Mattermost, n8n), dalam Bahasa
  Inggris atau Indonesia. Webhook bisa ditandatangani pakai HMAC-SHA256.
- **Rahasia nggak pernah ditaruh di file config.** Token bot, password SMTP, secret webhook dan password router
  diambil dari environment variable, dan config ditolak kalau isinya ada rahasia.
- **Riwayat** disimpan di file SQLite lokal, dihapus otomatis setelah 90 hari (bisa diatur). Kolom pemakaian tetap
  kosong kalau nggak diukur router.
- Notifikasi bawa nama, IP dan MAC perangkat ke saluran yang kamu pilih, jadi data itu sampai ke layanan tersebut.

## Mode bisnis: login dan peran

Untuk di rumah nggak perlu login. Untuk kantor atau komputer yang dipakai bareng, nyalakan login:

```bash
wifiwho users add budi --role admin      # nanya password (minimal 10 karakter)
wifiwho users add sari --role viewer
wifiwho web --business                   # dashboard sekarang minta masuk
wifiwho users audit                      # siapa yang masuk, siapa ganti nama apa
```

- **Peran:** admin bisa kasih nama perangkat; viewer cuma bisa lihat dan scan ulang. Tambah, hapus, ganti peran dan
  reset password pakai `wifiwho users` di komputer ini. Perubahan langsung berlaku, juga untuk yang sedang login.
- **Disimpan lokal:** `users.json` (cuma hash, cuma bisa dibaca user kamu) dan `audit.log` di folder config.
  Pasang `pip install "whos-on-my-wifi[argon2]"` untuk hash argon2id; kalau nggak, pakai scrypt.
- **Lokal secara bawaan:** dashboard cuma dengar di `127.0.0.1`. Cara paling gampang membukanya dari komputer lain
  adalah SSH tunnel (`ssh -L 8787:127.0.0.1:8787 kamu@komputer-itu`).
- **Dibuka ke jaringan kamu (opsional):** cuma di mode bisnis, cuma lewat HTTPS dengan sertifikat milikmu sendiri,
  dan cuma di alamat privat komputer ini:
  `wifiwho web --business --lan --tls-cert cert.pem --tls-key key.pem`. Kalau salah satu kurang, nggak mau jalan.
  Pakai sertifikat yang dipercaya perangkat kamu (misalnya dari CA kantor atau `mkcert`). Jangan pernah dibuka ke
  internet.
- **Sesi** berakhir setelah 2 jam nggak dipakai atau total 12 jam, dan waktu dashboard di-restart.

## Banyak lokasi (multi-site)

Satu komputer jadi server pusat; tiap lokasi lain menjalankan `wifiwho monitor` sebagai agen dan mengirim setiap
scan ke sana. Dashboard pusat lalu punya tampilan **Lokasi**.

```bash
# di komputer pusat
wifiwho central add "Cabang Bandung"     # nampilin token lokasi itu sekali; yang disimpan cuma hash-nya
wifiwho central serve                    # dengar di 127.0.0.1:8790
wifiwho web --business                   # tampilan Lokasi, dari file riwayat yang sama

# di komputer tiap lokasi, di monitor.ini
[central]
url = https://central.example.org        # https, atau http://127.0.0.1 lewat SSH tunnel
# dan token-nya di environment: WHOSONMYWIFI_AGENT_TOKEN=...
```

- **Satu token per lokasi.** Nama lokasi diambil dari token, bukan dari laporan, jadi satu lokasi nggak bisa
  nyamar jadi lokasi lain. `wifiwho central rotate <lokasi>` bikin token baru dan token lama langsung nggak
  berlaku; `remove` dan `list` untuk sisanya.
- **Terenkripsi, atau lokal.** Agen cuma mengirim lewat https (sertifikat dan namanya dicek; `ca =` menunjuk ke CA
  milikmu), atau http biasa ke 127.0.0.1 lewat SSH tunnel. Servernya sendiri dengar di 127.0.0.1; taruh di
  belakang VPN atau reverse proxy TLS, atau pakai `--lan --tls-cert --tls-key` di alamat privat komputer ini.
  Jangan dibuka ke internet tanpa salah satu itu.
- **Dicek sebelum disimpan.** Laporan harus dari jaringan privat, alamat privat, MAC valid, angka masuk akal,
  waktu yang baru, dan maksimal 2 MB. Selain itu ditolak dan dicatat di audit log. Token salah dibatasi per alamat;
  token yang benar tetap bisa masuk.
- **Nggak ada yang hilang waktu koneksi putus.** Agen nyimpen sampai 50 laporan yang belum terkirim dan
  mengirimnya, yang paling lama dulu, begitu server nyala lagi.
- **Privasinya sama seperti satu lokasi:** laporan bawa hasil scan (nama, IP, MAC) ke server milikmu sendiri, nggak
  lebih, dan nggak ada yang dikirim ke pihak ketiga.

## Switch: perangkat ada di port mana? (SNMP, LLDP)

Di managed switch yang SNMP-nya nyala, `wifiwho snmp` membaca perangkat mana ada di belakang port mana, dan switch,
router, atau access point lain apa yang tercolok (LLDP).

```bash
export WHOSONMYWIFI_SNMP_COMMUNITY=community-read-only-kamu
wifiwho snmp 192.168.88.2          # atau --json
wifiwho snmp --demo                # switch palsu, nggak ada yang dihubungi
```

- **Cuma baca.** Yang dikirim cuma permintaan Get dan GetBulk; kodenya memang nggak bisa bikin permintaan Set.
  Kasih community yang read-only.
- **Cuma jaringan kamu.** Switch-nya harus punya alamat IPv4 privat. Community diambil dari environment, nggak
  pernah dari file atau baris perintah, dan nggak pernah disimpan.
- **Baru SNMP v2c.** v2c mengirim community tanpa enkripsi di LAN, jadi kalau bisa taruh SNMP di jaringan
  manajemen. SNMPv3 belum didukung.
- Balasan switch dianggap nggak bisa dipercaya: setiap panjang dicek, pembacaan berhenti di 5.000 baris atau 30
  detik, dan switch yang menjawab berputar-putar ketahuan. Baru dites ke switch palsu, belum ke perangkat asli.

## Tampilan Topologi (LLDP dan tabel MAC)

Tampilan **Topologi** di dashboard menggambar router, switch dan access point kamu sebagai pohon, dengan tiap
perangkat di bawah port switch tempat dia kelihatan. Pakai SNMP cuma-baca yang sama dengan `wifiwho snmp`, untuk
switch yang kamu tulis di monitor.ini:

```ini
[snmp]
switches = 192.168.88.2, 192.168.88.3
follow_lldp = yes      ; ikut baca switch yang diumumkan tetangga LLDP di dalam jaringan kamu
max_switches = 16      ; 1 sampai 64
```

```bash
export WHOSONMYWIFI_SNMP_COMMUNITY=community-read-only-kamu
wifiwho web --lang id          # buka Topologi
wifiwho web --demo --lang id   # jaringan karangan, nggak ada yang dihubungi
```

- **Cuma waktu dilihat.** Switch dibaca waktu tampilannya kamu buka atau kamu tekan *Baca ulang*, paling sering sekali
  tiap 30 detik, dengan batas waktu untuk seluruh pembacaan. Nggak ada yang jalan di belakang.
- **Cuma jaringan kamu.** Tetangga LLDP cuma diikuti kalau alamat manajemennya ada di dalam `[site] network` atau /24
  dari switch yang kamu tulis, dan cuma alamat IPv4 privat yang dihubungi.
- **Cuma yang dibilang switch-nya.** Switch yang nggak menjawab digambar *Nggak dibaca*, dengan alasannya. Perangkat
  ditaruh di port yang MAC-nya paling sedikit, biasanya itu port tempat dia dicolok; sambungan antar switch dari LLDP.
  Lama nyala cuma ditampilkan kalau switch-nya melaporkan.
- Tanpa `[snmp] switches` atau community di environment, tampilannya bilang apa yang kurang, bukan menggambar
  sesuatu.

## Sensor (ping, TCP, HTTP, DNS)

`wifiwho monitor` juga bisa ngecek hal-hal yang langsung terasa kalau rusak: halaman web router, file server, port
printer, website toko, DNS. Tambahkan satu bagian per cek di monitor.ini:

```ini
[sensor:Halaman router]
type = http                   ; ping, tcp, http (http:// atau https://) atau dns
target = http://192.168.1.1/
warn_ms = 300                 ; lebih lambat dari ini jadi Peringatan
down_after = 3                ; gagal sebanyak ini berturut-turut jadi Mati

[sensor:File server]
type = tcp
target = 192.168.1.20
port = 445

[sensor:DNS internet]
type = dns
target = example.com
server = 1.1.1.1              ; opsional; kalau kosong pakai resolver komputer ini
```

<img src="docs/img/sensors-id.png" alt="Tampilan Riwayat, tabel Sensor: nama, yang dicek, status, bar nggak mati, rata-rata waktu dan cek terakhir, data demo" width="100%">

- **Status:** *OK*; *Peringatan* kalau lebih lambat dari `warn_ms` atau gagal kurang dari `down_after` kali
  berturut-turut; *Mati* setelah gagal `down_after` kali berturut-turut. Notifikasi dikirim ke saluran kamu (dan SIEM)
  cuma waktu statusnya berubah, bukan tiap cek, dan nggak diulang waktu monitor dinyalakan ulang.
- **Satu target per sensor.** Sensor ngecek satu host, satu port, satu URL atau satu nama: nggak ada range, CIDR
  atau sweep, jadi nggak bisa dipakai buat scan jaringan. Cek HTTP cuma baca baris status dan header, bukan isi
  halamannya.
- **Terukur atau nggak ada.** Waktunya adalah yang diukur. Cek yang gagal nggak punya waktu, tampil nggak tersedia,
  bukan 0.
- Hasilnya masuk ke file riwayat, kartu Sensor di Ringkasan, tampilan Riwayat, `/metrics` dan laporan audit.

## Prometheus dan Grafana

Dashboard menyediakan metrik Prometheus di `/metrics`: perangkat online, perangkat baru, router nyala dan ping-nya,
kapan tiap lokasi terakhir scan, dan status serta waktu tiap sensor. Di mode bisnis butuh login atau bearer token
(`WHOSONMYWIFI_METRICS_TOKEN`, minimal 24 karakter). Dashboard Grafana siap pakai ada di
[`docs/grafana/whos-on-my-wifi.json`](docs/grafana/whos-on-my-wifi.json). Nama metrik, contoh `prometheus.yml` dan
siapa yang boleh baca: [docs/METRICS.md](docs/METRICS.md#bahasa-indonesia).

## Log ke SIEM (syslog, CEF, JSON)

`wifiwho monitor` bisa mengirim setiap kejadian (perangkat baru, offline, online, balik lagi) ke syslog collector
atau SIEM. Tambahkan ini di `monitor.ini`:

```ini
[syslog]
host = 192.168.1.20
protocol = tls          # udp, tcp atau tls
format = rfc5424        # rfc5424, cef atau json
ca = /config/ca-saya.pem  # CA milikmu, kalau perlu
```

- udp atau tcp biasa cuma dikirim ke alamat privat (namanya di-resolve sekali dan alamat itu yang dipakai). Selain
  itu wajib `tls`, yang mengecek sertifikat dan namanya, minimal TLS 1.2.
- `rfc5424` menaruh datanya di structured data; `cef` dan `json` dibungkus dalam baris syslog. Setiap isian di-escape
  sesuai formatnya, jadi nama perangkat nggak bisa merusak baris log atau memalsukan isian.
- Format ini yang dibaca alat seperti Wazuh, Graylog, Splunk atau Elastic, tapi belum dites ke salah satunya. ID
  structured data-nya pakai nomor enterprise contoh 32473 dari RFC 5612.

Untuk menyerahkan riwayat ke alat lain sekali jalan, `wifiwho export` mencetak kejadian (atau `--what devices`
dengan `--format csv`):

```bash
wifiwho export --format cef --days 7 -o kejadian.cef     # json | cef | syslog | csv
```

## Laporan audit (PDF dan CSV)

`wifiwho audit` mengubah riwayat jadi laporan untuk audit atau atasan: periode, lokasi dan catatan izinnya, jumlah
scan, semua perangkat yang terlihat, dan semua kejadian.

```bash
wifiwho audit --days 30 -o audit-jaringan.pdf
wifiwho audit --format csv --site "Kantor pusat" -o perangkat.csv
wifiwho audit --demo -o contoh.pdf     # data demo, ditandai demo di setiap halaman
```

- Cuma yang tercatat: angkanya langsung dari file riwayat, nggak ada yang dikira-kira.
- Laporannya **memang** berisi nama, IP dan MAC, jadi anggap dokumen internal. File-nya cuma bisa dibaca kamu.
- PDF-nya cuma teks dan kotak: tanpa script, link atau form. Sel CSV yang diawali `=`, `+`, `-` atau `@` diberi
  `'` di depan, jadi nama perangkat nggak bisa jalan sebagai rumus spreadsheet.
- PDF pakai font Helvetica bawaan, yang mencakup huruf Eropa Barat; karakter lain tampil sebagai `?`.
- **Terjadwal lewat email:** tambahkan `[report] email = daily`, `weekly` atau `monthly` di monitor.ini, dan monitor
  mengirim PDF-nya lewat server `[email]` kamu. `wifiwho monitor --send-report` langsung mengirim satu, buat ngetes.
  Detailnya di [docs/METRICS.md](docs/METRICS.md#laporan-audit-lewat-email).

## Jalan pakai Docker Compose

`compose.yaml` menjalankan monitor dan dashboard (dan, dengan `--profile central`, server pusat):

```bash
mkdir config
docker compose run --rm --no-deps monitor monitor --sample > config/monitor.ini   # lalu edit
docker compose up -d
```

- Tiap container jalan sebagai uid 10001 dengan filesystem root read-only, semua capability Linux dibuang, dan
  `no-new-privileges`. Riwayat disimpan di volume `wifiwho-data` (mode 0700); `./config` di-mount read-only.
- Rahasia masuk ke `.env` (lihat `.env.example`), nggak pernah di `monitor.ini` atau di image.
- Pakai jaringan host, jadi cuma Linux, dan dashboard tetap dengar di 127.0.0.1.
- Tanpa root, `ping` perlu diizinkan host (`sysctl net.ipv4.ping_group_range="0 2147483647"`, bawaan di banyak
  distro). Kalau nggak, perangkat tetap ketemu dari tabel ARP, cuma kurang andal.

## Router dan modem/ONT saya merek apa?

Setelah jalurnya dilacak, router dan modem/ONT di sisi kamu dikenali **tanpa login**: satu `GET /` di port 80
(maksimal dua redirect ke alamat yang sama, 64 KB pertama), ditambah apa yang sudah diketahui scan (deskripsi UPnP
perangkat itu, nama jaringannya dan pembuat MAC-nya). Yang dibaca: header `Server`, judul halaman, dan versi firmware
kalau halamannya memang menampilkannya terbuka.

- Setiap hasil menyebut dari mana asalnya dan seberapa yakin (*yakin*, *kemungkinan*, *tebakan*). Kalau nggak ada
  yang cocok, ditulis **nggak terdeteksi**.
- Nggak pernah mengirim nama user atau password, nggak pernah mengisi form, nggak pernah mencoba password bawaan,
  dan nggak mencoba port atau halaman lain. Cuma alamat privat yang dihubungi.
- Polanya mencocokkan nama merek dan bentuk nomor model yang umum (ZTE, Huawei, FiberHome, Nokia, TP-Link,
  MikroTik dan lainnya). Belum dicek ke halaman asli semua firmware, jadi jawaban yang salah atau kosong masih
  mungkin. Membaca daya optik dan statistik jalur ONT masih butuh contoh halaman dari perangkat asli (bantuan
  dipersilakan).

## Pemakaian per perangkat (MikroTik)

Komputer di WiFi nggak bisa lihat trafik perangkat lain, dan tool ini nggak bakal pura-pura bisa.
Kalau router kamu MikroTik, pemakaian per perangkat dibaca langsung dari RouterOS:

```bash
export WHOSONMYWIFI_ROUTER_PASSWORD='...'   # atau nanti ditanya
wifiwho web --mikrotik 192.168.88.1 --router-user wifiwho
```

Yang dibaca: DHCP lease, tabel ARP dan trafik live (`/tool/torch`, atau counter simple queue).
**Nggak pernah ngubah apa pun** di router. [Panduan MikroTik](docs/MIKROTIK.md) nunjukin cara bikin user read-only.

## Tes kecepatan

`wifiwho speedtest` download dan upload beberapa detik ke tes kecepatan publik Cloudflare
(`speed.cloudflare.com`), cuma pas kamu jalanin, lalu hasilnya disimpan di komputer kamu.
`--history` nampilin hasil sebelumnya dengan grafik kecil. Pakai server lain yang endpoint-nya sama lewat
`WHOSONMYWIFI_SPEEDTEST_URL`. Kalau gagal, ditulis gagal dan nggak ada yang disimpan.

## Rapor WiFi

<p align="center"><img src="docs/img/report-card-id.png" alt="Rapor WiFi dengan nilai, jumlah dan jenis perangkat, data demo" width="360"></p>

Nilai dari A sampai F: turun untuk tiap perangkat yang belum dikasih nama, dan dua kali lebih cepat untuk yang baru.
Isinya cuma jumlah dan jenis perangkat, jadi aman di-posting. `wifiwho report --story` bikin versi 9:16.

## Tebakan AI (opsional)

Mati secara bawaan. Kalau dinyalain, yang dikirim cuma perangkat yang nggak ketebak aturan, beserta merek,
hostname, port terbuka dan bagian terakhir IP-nya. **Alamat MAC dan IP lengkap nggak pernah dikirim.**
Jawaban AI selalu ditandai *tebakan*.

- **Claude:** `--ai anthropic`, butuh `pip install "whos-on-my-wifi[anthropic]"` dan `ANTHROPIC_API_KEY`
- **OpenAI:** `--ai openai`, butuh `pip install "whos-on-my-wifi[openai]"` dan `OPENAI_API_KEY`
- **Gemini:** `--ai gemini`, butuh `pip install "whos-on-my-wifi[gemini]"` dan `GEMINI_API_KEY`
- **Ollama (lokal):** `--ai ollama`, butuh Ollama jalan (model bawaan `llama3.2`)
- **CLI apa aja:** `--ai command` dengan `WHOSONMYWIFI_AI_CMD="claude -p"` atau `"codex exec"`

Set sekali pakai `WHOSONMYWIFI_AI=ollama`. Pilih model pakai `--ai-model` atau `WHOSONMYWIFI_AI_MODEL`.

## Catatan etika dan hukum

**Cuma scan jaringan milik sendiri atau yang memang kamu kelola.**

- Yang di-scan cuma jaringan tempat komputer kamu nyambung sekarang, dan cuma rentang privat
  (10.x, 172.16-31.x, 192.168.x, 100.64.x). Sengaja nggak ada opsi buat scan yang lain.
  Jaringan besar dipotong jadi /24 di sekitar kamu.
- Tool ini **nggak** nyerang, deauth, nendang, blokir atau nge-lag-in perangkat, nggak nebak password,
  dan nggak nyadap trafik. Yang dikirim cuma ping biasa, satu paket UDP kosong per alamat, cek beberapa port umum,
  dan query nama standar (mDNS, NetBIOS, satu pesan pencarian UPnP).
- Dukungan router sifatnya **cuma baca**.
- Scan jaringan yang bukan punya kamu (kantor, kafe, kampus, WiFi tetangga) bisa melanggar aturan tempat itu
  atau hukum di daerah kamu. Kalau ragu, izin dulu ke pengelolanya.
- Nemu orang asing di WiFi kamu? Ganti password WiFi di pengaturan router.

## Keamanan dan privasi

- **Data kamu tetap di komputer kamu.** Label, riwayat dan pengaturan disimpan di file lokal di folder config
  (`~/.config/whos-on-my-wifi` di Linux; bisa diganti pakai `WHOSONMYWIFI_HOME`).
- **Cuma jaringan sendiri.** Yang di-scan cuma jaringan tempat komputer ini nyambung, rentang privat aja. Monitor
  nonstop juga butuh catatan izin tertulis di config-nya.
- **Nggak menyadap.** Nggak ada ARP spoofing, nggak merekam trafik, nggak ada yang memutus atau memperlambat
  perangkat. Router cuma dibaca.
- **Rahasia nggak masuk file.** Rahasia router, email, Telegram dan webhook diambil dari environment variable,
  nggak pernah dari file config atau log.
- **Dashboard dikunci.** Cuma dengar di `127.0.0.1`, kecuali kamu buka ke jaringan di mode bisnis lewat HTTPS
  (`--lan`). Ngecek header `Host`, butuh token per sesi untuk perubahan, dan mengirim header keamanan yang ketat.
- **Rahasia nggak masuk git.** `.gitignore` menahan file `.env`, key, sertifikat, database lokal, akun dan log.
  Pakai [`.env.example`](.env.example) sebagai daftar pengaturan. CI menjalankan scan rahasia di tiap push.
- **Koneksi keluar cuma kalau kamu minta:** tes kecepatan, `update-oui`, alert yang kamu atur, dan tebakan AI
  opsional (yang nggak pernah dapat MAC atau IP lengkap).
- **Dicek di tiap push:** tes di Ubuntu, macOS dan Windows, scan kode CodeQL, audit dependensi (`pip-audit`,
  `npm audit`), scan rahasia dan lint keamanan.
- **Login opsional (mode bisnis).** Akun cuma disimpan di komputer ini. Password disimpan sebagai hash scrypt
  (dari library standar Python), atau argon2id kalau extra `argon2` dipasang; nggak pernah sebagai teks biasa.
  Bcrypt nggak dipakai karena butuh paket tambahan di tiap instalasi. Lima kali salah mengunci akun itu lima menit,
  dan tiap login dan perubahan dicatat di log audit lokal.

Apa saja yang dicek, hasilnya, dan cara melapor masalah secara privat: [SECURITY.md](SECURITY.md#bahasa-indonesia).
Ini bukan janji bebas bug; kalau kamu nemu, tolong laporkan.

## Cara kerjanya

1. Baca IP, subnet dan gateway kamu dari OS.
2. Ping semua alamat dan kirim satu paket UDP kosong supaya OS ngisi tabel ARP, lalu cek ulang entri yang lama.
3. Kirim satu pesan pencarian UPnP dan tanya nama tiap perangkat (mDNS, NetBIOS), lalu DNS lokal.
4. Cari merek dari MAC dan cek beberapa port umum.
5. Kasih skor tiap perangkat pakai aturan fingerprint dan catat seberapa yakin hasilnya.
6. Opsional: gabungin data dari router dan tanya AI soal sisanya.

Cuma pakai standard library Python.

## Ikut kontribusi

Kontribusi kecil yang nyata sangat diterima:

- **Tambah fingerprint perangkat** (satu baris JSON): [CONTRIBUTING.md](CONTRIBUTING.md#add-a-device-fingerprint)
- **Tambah plugin router** (OpenWrt, TP-Link, ONT ZTE/Huawei): [docs/ROUTER_PLUGINS.md](docs/ROUTER_PLUGINS.md)
- **Tambah bahasa**: [CONTRIBUTING.md](CONTRIBUTING.md#add-a-language)
- **Ambil issue pemula**: [docs/GOOD_FIRST_ISSUES.md](docs/GOOD_FIRST_ISSUES.md#bahasa-indonesia)
- **Yang sudah jadi dan yang direncanakan**: [docs/ROADMAP.md](docs/ROADMAP.md#bahasa-indonesia)

Pakai AI coding agent? [AGENTS.md](AGENTS.md) ngejelasin struktur dan aturannya.
Issue dan PR boleh pakai Bahasa Indonesia atau Inggris.

## Lisensi

[MIT](LICENSE). Video promo di `promo/` pakai [Remotion](https://remotion.dev) yang punya lisensi sendiri; lihat [promo/README.md](promo/README.md).
