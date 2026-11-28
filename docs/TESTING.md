# Testing on a real network

[English](#english) · [Bahasa Indonesia](#bahasa-indonesia)

## English

The automated tests run on GitHub's Ubuntu, macOS and Windows machines with recorded sample data (ARP tables, mDNS
and NetBIOS replies, UPnP descriptions, a fake MikroTik router). They can't reach a real home network, router or
ONT. This checklist covers what only a real network can show. Run it on a network you own.

### One-line check

```bash
wifiwho scan --evidence
```

For every device it prints the IP, the MAC and where each fact came from. Then compare:

- [ ] Every IP and MAC also appears in your router's DHCP or client list (or in `arp -a`).
- [ ] Your phone, laptop and TV are listed. If one is missing, wake it up (screen on) and scan again.
- [ ] Phones with "private Wi-Fi address" on show "Private (random) MAC" and no brand.
- [ ] A device you just switched off disappears within a few minutes (Linux: on the next scan).
- [ ] Brands match the real devices. A type marked with `?` is a guess.

### Dashboard

- [ ] `wifiwho web` opens `http://127.0.0.1:8787`. From another computer or phone, `http://<this computer's IP>:8787`
      does **not** open.
- [ ] Tapping a device shows its details and "Evidence". Naming a device keeps the name after a rescan.
- [ ] It works on a phone-sized window and in both languages (`--lang id`), in light and dark themes.
- [ ] **Path:** press Trace the path. Hop 1 is your router's address. Compare with `traceroute -n example.com`
      (`tracert -d example.com` on Windows). A hop that shows `*` there shows "No answer" here.
- [ ] **History:** after `wifiwho monitor` has run for a while, the History view shows the same scan count as
      `wifiwho history`.
- [ ] **Rooms:** `wifiwho web --preset kos`, open a device, set a room. It shows in Rooms and in `wifiwho rooms`, and
      stays after restarting the dashboard.
- [ ] **Router and modem/ONT:** after tracing, "Your equipment" names your router and modem. Open
      `http://<that address>/` in a browser: the brand or model shown should match its login page. If it says "Not
      detected" or names the wrong thing, please open an issue with the page title and `Server` header (no addresses).

### Several sites (optional)

- [ ] On the central computer: `wifiwho central add "Test site"` and keep the token, then `wifiwho central serve`.
- [ ] On a second computer, tunnel in with `ssh -L 8790:127.0.0.1:8790 <central computer>`, set
      `[central] url = http://127.0.0.1:8790` in monitor.ini, export `WHOSONMYWIFI_AGENT_TOKEN`, and run
      `wifiwho monitor`. The server prints a line for each report from "Test site".
- [ ] With a wrong token nothing is stored. After `wifiwho central rotate "Test site"` the old token stops working.
- [ ] With two or more sites reporting, `wifiwho web` on the central computer shows Sites; a site that stops reporting
      shows "no report for 30 min" or more.

### Business mode (optional)

- [ ] `wifiwho users add <you> --role admin`, then `wifiwho web --business`: the dashboard asks to sign in.
- [ ] A wrong password shows one line; five wrong tries lock that account for five minutes.
- [ ] A viewer account sees everything but can't name devices.
- [ ] `wifiwho users remove <viewer>` while they're signed in: their next refresh goes back to the sign-in page.
- [ ] `wifiwho users audit` lists the sign-ins and renames, with no passwords.
- [ ] On a phone-sized window the sign-in page fits without sideways scrolling.
- [ ] `--lan` without `--business` or without `--tls-cert`/`--tls-key` refuses to start with one clear line.
- [ ] With a certificate (for example from `mkcert`): `wifiwho web --business --lan --tls-cert cert.pem --tls-key
      key.pem`. From a phone on the same Wi-Fi, `https://<this computer's IP>:8787` asks to sign in; `http://` does
      not open.

### Router (MikroTik, optional)

- [ ] With the read-only user from [MIKROTIK.md](MIKROTIK.md): `wifiwho --mikrotik 192.168.88.1 --router-ssl` shows
      DHCP names and traffic per device.
- [ ] Android phones and Windows PCs show a "DHCP vendor class" line under Evidence, the same as the lease's
      `class-id` in WinBox (IP > DHCP Server > Leases).
- [ ] A wrong password gives one clear line and the scan still finishes.
- [ ] The router's log shows only logins and reads from the `wifiwho` user, no changes.

### Always-on monitor (optional)

- [ ] `wifiwho monitor --init`, set `[site] network` and `authorized = yes`, then `wifiwho monitor --once` records a
      scan; `wifiwho history` shows it.
- [ ] `wifiwho monitor --test-alert` reaches your Telegram chat, inbox or webhook.
- [ ] On a different network (e.g. a phone hotspot) the monitor refuses to scan.

### Edge cases

- [ ] No network (Wi-Fi off): one clear message, no traceback.
- [ ] `wifiwho update-oui` with the internet unplugged: one clear line, and brands still show afterwards.
- [ ] On a public network or a big office range, it refuses or shrinks the range to a /24 and says so.
- [ ] Without admin/root rights everything above still works.

If something doesn't match, please open an issue with the output of `wifiwho scan --evidence --json`, after
removing anything you don't want to share.

## Bahasa Indonesia

Tes otomatis jalan di mesin Ubuntu, macOS dan Windows milik GitHub dengan contoh data rekaman (tabel ARP, balasan
mDNS dan NetBIOS, deskripsi UPnP, router MikroTik palsu). Tes itu nggak bisa menjangkau jaringan rumah, router atau
ONT asli. Daftar ini untuk hal yang cuma bisa dilihat di jaringan asli. Jalankan di jaringan milik kamu.

### Cek satu baris

```bash
wifiwho scan --evidence
```

Untuk tiap perangkat ditampilkan IP, MAC dan asal tiap data. Lalu cocokkan:

- [ ] Tiap IP dan MAC juga ada di daftar DHCP atau daftar klien di router (atau di `arp -a`).
- [ ] HP, laptop dan TV kamu ada di daftar. Kalau ada yang hilang, nyalakan layarnya lalu scan lagi.
- [ ] HP yang "alamat Wi-Fi privat"-nya nyala tampil sebagai "MAC acak (privat)" tanpa merek.
- [ ] Perangkat yang baru dimatikan hilang dalam beberapa menit (Linux: di scan berikutnya).
- [ ] Mereknya cocok dengan perangkat aslinya. Jenis yang ada tanda `?` artinya tebakan.

### Dashboard

- [ ] `wifiwho web` membuka `http://127.0.0.1:8787`. Dari komputer atau HP lain, `http://<IP komputer ini>:8787`
      **nggak** bisa dibuka.
- [ ] Klik perangkat menampilkan detail dan "Bukti". Nama yang kamu kasih tetap ada setelah scan ulang.
- [ ] Jalan di jendela seukuran HP dan di dua bahasa (`--lang id`), di tema terang dan gelap.
- [ ] **Jalur:** tekan Lacak jalurnya. Lompatan 1 adalah alamat router kamu. Bandingkan dengan
      `traceroute -n example.com` (`tracert -d example.com` di Windows). Lompatan yang di sana `*` di sini tampil
      "nggak menjawab".
- [ ] **Riwayat:** setelah `wifiwho monitor` jalan beberapa lama, tampilan Riwayat menunjukkan jumlah scan yang sama
      dengan `wifiwho history`.
- [ ] **Kamar:** `wifiwho web --preset kos`, buka satu perangkat, isi kamarnya. Muncul di Kamar dan di
      `wifiwho rooms`, dan tetap ada setelah dashboard di-restart.
- [ ] **Router dan modem/ONT:** setelah melacak, "Perangkat jaringan kamu" menyebut router dan modem kamu. Buka
      `http://<alamat itu>/` di browser: merek atau model yang tampil harus cocok dengan halaman login-nya. Kalau
      tertulis "Nggak terdeteksi" atau salah sebut, tolong buka issue dengan judul halaman dan header `Server`-nya
      (tanpa alamat).

### Banyak lokasi (opsional)

- [ ] Di komputer pusat: `wifiwho central add "Lokasi tes"` dan simpan token-nya, lalu `wifiwho central serve`.
- [ ] Di komputer kedua, buka tunnel dengan `ssh -L 8790:127.0.0.1:8790 <komputer pusat>`, isi
      `[central] url = http://127.0.0.1:8790` di monitor.ini, export `WHOSONMYWIFI_AGENT_TOKEN`, lalu jalankan
      `wifiwho monitor`. Server menulis satu baris tiap ada laporan dari "Lokasi tes".
- [ ] Dengan token salah nggak ada yang disimpan. Setelah `wifiwho central rotate "Lokasi tes"` token lama langsung
      nggak berlaku.
- [ ] Kalau dua lokasi atau lebih lapor, `wifiwho web` di komputer pusat menampilkan Lokasi; lokasi yang berhenti
      lapor tampil "nggak lapor 30 menit" atau lebih.

### Mode bisnis (opsional)

- [ ] `wifiwho users add <kamu> --role admin`, lalu `wifiwho web --business`: dashboard minta masuk.
- [ ] Password salah menampilkan satu baris; lima kali salah mengunci akun itu lima menit.
- [ ] Akun viewer bisa lihat semuanya tapi nggak bisa kasih nama perangkat.
- [ ] `wifiwho users remove <viewer>` waktu dia sedang login: begitu halamannya refresh, balik ke halaman masuk.
- [ ] `wifiwho users audit` menampilkan login dan ganti nama, tanpa password.
- [ ] Di jendela seukuran HP, halaman masuk muat tanpa geser ke samping.
- [ ] `--lan` tanpa `--business` atau tanpa `--tls-cert`/`--tls-key` nggak mau jalan, dengan satu baris pesan jelas.
- [ ] Dengan sertifikat (misalnya dari `mkcert`): `wifiwho web --business --lan --tls-cert cert.pem --tls-key
      key.pem`. Dari HP di Wi-Fi yang sama, `https://<IP komputer ini>:8787` minta masuk; `http://` nggak kebuka.

### Router (MikroTik, opsional)

- [ ] Dengan user baca-saja dari [MIKROTIK.md](MIKROTIK.md#bahasa-indonesia):
      `wifiwho --mikrotik 192.168.88.1 --router-ssl` menampilkan nama DHCP dan pemakaian per perangkat.
- [ ] HP Android dan PC Windows punya baris "Vendor class DHCP" di Bukti, sama dengan `class-id` lease-nya di
      WinBox (IP > DHCP Server > Leases).
- [ ] Password salah menghasilkan satu baris pesan yang jelas dan scan tetap selesai.
- [ ] Log router cuma menunjukkan login dan baca dari user `wifiwho`, tanpa perubahan.

### Monitor nonstop (opsional)

- [ ] `wifiwho monitor --init`, isi `[site] network` dan `authorized = yes`, lalu `wifiwho monitor --once` mencatat
      satu scan; `wifiwho history` menampilkannya.
- [ ] `wifiwho monitor --test-alert` sampai ke chat Telegram, inbox atau webhook kamu.
- [ ] Di jaringan lain (misalnya hotspot HP) monitor menolak scan.

### Kasus pinggir

- [ ] Tanpa jaringan (Wi-Fi mati): satu pesan yang jelas, tanpa traceback.
- [ ] `wifiwho update-oui` waktu internet dicabut: satu baris pesan yang jelas, dan merek tetap tampil sesudahnya.
- [ ] Di jaringan publik atau rentang kantor yang besar: ditolak, atau dikecilkan ke /24 dan ada pesannya.
- [ ] Tanpa hak admin/root semua di atas tetap jalan.

Kalau ada yang nggak cocok, buka issue dengan output `wifiwho scan --evidence --json`, setelah menghapus apa pun
yang nggak mau kamu bagikan.
