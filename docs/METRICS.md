# Prometheus, Grafana and the scheduled audit report

[English](#english) · [Bahasa Indonesia](#bahasa-indonesia)

## English

### `/metrics`

The dashboard (`wifiwho web`) serves Prometheus metrics at `/metrics`:

| Metric | What it is |
|---|---|
| `wifiwho_devices_online{site}` | Devices in the site's latest scan |
| `wifiwho_devices_new{site}` | Never-seen-before devices in the dashboard's own latest scan |
| `wifiwho_new_devices_24h{site}` | New-device events the monitor recorded in the last 24 hours |
| `wifiwho_router_up{site}` | 1 if the router answered in the latest scan, 0 if not |
| `wifiwho_router_ping_ms{site}` | Router round-trip time in the latest scan |
| `wifiwho_scan_timestamp_seconds{site}` | When the latest scan started |
| `wifiwho_sensor_state{site,sensor,kind}` | 0 OK, 1 Warning, 2 Down, 3 not checked yet |
| `wifiwho_sensor_status{site,sensor,kind,status}` | 1 for the current status, 0 for the others |
| `wifiwho_sensor_up{site,sensor,kind}` | 1 unless the sensor is Down |
| `wifiwho_sensor_latency_ms{site,sensor,kind}` | The sensor's last measured time |
| `wifiwho_sensor_timestamp_seconds{site,sensor,kind}` | When the sensor was last checked |
| `wifiwho_info{version,demo}` | Version; `demo="true"` when the numbers are made up (`--demo`) |

The dashboard's own scan is labelled with `[site] name` from monitor.ini (or `local`). Every other site and every
sensor comes from the monitor's history file, so run `wifiwho monitor` too (and `wifiwho central serve` for many
sites). **Nothing is estimated:** a number that wasn't measured (no ping time, a failed sensor check) is left out,
not written as 0, so Grafana shows a gap.

**Who can read it.** In home mode the dashboard only listens on 127.0.0.1, so a Prometheus on the same computer can
scrape it. In business mode (`--business`) `/metrics` needs a signed-in session or a bearer token: set
`WHOSONMYWIFI_METRICS_TOKEN` (at least 24 characters, e.g. `python -c "import secrets; print(secrets.token_urlsafe(32))"`)
before starting the dashboard. To scrape from another machine, use business mode with `--lan` and HTTPS.

```yaml
# prometheus.yml
scrape_configs:
  - job_name: whos-on-my-wifi
    scheme: https            # http for home mode on 127.0.0.1
    metrics_path: /metrics
    scrape_interval: 60s
    authorization:
      type: Bearer
      credentials_file: /etc/prometheus/wifiwho.token   # the same value as WHOSONMYWIFI_METRICS_TOKEN
    tls_config:
      ca_file: /etc/prometheus/wifiwho-ca.pem           # if your certificate isn't from a public CA
    static_configs:
      - targets: ["192.168.1.10:8787"]
```

### Grafana

Import [`grafana/whos-on-my-wifi.json`](grafana/whos-on-my-wifi.json) (Dashboards → New → Import) and pick your
Prometheus. It shows devices online, new devices in 24 hours, sensors down, minutes since each site's last scan,
devices and router ping per site, a sensor status timeline and sensor response times, with a `site` filter.

### The audit report by email

The monitor can email the audit report (the same PDF as `wifiwho audit`) on a schedule, through your `[email]` server:

```ini
[report]
email = weekly        ; no, daily, weekly or monthly
hour = 8              ; this computer's local time
weekday = mon         ; weekly only; monthly goes out on the 1st
to = boss@example.com ; optional, else [email] to
```

There's no separate timer: the monitor checks on every scan cycle and sends once per scheduled time (remembered in
the history file, so it also works with `monitor --once` from cron). The first report goes out at the next scheduled
time, not at start-up. A failed send is logged and tried again an hour later. `wifiwho monitor --send-report` sends
one now, to test the setup. The PDF names devices, IPs and MACs: send it only to people who run the network.

## Bahasa Indonesia

### `/metrics`

Dashboard (`wifiwho web`) menyediakan metrik Prometheus di `/metrics`. Nama metriknya sama dengan tabel di atas.
Contohnya `wifiwho_devices_online`, `wifiwho_router_ping_ms`, dan `wifiwho_sensor_state`. Nilai `wifiwho_sensor_state`:
0 OK, 1 Peringatan, 2 Mati, 3 belum dicek.

Scan dashboard sendiri diberi label `[site] name` dari monitor.ini (atau `local`). Site lain dan semua sensor diambil
dari file riwayat monitor, jadi `wifiwho monitor` juga harus jalan (tambah `wifiwho central serve` kalau site-nya
banyak). **Nggak ada yang dikira-kira:** angka yang nggak terukur (nggak ada waktu ping, cek sensor gagal) nggak
ditulis sama sekali, bukan ditulis 0, jadi di Grafana kelihatan bolong.

**Siapa yang bisa baca.** Di mode rumah dashboard cuma bisa dibuka dari 127.0.0.1, jadi Prometheus di komputer yang sama
bisa langsung scrape. Di mode bisnis (`--business`), `/metrics` butuh login atau bearer token. Isi
`WHOSONMYWIFI_METRICS_TOKEN` (minimal 24 karakter) sebelum dashboard dijalankan. Kalau mau scrape dari mesin lain,
pakai mode bisnis dengan `--lan` dan HTTPS. Contoh `prometheus.yml` ada di bagian English di atas.

### Grafana

Import [`grafana/whos-on-my-wifi.json`](grafana/whos-on-my-wifi.json) (Dashboards → New → Import), lalu pilih
Prometheus kamu. Isinya:

- jumlah perangkat online;
- perangkat baru dalam 24 jam;
- sensor yang mati;
- menit sejak scan terakhir tiap site;
- perangkat dan ping router per site;
- timeline status sensor;
- waktu respons sensor.

Ada filter `site` juga.

### Laporan audit lewat email

Monitor bisa mengirim laporan audit terjadwal lewat server `[email]` kamu. Laporannya PDF yang sama dengan hasil
`wifiwho audit`. Pengaturannya di `[report]`:

- `email`: `no`, `daily`, `weekly`, atau `monthly`;
- `hour`: jam pengiriman, pakai jam lokal komputer ini;
- `weekday`: hari pengiriman, cuma untuk yang mingguan; yang bulanan dikirim tiap tanggal 1;
- `to`: opsional; kalau kosong, laporan dikirim ke alamat di `[email] to`.

Nggak ada timer terpisah. Monitor ngecek di tiap siklus scan dan mengirim sekali per jadwal. Jadwal terakhir yang sudah
terkirim dicatat di file riwayat, jadi cara ini juga jalan kalau monitor dipanggil pakai `monitor --once` dari cron.

Laporan pertama dikirim di jadwal berikutnya, bukan langsung waktu monitor dinyalakan. Kalau pengiriman gagal,
kegagalannya dicatat di log dan dicoba lagi sejam kemudian. Untuk ngetes setelan, jalankan `wifiwho monitor --send-report`
supaya satu laporan langsung dikirim.

PDF-nya berisi nama perangkat, IP, dan MAC, jadi kirim cuma ke orang yang mengelola jaringan.
