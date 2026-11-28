<div align="center">

[English](README.md) · **Bahasa Indonesia**

<img src="docs/img/banner-id.png" alt="Who's On My WiFi: lihat semua perangkat di WiFi kamu sendiri, dashboard peta radar live" width="100%">

[![CI](https://github.com/mansgaming712-hue/whos-on-my-wifi/actions/workflows/ci.yml/badge.svg)](https://github.com/mansgaming712-hue/whos-on-my-wifi/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.9%2B-blue)
![Dependencies](https://img.shields.io/badge/dependencies-0-brightgreen)
![License](https://img.shields.io/badge/license-MIT-green)
![Bahasa](https://img.shields.io/badge/UI-English%20%7C%20Bahasa%20Indonesia-orange)
[![Good first issues](https://img.shields.io/badge/good%20first%20issues-welcome-blueviolet)](docs/GOOD_FIRST_ISSUES.md)

<br><br>

<img src="docs/img/demo.gif" alt="Demo Who's On My WiFi: peta radar perangkat di jaringan rumah" width="820">

</div>

```bash
pipx install git+https://github.com/mansgaming712-hue/whos-on-my-wifi
wifiwho web      # peta jaringan live di browser
```

Tanpa akun, tanpa cloud, tanpa root, tanpa dependency. Data jaringan kamu nggak keluar dari komputer
(kecuali kamu nyalain tebakan AI yang opsional, lihat di bawah).

## ✨ Bisa apa aja

- 🗺️ **Peta radar live** di browser: semua perangkat muter di sekitar router, yang belum dikenal berdenyut, yang baru teriak `🚨 BARU`.
- 🔍 **Nemuin semua perangkat di LAN kamu**: ping + ARP sweep, merek dari alamat MAC (35.000+ vendor IEEE sudah dibundel), nama dari mDNS dan reverse DNS.
- 🧠 **Nebak jenis perangkatnya**: HP, laptop, smart TV, CCTV, printer, PS5, colokan pintar ESP32... dari [daftar fingerprint komunitas](src/whosonmywifi/data/fingerprints.json) yang bisa kamu tambah lewat satu PR.
- 🕵️ **Nangkep orang asing**: kasih nama ke perangkat yang kamu kenal, nanti yang baru atau belum dikenal langsung kelihatan. HP yang pakai MAC acak ("private") juga dikenali.
- 🚨 **Mode pantau (watch)**: scan terus dan munculin notifikasi desktop kalau ada perangkat baru masuk.
- 📊 **Pemakaian bandwidth per perangkat yang beneran** dari router **MikroTik** (API read-only). Nggak pakai MikroTik? Bakal dibilang terus terang, angkanya nggak pernah dikarang.
- 🏅 **Rapor WiFi**: gambar yang bisa dibagikan, isinya nilai jaringan kamu (A sampai F). Nggak ada IP, MAC atau nama di situ, jadi aman di-posting.
- 🤖 **Tebakan AI opsional** buat perangkat yang nggak ketebak: Claude, OpenAI, Gemini, model lokal Ollama, atau CLI apa aja kayak `claude -p` / `codex exec`. Mati secara bawaan.
- 🌏 **Bahasa Inggris dan Bahasa Indonesia** di semua tampilan, otomatis ngikutin bahasa sistem. Ganti pakai `--lang` atau tombol EN/ID.
- 🔌 **Plugin router**: MikroTik sudah ada, merek lain [nunggu kamu](docs/ROUTER_PLUGINS.md).

<table>
<tr>
<td width="62%"><img src="docs/img/dashboard-id.png" alt="Dashboard dengan peta radar dan daftar perangkat"></td>
<td width="38%"><img src="docs/img/report-card-id.png" alt="Rapor WiFi, nilai F"></td>
</tr>
</table>

## 🚀 Instal

Butuh Python 3.9 atau lebih baru, di Linux, macOS atau Windows.

```bash
# paling disarankan: instal terpisah
pipx install git+https://github.com/mansgaming712-hue/whos-on-my-wifi

# atau pakai pip
pip install git+https://github.com/mansgaming712-hue/whos-on-my-wifi
```

Kamu dapat dua perintah yang fungsinya sama: `whos-on-my-wifi` dan versi pendeknya `wifiwho`.

Mau coba dulu tanpa scan apa-apa? Semua perintah bisa pakai `--demo`, isinya perangkat palsu:

```bash
wifiwho web --demo
```

## 🧭 Cara pakai

```bash
wifiwho                       # scan sekarang, tampilkan tabel
wifiwho web                   # peta live di http://127.0.0.1:8787
wifiwho watch --notify        # kabari aku kalau ada perangkat baru
wifiwho report -o rapor.svg   # bikin Rapor WiFi
wifiwho known add 9c:2e:a1:5a:6b:21 "HP Mama"
wifiwho known list
wifiwho scan --json           # buat script
wifiwho --lang en             # paksa Bahasa Inggris
wifiwho update-oui            # perbarui daftar vendor dari IEEE
```

`✓` dikenal · `•` komputer ini · `?` belum dikasih nama · `!` belum pernah terlihat di jaringan ini.

Scan pertama di sebuah jaringan cuma "kenalan" dulu, jadi belum ada yang ditandai baru sampai scan kedua.

## 📊 Bandwidth pakai MikroTik

Komputer biasa nggak bisa lihat trafik perangkat lain di WiFi, dan tool ini nggak bakal pura-pura bisa.
Kalau router kamu MikroTik, pemakaian per perangkat bisa dibaca langsung dari RouterOS:

```bash
export WHOSONMYWIFI_ROUTER_PASSWORD='...'   # atau nanti ditanya
wifiwho web --mikrotik 192.168.88.1 --router-user wifiwho
```

Yang dibaca: DHCP lease (nama asli perangkat), tabel ARP dan trafik live (`/tool/torch`, atau counter simple queue).
**Nggak pernah ngubah apa pun** di router. [Panduan MikroTik](docs/MIKROTIK.md) nunjukin cara bikin user read-only cukup dua baris.

## 🤖 Tebakan AI (opsional)

Mati secara bawaan. Kalau dinyalain, yang dikirim cuma perangkat yang nggak ketebak sama aturan, dan cuma
vendor, hostname, port yang terbuka dan bagian terakhir IP-nya. **Alamat MAC dan IP lengkap nggak pernah dikirim.**

| Provider | Cara nyalain | Butuh |
|---|---|---|
| Claude | `--ai anthropic` | `pip install "whos-on-my-wifi[anthropic]"`, `ANTHROPIC_API_KEY` |
| OpenAI | `--ai openai` | `pip install "whos-on-my-wifi[openai]"`, `OPENAI_API_KEY` |
| Gemini | `--ai gemini` | `pip install "whos-on-my-wifi[gemini]"`, `GEMINI_API_KEY` |
| Ollama (lokal, gratis) | `--ai ollama` | Ollama jalan, model bawaan `llama3.2` |
| CLI apa aja | `--ai command` | `WHOSONMYWIFI_AI_CMD="claude -p"` atau `"codex exec"` |

Biar nggak ngetik terus, set `WHOSONMYWIFI_AI=ollama`. Pilih model pakai `--ai-model` atau `WHOSONMYWIFI_AI_MODEL`.

## ⚖️ Catatan etika dan hukum

**Cuma scan jaringan milik sendiri atau yang memang kamu kelola.** Itu inti tool ini: tahu apa aja yang ada di WiFi *kamu*.

- Yang di-scan selalu cuma jaringan tempat komputer kamu tersambung sekarang, dan cuma rentang jaringan rumah
  (10.x, 172.16-31.x, 192.168.x, 100.64.x). Memang sengaja nggak ada opsi buat scan yang lain.
  Jaringan yang sangat besar dipotong jadi /24 di sekitar kamu.
- Tool ini **nggak** nyerang, deauth, nendang, blokir atau nge-lag-in perangkat, nggak nebak password,
  dan nggak nyadap trafik siapa pun. Yang dikirim cuma ping biasa, satu paket UDP kosong per alamat,
  dan cek cepat beberapa port umum.
- Dukungan router sifatnya **read-only**.
- Scan jaringan yang bukan punya kamu (kantor, kafe, kampus, WiFi tetangga) bisa melanggar aturan tempat itu
  atau hukum di daerah kamu. Kalau ragu, izin dulu ke pengelolanya.
- Nemu orang asing di WiFi kamu? Ganti password WiFi di pengaturan router.

## 🔒 Privasi

- Semua tetap di komputer kamu. Nama perangkat dan waktu "pertama kelihatan" disimpan di file JSON kecil di
  folder config (`~/.config/whos-on-my-wifi` di Linux; bisa diganti pakai `WHOSONMYWIFI_HOME`).
- Dashboard web cuma dengerin di `127.0.0.1`, ngecek header `Host`, dan butuh token per sesi buat perubahan.
- Rapor WiFi isinya cuma jumlah dan jenis perangkat.

## 🛠️ Cara kerjanya

1. Cari IP, subnet dan gateway kamu dari sistem operasi.
2. Ping semua alamat dan kirim satu paket UDP kosong supaya OS ngisi tabel ARP.
3. Baca tabel ARP: itu daftar perangkatnya (IP + MAC).
4. Cari merek dari separuh awal MAC, nama lewat mDNS / reverse DNS, dan cek beberapa port.
5. Kasih skor tiap perangkat pakai [aturan fingerprint](src/whosonmywifi/data/fingerprints.json). Skor tertinggi menang.
6. Opsional: gabungin data dari plugin router dan tanya AI soal sisanya.

Cuma pakai standard library Python. Nol dependency.

## 🤝 Ikut kontribusi

Project ini sengaja dibikin gampang buat dikontribusi, bahkan buat PR pertama kamu:

- 📱 **Tambah fingerprint perangkat** (satu baris JSON): lihat [CONTRIBUTING.md](CONTRIBUTING.md#add-a-device-fingerprint)
- 🔌 **Tambah plugin router** (OpenWrt, TP-Link, ONT ZTE/Huawei...): lihat [docs/ROUTER_PLUGINS.md](docs/ROUTER_PLUGINS.md)
- 🌏 **Tambah bahasa**: lihat [CONTRIBUTING.md](CONTRIBUTING.md#add-a-language)
- 🧩 **Ambil good first issue**: [docs/GOOD_FIRST_ISSUES.md](docs/GOOD_FIRST_ISSUES.md)

Pakai AI coding agent (Claude Code, Codex, dll.)? [AGENTS.md](AGENTS.md) dan [CLAUDE.md](CLAUDE.md) ngejelasin struktur dan aturannya.

Issue dan PR boleh pakai Bahasa Indonesia atau Inggris.

## 📄 Lisensi

[MIT](LICENSE). Video promo di `promo/` pakai [Remotion](https://remotion.dev) yang punya lisensi sendiri; lihat [promo/README.md](promo/README.md).

<div align="center">

Kalau tool ini nemuin penyusup di WiFi kamu, kasih ⭐ dan share Rapor WiFi kamu pakai **#WhosOnMyWiFi**

</div>
