# Good first issues

**English** · [Bahasa Indonesia](#bahasa-indonesia)

Pick one, comment on (or open) the matching GitHub issue so nobody doubles up, and send a PR.
New here? Start with the easy ones. Read [CONTRIBUTING.md](../CONTRIBUTING.md) first.
Every user-facing string goes in English and Bahasa Indonesia, and the core stays standard library only.

## Easy

- **More device fingerprints.** Your smart plug, CCTV, TV box or phone shows up as `unknown`, or as *a guess*?
  Add a rule to `data/fingerprints.json` and a case in `tests/test_classify.py`. Wanted: Xiaomi Mi Box,
  IndiHome STB, Tapo and Imou cameras, Tuya bulbs, Huawei/Honor phones, Kindle, Steam Deck, Nintendo Switch.
- **Better short vendor names.** Teach `oui.short_vendor()` to turn long IEEE names into the brand people know.
- **Another language.** Javanese, Sundanese, Malay, Spanish... see "Add a language" in CONTRIBUTING.md.
- **Wording** in either README or the UI. Native Indonesian speakers: make it sound less stiff.
- **CSV export**: `wifiwho scan --csv`, same columns as the table.

## Medium

- **Speed test history in the dashboard.** `speedtest.load_history()` already has the data; draw a small
  line chart of download/upload over time in `static/index.html` (canvas, no libraries).
- **"Back after N days" and "went offline" in the dashboard.** The JSON already has `back_after_days` and `gone`;
  show them in the device list and the summary bar.
- **LLMNR names** for Windows PCs that answer neither mDNS nor NetBIOS (UDP 5355, standard query only).
- **Sort and filter buttons** in the dashboard list: new first, not named first, most traffic.
- **Per-device online time today**, from the scans `watch` already runs.

## Bigger

- **OpenWrt plugin** (read-only): DHCP leases and per-device traffic from `ubus`/`luci-rpc` or `nlbwmon`.
- **TP-Link plugin** (read-only): the client list from the router's web API.
- **ZTE / Huawei / FiberHome ONT plugin** (the IndiHome boxes, read-only): the connected-devices page.
- **IPv6 neighbours** (`ip -6 neigh`) shown alongside IPv4.

Router plugins follow [ROUTER_PLUGINS.md](ROUTER_PLUGINS.md) and never change router settings.

Out of scope, please don't send these: scanning other networks or public IPs, kicking, blocking or deauth,
password guessing, traffic sniffing, tracking when a person comes and goes, anything that writes to a router.

---

## Bahasa Indonesia

Pilih satu, komen di issue GitHub-nya (atau bikin issue baru) biar nggak dobel, terus kirim PR.
Baru pertama kali? Mulai dari yang gampang. Baca [CONTRIBUTING.md](../CONTRIBUTING.md) dulu.
Semua teks yang dilihat pengguna harus ada versi Inggris dan Indonesia, dan intinya tetap cuma standard library.

### Gampang

- **Tambah fingerprint perangkat.** Colokan pintar, CCTV, TV box atau HP kamu kebaca `unknown` atau *tebakan*?
  Tambah aturan di `data/fingerprints.json` plus tesnya di `tests/test_classify.py`. Yang dicari: Xiaomi Mi Box,
  STB IndiHome, kamera Tapo dan Imou, lampu Tuya, HP Huawei/Honor, Kindle, Steam Deck, Nintendo Switch.
- **Rapikan nama merek** di `oui.short_vendor()` supaya nama IEEE yang panjang jadi merek yang orang kenal.
- **Bahasa baru**: Jawa, Sunda, Melayu, dll. Lihat "Add a language" di CONTRIBUTING.md.
- **Perbaiki kata-kata** di README atau UI biar lebih luwes.
- **Export CSV**: `wifiwho scan --csv`, kolomnya sama kayak tabel.

### Sedang

- **Riwayat tes kecepatan di dashboard.** Datanya sudah ada di `speedtest.load_history()`; gambar grafik garis kecil
  download/upload di `static/index.html` (canvas, tanpa library).
- **"Muncul lagi setelah N hari" dan "offline" di dashboard.** JSON-nya sudah punya `back_after_days` dan `gone`;
  tampilkan di daftar perangkat dan ringkasan.
- **Nama LLMNR** buat PC Windows yang nggak jawab mDNS maupun NetBIOS (UDP 5355, query standar saja).
- **Tombol urut dan filter** di daftar dashboard: yang baru dulu, yang belum dikasih nama dulu, pemakaian terbesar.
- **Lama online per perangkat hari ini**, dari scan yang sudah dijalankan `watch`.

### Lebih besar

- **Plugin OpenWrt** (cuma baca): DHCP lease dan pemakaian per perangkat dari `ubus`/`luci-rpc` atau `nlbwmon`.
- **Plugin TP-Link** (cuma baca): daftar klien dari API web router.
- **Plugin ONT ZTE / Huawei / FiberHome** (modem IndiHome, cuma baca): halaman perangkat yang tersambung.
- **Tetangga IPv6** (`ip -6 neigh`) ditampilkan bareng IPv4.

Plugin router ikut [ROUTER_PLUGINS.md](ROUTER_PLUGINS.md) dan nggak pernah ngubah pengaturan router.

Yang nggak bakal diterima: scan jaringan lain atau IP publik, nendang, blokir atau deauth, nebak password,
nyadap trafik, mencatat kapan seseorang datang dan pergi, dan apa pun yang nulis ke router.
