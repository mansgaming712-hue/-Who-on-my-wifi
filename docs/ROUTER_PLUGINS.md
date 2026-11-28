# Router plugins

**English** · [Bahasa Indonesia](#bahasa-indonesia)

A router plugin reads data your router already knows (device names from DHCP, the ARP table, per-device
traffic) and merges it into the scan. MikroTik is built in. Every other brand is a great first big PR.

## The one rule

**Plugins are read-only.** They may list leases, ARP entries and traffic counters. They must never change
configuration, kick or block clients, reboot anything, or log in anywhere except the router the user pointed
them at. Plugins that break this won't be merged.

## The interface

```python
# src/whosonmywifi/routers/base.py
class RouterSource:
    name = "base"

    def __init__(self, host: str, user: str = "", password: str = "", **options): ...

    def collect(self, sample_seconds: int = 3) -> RouterData: ...
```

`options` holds: `port`, `ssl`, `insecure` (accept a self-signed certificate), `interface`, and `lan`
(the `ipaddress.IPv4Network` being scanned, so you can ignore hosts outside it).

`collect()` returns a `RouterData`:

| Field | Meaning |
|---|---|
| `hosts` | `{ip: HostInfo}` with `mac`, `hostname`, `rx_bps` (download), `tx_bps` (upload), `rx_bytes`, `tx_bytes` |
| `bandwidth_source` | short text like `"torch:bridge"` or `"queue"`; leave `""` if you have no traffic data |
| `bandwidth_seconds` | how long the traffic sample was |
| `notes` | short messages shown to the user (e.g. "traffic needs the X permission") |

Leave a value as `None` when you don't know it. **Never guess traffic numbers.**

## Two ways to ship a plugin

**1. Built in** (best for popular routers): add `src/whosonmywifi/routers/<brand>.py`, register it in `_builtin()`
in `routers/base.py`, and it's available as `wifiwho --router <brand> --router-host 192.168.1.1`.

**2. As its own package**, through an entry point:

```toml
# your package's pyproject.toml
[project.entry-points."whosonmywifi.routers"]
openwrt = "whosonmywifi_openwrt:OpenWrtSource"
```

Install it next to Who's On My WiFi and `wifiwho plugins` lists it.

## Testing

Don't test against a real router in CI. Write a tiny fake server that answers like the router and records what
it was asked. `tests/test_mikrotik.py` does this for RouterOS and also asserts that only read commands were sent.
Copy that pattern.

## Wanted

OpenWrt (ubus / luci-rpc), TP-Link, ZTE / Huawei / FiberHome ONTs (common ISP modems), Ubiquiti UniFi, ASUSWRT,
pfSense / OPNsense. See [GOOD_FIRST_ISSUES.md](GOOD_FIRST_ISSUES.md).

---

## Bahasa Indonesia

Plugin router membaca data yang sudah diketahui router kamu (nama perangkat dari DHCP, tabel ARP, pemakaian per
perangkat) lalu menggabungkannya ke hasil scan. MikroTik sudah ada. Merek lain cocok banget buat PR besar pertama kamu.

**Aturan utamanya: plugin wajib read-only.** Boleh baca lease, ARP dan counter trafik. Nggak boleh ngubah konfigurasi,
nendang atau blokir perangkat, reboot, atau login ke mana pun selain router yang ditunjuk user.

Cara bikinnya:

1. Turunkan `RouterSource`, isi `collect()` yang mengembalikan `RouterData` (lihat tabel di atas).
   Kalau nggak tahu nilainya, biarkan `None`. **Jangan pernah ngarang angka trafik.**
2. Taruh di `src/whosonmywifi/routers/<merek>.py` dan daftarkan di `_builtin()`, atau rilis sebagai paket sendiri
   lewat entry point `whosonmywifi.routers`.
3. Tes pakai server palsu kayak `tests/test_mikrotik.py`, termasuk cek bahwa cuma perintah baca yang dikirim.
4. Semua teks yang dilihat user harus ada versi Inggris dan Indonesianya.

Yang lagi dicari: OpenWrt, TP-Link, ONT ZTE / Huawei / FiberHome (modem IndiHome dkk.), UniFi, ASUSWRT, pfSense / OPNsense.
