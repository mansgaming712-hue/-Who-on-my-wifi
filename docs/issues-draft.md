# Draft issues

**English** · [Bahasa Indonesia](#bahasa-indonesia)

Eight issues ready to copy into GitHub (title, labels, body). They come from what's listed under "Not there yet" in
the README and from [GOOD_FIRST_ISSUES.md](GOOD_FIRST_ISSUES.md). Each one keeps the project's rules: your own
network only, read-only towards routers and switches, standard library in the core, every user-facing string in
English and Bahasa Indonesia, and "unavailable" instead of a guessed number.

---

### 1. Topology: port labels overlap at a busy switch

**Labels:** `good first issue`, `dashboard`, `topology`

In the Topology view, when several devices hang off one switch, the port names next to the switch are drawn on top
of each other. Reproduce: `wifiwho web --demo`, open Topology, look at SW-Lantai-1.

**Done when:** each port name can be read (spread along its link, or shown on hover/focus with the same text for
keyboard users), in light and dark mode, at 375 px and 1440 px wide. No new strings unless needed (then EN + ID).

---

### 2. Show "went offline since the last scan" in the dashboard

**Labels:** `good first issue`, `dashboard`

The terminal already says "1 device(s) went offline since the last scan: Dad's laptop". The scan JSON has the same
list in `gone`, but the dashboard doesn't show it.

**Done when:** the Overview's summary bar shows the count and the names (named devices only, as the terminal does),
with new `w_*` keys in both `en` and `id` (`tests/test_i18n.py` checks they match), and a demo screenshot for the PR.

---

### 3. More sensor examples in the sample config

**Labels:** `good first issue`, `sensors`, `docs`

`wifiwho monitor --sample` has three commented `[sensor:...]` examples. Add a NAS (TCP 445), a printer (TCP 9100)
and a CCTV NVR web page (HTTP), using example addresses in 192.168.1.0/24.

**Done when:** a test uncomments every sensor example in `config.SAMPLE` and checks that it parses.

---

### 4. Sensor timeline in the History view

**Labels:** `dashboard`, `sensors`

The History view has one table row per sensor. Add a small timeline per sensor (OK / Warning / Down over the chosen
24 hours or 7 days), drawn on a canvas without libraries, from the rows in the `sensor_checks` table.

**Done when:** only checks that ran are drawn and gaps stay gaps (nothing is filled in), the colours match the
existing status dots, the chart has a text alternative, and `/api/history` (or a new endpoint) keeps the same auth
rules as the other history endpoints. Tests for the new data shape.

---

### 5. LLMNR names for Windows PCs

**Labels:** `discovery`

Some Windows PCs answer neither mDNS nor NetBIOS, so they show without a name. Add a reverse LLMNR query (UDP 5355,
RFC 4795), one standard query per address that's still unnamed, on the local network only.

**Done when:** the name source is shown as "LLMNR" in the evidence, replies are parsed as untrusted input (every
length checked, `safe_text` on the name), there's a per-scan time limit, and tests use a fake responder.

---

### 6. SNMPv3 (read only) for `snmp` and Topology

**Labels:** `snmp`, `security`, `help wanted`

SNMP is v2c only, so the community crosses the LAN in clear text. Add SNMPv3 with authNoPriv (HMAC-SHA) in the
standard library, and authPriv (AES-128) as an optional extra, because AES isn't in the standard library.

**Done when:** v2c keeps working with no extra installed; the user name and keys come from environment variables
only; the code still can't build a Set request; engine discovery and time windows follow RFC 3414; and there are
tests with fixed vectors. SECURITY.md is updated.

---

### 7. Test reports from real switches

**Labels:** `help wanted`, `snmp`, `topology`

Switch reads, the Topology view and sensors are only tested against fakes. If you run a managed switch (MikroTik,
TP-Link Omada, Cisco, Ruckus, Aruba, Ubiquiti...), please run `wifiwho snmp <switch> --json` and
`wifiwho web` (Topology), and report what came out right or wrong.

**Please remove** MAC addresses, IPs, serial numbers and the community before posting. A fixture made from your
output (with fake addresses) is the most useful contribution: it becomes a regression test.

---

### 8. Import the Grafana dashboard into a real Grafana

**Labels:** `help wanted`, `metrics`

`docs/grafana/whos-on-my-wifi.json` is checked in CI (valid JSON, every query uses a metric that `/metrics` really
serves), but it hasn't been imported into a running Grafana from here.

**Done when:** someone imports it into Grafana 10 or 11 with a Prometheus scraping `wifiwho web --demo`, every panel
shows data or a clear "No data", and any fixes go into the JSON with a screenshot in the PR (demo data only).

---

## Bahasa Indonesia

Delapan issue yang siap disalin ke GitHub (judul, label, isi). Diambil dari bagian "Yang belum ada" di README dan
dari [GOOD_FIRST_ISSUES.md](GOOD_FIRST_ISSUES.md). Semua tetap ikut aturan proyek: cuma jaringan sendiri, router dan
switch cuma dibaca, inti cuma standard library, semua teks yang dilihat pengguna ada versi Inggris dan Indonesia, dan
"nggak tersedia" daripada angka tebakan.

---

### 1. Topologi: label port bertumpuk di switch yang ramai

**Label:** `good first issue`, `dashboard`, `topology`

Di tampilan Topologi, kalau banyak perangkat nyambung ke satu switch, nama port di samping switch digambar saling
menimpa. Cara lihat: `wifiwho web --demo --lang id`, buka Topologi, lihat SW-Lantai-1.

**Selesai kalau:** tiap nama port bisa dibaca (disebar di sepanjang garisnya, atau muncul waktu kursor/fokus diarahkan
dengan teks yang sama untuk pengguna keyboard), di mode terang dan gelap, di lebar 375 px dan 1440 px. Nggak ada teks
baru kecuali perlu (kalau ada, EN + ID).

---

### 2. Tampilkan "offline sejak scan terakhir" di dashboard

**Label:** `good first issue`, `dashboard`

Terminal sudah bilang "1 perangkat offline sejak scan terakhir: Laptop Papa". JSON scan punya daftar yang sama di
`gone`, tapi dashboard belum menampilkannya.

**Selesai kalau:** bar ringkasan di Ringkasan menampilkan jumlah dan namanya (cuma perangkat yang dikasih nama, sama
seperti terminal), dengan key `w_*` baru di `en` dan `id` (`tests/test_i18n.py` mengecek keduanya cocok), dan
screenshot demo di PR.

---

### 3. Contoh sensor tambahan di sample config

**Label:** `good first issue`, `sensors`, `docs`

`wifiwho monitor --sample` punya tiga contoh `[sensor:...]` yang dikomentari. Tambahkan NAS (TCP 445), printer
(TCP 9100) dan halaman web NVR CCTV (HTTP), pakai alamat contoh di 192.168.1.0/24.

**Selesai kalau:** ada tes yang membuka komentar semua contoh sensor di `config.SAMPLE` dan mengecek hasilnya bisa
dibaca.

---

### 4. Timeline sensor di tampilan Riwayat

**Label:** `dashboard`, `sensors`

Tampilan Riwayat punya satu baris tabel per sensor. Tambahkan timeline kecil per sensor (OK / Peringatan / Mati
selama 24 jam atau 7 hari yang dipilih), digambar di canvas tanpa library, dari baris di tabel `sensor_checks`.

**Selesai kalau:** cuma cek yang benar-benar jalan yang digambar dan yang bolong tetap bolong (nggak diisi-isi),
warnanya sama dengan titik status yang sudah ada, grafiknya punya alternatif teks, dan `/api/history` (atau endpoint
baru) ikut aturan auth yang sama dengan endpoint riwayat lainnya. Ada tes untuk bentuk datanya.

---

### 5. Nama LLMNR untuk PC Windows

**Label:** `discovery`

Beberapa PC Windows nggak jawab mDNS maupun NetBIOS, jadi tampil tanpa nama. Tambahkan query LLMNR balik (UDP 5355,
RFC 4795), satu query standar per alamat yang masih belum punya nama, cuma di jaringan lokal.

**Selesai kalau:** sumber namanya tampil "LLMNR" di bukti, balasannya dibaca sebagai input yang nggak dipercaya (tiap
panjang dicek, `safe_text` untuk namanya), ada batas waktu per scan, dan tesnya pakai responder palsu.

---

### 6. SNMPv3 (cuma baca) untuk `snmp` dan Topologi

**Label:** `snmp`, `security`, `help wanted`

SNMP baru v2c, jadi community-nya lewat LAN tanpa enkripsi. Tambahkan SNMPv3 dengan authNoPriv (HMAC-SHA) pakai
standard library, dan authPriv (AES-128) sebagai extra opsional, karena AES nggak ada di standard library.

**Selesai kalau:** v2c tetap jalan tanpa extra; user name dan key cuma dari environment variable; kodenya tetap
nggak bisa bikin request Set; engine discovery dan time window ikut RFC 3414; dan ada tes dengan vektor tetap.
SECURITY.md ikut diperbarui.

---

### 7. Laporan tes dari switch asli

**Label:** `help wanted`, `snmp`, `topology`

Pembacaan switch, tampilan Topologi dan sensor cuma dites ke perangkat palsu. Kalau kamu pakai managed switch
(MikroTik, TP-Link Omada, Cisco, Ruckus, Aruba, Ubiquiti...), tolong jalankan `wifiwho snmp <switch> --json` dan
`wifiwho web` (Topologi), lalu laporkan mana yang benar dan mana yang salah.

**Tolong hapus** alamat MAC, IP, nomor seri dan community sebelum diposting. Fixture dari output kamu (dengan alamat
palsu) adalah kontribusi paling berguna: itu jadi tes regresi.

---

### 8. Import dashboard Grafana ke Grafana yang jalan

**Label:** `help wanted`, `metrics`

`docs/grafana/whos-on-my-wifi.json` dicek di CI (JSON valid, tiap query pakai metrik yang memang ada di `/metrics`),
tapi belum pernah di-import ke Grafana yang jalan dari sini.

**Selesai kalau:** ada yang meng-import ke Grafana 10 atau 11 dengan Prometheus yang scrape `wifiwho web --demo`,
tiap panel menampilkan data atau "No data" yang jelas, dan perbaikannya masuk ke JSON dengan screenshot di PR (cuma
data demo).
