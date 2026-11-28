# MikroTik setup

**English** · [Bahasa Indonesia](#bahasa-indonesia)

With a MikroTik router, Who's On My WiFi can show **real per-device traffic** and the **device names from DHCP**.
It talks to the RouterOS API and only ever *reads*: DHCP leases, the ARP table, simple queue counters and a few
seconds of `/tool/torch`. It never changes your configuration.

## 1. Make a read-only user (recommended)

Don't use `admin`. In a MikroTik terminal (Winbox → New Terminal, or SSH):

```routeros
/user group add name=wifiwho policy=read,api,test,!write,!policy,!sensitive,!password,!reboot,!ftp,!ssh,!telnet,!winbox,!web,!local,!romon,!rest-api,!sniff
/user add name=wifiwho group=wifiwho password="pick-a-long-password"
```

- `read` + `api` are enough for names and simple queue counters.
- `test` lets it run `/tool/torch` for live traffic. If your RouterOS version still refuses torch, also allow
  `sniff`, or skip torch: the tool falls back to simple queue counters when you have per-device queues.

## 2. Make sure the API is on, and only reachable from your LAN

```routeros
/ip service print
/ip service set api disabled=no address=192.168.88.0/24
# or, encrypted (port 8729):
/ip service set api-ssl disabled=no address=192.168.88.0/24
```

Replace `192.168.88.0/24` with your own LAN. Never open the API to the internet.

## 3. Run it

```bash
export WHOSONMYWIFI_ROUTER_PASSWORD='pick-a-long-password'   # or you'll be asked; it's never saved
wifiwho --mikrotik 192.168.88.1 --router-user wifiwho
wifiwho web --mikrotik 192.168.88.1 --router-user wifiwho
```

Useful options:

| Option | What it does |
|---|---|
| `--router-ssl` | use api-ssl (port 8729) |
| `--router-insecure` | accept the router's self-signed certificate (only on your own LAN) |
| `--router-port` | custom API port |
| `--router-interface bridge` | interface for the torch sample (default: auto, usually the LAN bridge) |
| `--sample 5` | seconds of traffic to sample (default 3, `0` turns torch off) |

You can also set `WHOSONMYWIFI_ROUTER_USER=wifiwho`.

## Troubleshooting

- **"login failed"**: check the user and password, and that the user's group has the `api` policy.
- **Connection refused / timeout**: the `api` service is disabled, on another port, or its `address=` list doesn't
  include your computer.
- **Names but no traffic**: torch was refused (see the note under the table). Add `test` (and maybe `sniff`) to the
  group, or set `--router-interface` to the interface your clients are on.
- **Traffic shown as `0` or `-`**: that device sent nothing during the sample. Try `--sample 5`.

---

## Bahasa Indonesia

Kalau pakai router MikroTik, Who's On My WiFi bisa nampilin **pemakaian per perangkat yang beneran** dan
**nama perangkat dari DHCP**. Tool ini ngobrol ke API RouterOS dan cuma *membaca*: DHCP lease, tabel ARP,
counter simple queue, dan beberapa detik `/tool/torch`. Konfigurasi router nggak pernah diubah.

### 1. Bikin user read-only (disarankan)

Jangan pakai `admin`. Buka terminal MikroTik (Winbox → New Terminal, atau SSH):

```routeros
/user group add name=wifiwho policy=read,api,test,!write,!policy,!sensitive,!password,!reboot,!ftp,!ssh,!telnet,!winbox,!web,!local,!romon,!rest-api,!sniff
/user add name=wifiwho group=wifiwho password="password-yang-panjang"
```

- `read` + `api` cukup buat nama perangkat dan counter simple queue.
- `test` dipakai buat `/tool/torch` (trafik live). Kalau versi RouterOS kamu masih nolak torch, tambahkan `sniff`,
  atau nggak usah pakai torch: tool ini otomatis pakai counter simple queue kalau kamu punya queue per perangkat.

### 2. Pastikan API nyala dan cuma bisa diakses dari LAN

```routeros
/ip service print
/ip service set api disabled=no address=192.168.88.0/24
# atau yang terenkripsi (port 8729):
/ip service set api-ssl disabled=no address=192.168.88.0/24
```

Ganti `192.168.88.0/24` dengan LAN kamu. Jangan pernah buka API ke internet.

### 3. Jalankan

```bash
export WHOSONMYWIFI_ROUTER_PASSWORD='password-yang-panjang'   # atau nanti ditanya; nggak pernah disimpan
wifiwho --mikrotik 192.168.88.1 --router-user wifiwho
wifiwho web --mikrotik 192.168.88.1 --router-user wifiwho
```

Opsi yang berguna:

| Opsi | Fungsinya |
|---|---|
| `--router-ssl` | pakai api-ssl (port 8729) |
| `--router-insecure` | terima sertifikat self-signed router (cuma di LAN sendiri) |
| `--router-port` | port API custom |
| `--router-interface bridge` | interface buat sampel torch (bawaan: otomatis, biasanya bridge LAN) |
| `--sample 5` | berapa detik trafik disampel (bawaan 3, `0` mematikan torch) |

Bisa juga set `WHOSONMYWIFI_ROUTER_USER=wifiwho`.

### Kalau ada masalah

- **"login failed"**: cek user dan password, dan pastikan grup user-nya punya policy `api`.
- **Connection refused / timeout**: service `api` mati, port-nya beda, atau daftar `address=`-nya nggak mencakup komputer kamu.
- **Nama muncul tapi trafik nggak**: torch ditolak (lihat catatan di bawah tabel). Tambahkan `test` (mungkin juga `sniff`)
  ke grup, atau set `--router-interface` ke interface tempat perangkat tersambung.
- **Trafik tampil `0` atau `-`**: perangkat itu nggak kirim apa-apa selama sampel. Coba `--sample 5`.
