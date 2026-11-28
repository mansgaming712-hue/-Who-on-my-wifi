"""Tiny i18n layer. English and Indonesian, picked from the system language.

Rule: Indonesian system language -> Indonesian, anything else -> English.
Override with ``--lang id|en`` or the ``WHOSONMYWIFI_LANG`` env var.
"""

from __future__ import annotations

import locale
import os
import sys

SUPPORTED = ("en", "id")

STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "tagline": "See every device on your own WiFi.",
        "scanning": "Scanning your network {net} ...",
        "scan_done": "Found {n} device(s) in {secs:.1f}s.",
        "you": "This computer",
        "router": "Router",
        "col_ip": "IP",
        "col_mac": "MAC",
        "col_vendor": "Vendor",
        "col_name": "Name",
        "col_type": "Type",
        "col_bw": "Traffic",
        "col_status": "Status",
        "status_known": "known",
        "status_new": "NEW",
        "status_unknown": "who's this?",
        "randomized": "Private (random) MAC",
        "bw_unavailable": "Per-device traffic: unavailable without router access. Use --mikrotik to read it from a MikroTik router.",
        "bw_mikrotik": "Per-device traffic from your router ({source}, {secs}s sample).",
        "summary_unknown": "{n} device(s) you haven't labeled yet. Label the ones you recognize: whos-on-my-wifi known add <MAC> \"Mom's phone\"",
        "summary_all_known": "All devices are labeled. Nobody suspicious.",
        "new_since": "{n} device(s) never seen before on this network.",
        "not_private": "Refusing to scan {net}: it is not a private home network range.",
        "too_big": "Your network {net} is large; scanning only {small} around this computer.",
        "no_network": "Could not detect your local network. Are you connected to WiFi/LAN? (An IPv4 address is needed.)",
        "oui_updated": "Vendor list updated: {n} makers. Saved for this user only.",
        "oui_failed": "Could not update the vendor list: {err}. The built-in list is still used.",
        "dashboard_at": "Dashboard running at {url}  (Ctrl+C to stop)",
        "business_on": "Business mode: sign-in required ({n} accounts). Every sign-in and change goes to the audit log.",
        "business_no_admin": "Business mode needs an admin account first: wifiwho users add <name> --role admin",
        "users_file_bad": "The accounts file {path} is damaged, so nobody can sign in. Fix or remove it, then add users again.",
        "user_none": "No accounts yet. Add one with: wifiwho users add <name> --role admin",
        "user_need_name": "Give a user name, e.g. wifiwho users add budi --role viewer",
        "user_need_role": "Give the new role: --role admin or --role viewer",
        "user_pw_prompt": "New password for {name}: ",
        "user_pw_again": "Type it again: ",
        "user_pw_mismatch": "The two passwords don't match. Nothing was changed.",
        "user_pw_short": "The password needs at least {n} characters.",
        "user_pw_long": "The password can have at most {n} characters.",
        "user_bad_name": "User names use 1 to 32 lowercase letters, digits, dots, dashes or underscores.",
        "user_bad_role": "The role must be admin or viewer.",
        "user_exists": "{name} already exists. To change the password: wifiwho users passwd {name}",
        "user_unknown": "There is no account called {name}.",
        "user_last_admin": "That's the last admin. Add another admin first.",
        "user_added": "Added {name} ({role}). Kept on this computer only, password stored as a hash.",
        "user_removed": "Removed {name}. Their sign-ins end at once.",
        "user_pw_changed": "Password changed for {name}. Their other sign-ins end at once.",
        "user_role_changed": "{name} is now {role}.",
        "mikrotik_connecting": "Connecting to MikroTik {host} ...",
        "mikrotik_failed": "MikroTik: {err}",
        "mikrotik_password": "MikroTik password for {user}@{host}: ",
        "known_added": 'Labeled {mac} as "{name}".',
        "known_removed": "Removed label for {mac}.",
        "known_missing": "{mac} has no label.",
        "known_empty": "No labeled devices yet.",
        "bad_mac": "That doesn't look like a MAC address: {mac}",
        "ai_on": "AI guess: on ({provider}). Device info is sent to that provider.",
        "ai_failed": "AI guess failed: {err}",
        "demo_note": "Demo mode: fake devices, no network scan.",
        "ethics": "Only scan networks you own or are allowed to manage.",
        "back_after": "{name} is back after {days} day(s) away.",
        "gone_since": "{n} device(s) went offline since the last scan: {names}",
        "went_offline": "{name} went offline.",
        "online_again": "{name} is back online.",
        "watch_offline_on": "Offline alerts on for {n} labeled device(s).",
        "speed_running": "Testing your internet speed with {server} (about {secs}s) ...",
        "speed_result": "Download {down}  ·  Upload {up}  ·  Ping {ping} ms",
        "speed_history": "Last {n} test(s)  ↓ {spark}  average {avg}",
        "speed_none": "No speed tests yet. Run: wifiwho speedtest",
        "speed_failed": "Speed test failed: {err}",
        "conf_high": "sure",
        "conf_medium": "likely",
        "conf_low": "a guess",
        "low_conf_note": "A type ending in ? is a weak guess (only one hint, like the vendor or a private MAC).",
        "name_from": "Name from",
        "cfg_error": "Config problem in {path}: {err}",
        "cfg_missing": "Make one with: wifiwho monitor --init --config {path}",
        "cfg_exists": "{path} already exists, so it was left as it is.",
        "cfg_written": "Wrote a sample config to {path}. Edit it (set authorized = yes only for a network you may monitor), then run: wifiwho monitor --config {path}",
        "cfg_router_password": "The config names a router. Set {env} with its password first.",
        "mon_not_authorized": "Not scanning: {path} doesn't say this network is authorised yet. Set authorized = yes in [site] only if you own {net} or have permission to monitor it.",
        "mon_no_network": "Not scanning: set network in [site] of {path} to the network this site may scan, for example {net}.",
        "mon_wrong_network": "Not scanning: this computer is on {net}, but {path} is for {expected}.",
        "mon_started": "Monitoring {site} ({net}) every {secs}s. Alerts: {channels}.",
        "mon_no_channels": "none, only this log",
        "mon_scan_line": "[{when}] {n} device(s), {events} event(s)",
        "mon_scan_failed": "Scan failed, trying again next round: {err}",
        "alert_missing_secret": "Alert channel skipped, {what}",
        "alert_none": "No alert channel is set up in the config.",
        "alert_test_subject": "{site}: test alert",
        "alert_test": "Test alert from Who's On My WiFi at {site}. If you can read this, alerts work.",
        "alert_sent": "Alert sent via {channel}.",
        "alert_failed": "Alert via {channel} failed: {err}",
        "alert_new": "{n} new device(s)",
        "alert_offline": "{n} went offline",
        "alert_online": "{n} back online",
        "alert_back": "{n} back after days away",
        "alert_footer": "Network {net}, {when}.",
        "ev_new": "New",
        "ev_offline": "Offline",
        "ev_online": "Back online",
        "ev_back": "Back",
        "ev_days": "away {days} day(s)",
        "hist_empty": "No history yet. Run: wifiwho monitor --init, then wifiwho monitor",
        "hist_scan_devices": "{n} device(s)",
        "os_error": "Could not finish: {err}",
        "evi_title": "Evidence: where each fact came from",
        "evi_last_seen": "Last seen",
        "evi_none": "No evidence recorded for this device.",
        "evi_demo": "Demo devices: the sources below are examples, not a real scan.",
        "evi_hint": "Check it yourself: compare IP and MAC with your router's DHCP list, or run 'arp -a'.",
        "evf_ip": "IP address",
        "evf_mac": "MAC address",
        "evf_vendor": "Maker",
        "evf_name": "Name",
        "evf_model": "Model",
        "evf_vendor_class": "DHCP vendor class",
        "evf_type": "Device type",
        "evf_ports": "Open ports",
        "evf_traffic": "Traffic",
        "evf_role": "Role",
        "evs_arp": "ARP table (this computer's neighbour cache)",
        "evs_ping": "answered a ping",
        "evs_ssdp": "answered a UPnP search",
        "evs_router": "router's DHCP lease / host list",
        "evs_mdns": "mDNS (Bonjour) name",
        "evs_netbios": "NetBIOS name (Windows)",
        "evs_upnp": "UPnP device description",
        "evs_dns": "reverse DNS",
        "evs_oui": "IEEE vendor list (first half of the MAC)",
        "evs_macbit": "private MAC bit set: the maker can't be known",
        "evs_rules": "guessed from the facts above",
        "evs_ai": "AI hint (a guess, not a measurement)",
        "evs_tcp": "TCP connect test",
        "evs_self": "this computer's own address",
        "evs_route": "default route of this computer",
        "evs_label": "name you gave it",
        "evs_demo": "demo data",
        "speed_privacy": "The speed test only talks to {server}, and only when you run it. Results stay on this computer.",
        "t_router": "Router",
        "t_phone": "Phone",
        "t_tablet": "Tablet",
        "t_computer": "Laptop / PC",
        "t_tv": "Smart TV",
        "t_media": "Streaming device",
        "t_speaker": "Smart speaker",
        "t_iot": "Smart home / IoT",
        "t_camera": "Camera / CCTV",
        "t_printer": "Printer",
        "t_console": "Game console",
        "t_nas": "NAS / Server",
        "t_ap": "Access point / Mesh",
        "t_unknown": "Unknown",
    },
    "id": {
        "tagline": "Lihat semua perangkat yang nyambung ke WiFi kamu sendiri.",
        "scanning": "Lagi scan jaringan kamu {net} ...",
        "scan_done": "Ketemu {n} perangkat dalam {secs:.1f} detik.",
        "you": "Komputer ini",
        "router": "Router",
        "col_ip": "IP",
        "col_mac": "MAC",
        "col_vendor": "Merek",
        "col_name": "Nama",
        "col_type": "Jenis",
        "col_bw": "Pemakaian",
        "col_status": "Status",
        "status_known": "dikenal",
        "status_new": "BARU",
        "status_unknown": "siapa nih?",
        "randomized": "MAC acak (privat)",
        "bw_unavailable": "Pemakaian per perangkat: nggak tersedia tanpa akses router. Pakai --mikrotik buat baca dari router MikroTik.",
        "bw_mikrotik": "Pemakaian per perangkat dari router kamu ({source}, sampel {secs} detik).",
        "summary_unknown": '{n} perangkat belum kamu kasih nama. Kasih label yang kamu kenal: whos-on-my-wifi known add <MAC> "HP Mama"',
        "summary_all_known": "Semua perangkat udah dikenal. Aman, nggak ada yang nyolong.",
        "new_since": "{n} perangkat belum pernah kelihatan sebelumnya di jaringan ini.",
        "not_private": "Nggak mau scan {net}: itu bukan jaringan rumah privat.",
        "too_big": "Jaringan kamu {net} gede banget; cuma scan {small} di sekitar komputer ini.",
        "no_network": "Jaringan lokal nggak kedeteksi. Udah nyambung ke WiFi/LAN? (Butuh alamat IPv4.)",
        "oui_updated": "Daftar vendor diperbarui: {n} merek. Disimpan untuk user ini saja.",
        "oui_failed": "Daftar vendor gagal diperbarui: {err}. Daftar bawaan tetap dipakai.",
        "dashboard_at": "Dashboard jalan di {url}  (Ctrl+C buat berhenti)",
        "business_on": "Mode bisnis: wajib masuk ({n} akun). Tiap login dan perubahan dicatat di log audit.",
        "business_no_admin": "Mode bisnis butuh akun admin dulu: wifiwho users add <nama> --role admin",
        "users_file_bad": "File akun {path} rusak, jadi nggak ada yang bisa masuk. Perbaiki atau hapus, lalu tambah user lagi.",
        "user_none": "Belum ada akun. Tambah dengan: wifiwho users add <nama> --role admin",
        "user_need_name": "Kasih nama user, misalnya wifiwho users add budi --role viewer",
        "user_need_role": "Kasih peran barunya: --role admin atau --role viewer",
        "user_pw_prompt": "Password baru untuk {name}: ",
        "user_pw_again": "Ketik sekali lagi: ",
        "user_pw_mismatch": "Dua password-nya nggak sama. Nggak ada yang diubah.",
        "user_pw_short": "Password minimal {n} karakter.",
        "user_pw_long": "Password maksimal {n} karakter.",
        "user_bad_name": "Nama user pakai 1 sampai 32 huruf kecil, angka, titik, strip atau garis bawah.",
        "user_bad_role": "Perannya harus admin atau viewer.",
        "user_exists": "{name} sudah ada. Untuk ganti password: wifiwho users passwd {name}",
        "user_unknown": "Nggak ada akun bernama {name}.",
        "user_last_admin": "Itu admin terakhir. Tambah admin lain dulu.",
        "user_added": "{name} ditambahkan ({role}). Cuma disimpan di komputer ini, password-nya disimpan sebagai hash.",
        "user_removed": "{name} dihapus. Login-nya langsung berakhir.",
        "user_pw_changed": "Password {name} diganti. Login lainnya langsung berakhir.",
        "user_role_changed": "{name} sekarang {role}.",
        "mikrotik_connecting": "Nyambung ke MikroTik {host} ...",
        "mikrotik_failed": "MikroTik: {err}",
        "mikrotik_password": "Password MikroTik buat {user}@{host}: ",
        "known_added": '{mac} dikasih label "{name}".',
        "known_removed": "Label {mac} dihapus.",
        "known_missing": "{mac} belum punya label.",
        "known_empty": "Belum ada perangkat yang dikasih label.",
        "bad_mac": "Itu kayaknya bukan alamat MAC: {mac}",
        "ai_on": "Tebakan AI: nyala ({provider}). Info perangkat dikirim ke provider itu.",
        "ai_failed": "Tebakan AI gagal: {err}",
        "demo_note": "Mode demo: perangkat palsu, nggak scan jaringan.",
        "ethics": "Cuma scan jaringan milik sendiri atau yang kamu kelola.",
        "back_after": "{name} muncul lagi setelah {days} hari menghilang.",
        "gone_since": "{n} perangkat offline sejak scan terakhir: {names}",
        "went_offline": "{name} offline.",
        "online_again": "{name} online lagi.",
        "watch_offline_on": "Notif offline nyala buat {n} perangkat yang udah dilabel.",
        "speed_running": "Lagi tes kecepatan internet kamu lewat {server} (sekitar {secs} detik) ...",
        "speed_result": "Download {down}  ·  Upload {up}  ·  Ping {ping} ms",
        "speed_history": "{n} tes terakhir  ↓ {spark}  rata-rata {avg}",
        "speed_none": "Belum ada tes kecepatan. Jalanin: wifiwho speedtest",
        "speed_failed": "Tes kecepatan gagal: {err}",
        "conf_high": "yakin",
        "conf_medium": "kemungkinan",
        "conf_low": "tebakan",
        "low_conf_note": "Jenis yang ada ? di belakangnya cuma tebakan lemah (petunjuknya cuma satu, misal merek atau MAC acak).",
        "name_from": "Nama dari",
        "cfg_error": "Ada masalah di config {path}: {err}",
        "cfg_missing": "Bikin dulu pakai: wifiwho monitor --init --config {path}",
        "cfg_exists": "{path} sudah ada, jadi nggak diubah.",
        "cfg_written": "Contoh config sudah ditulis ke {path}. Edit dulu (isi authorized = yes cuma buat jaringan yang boleh kamu pantau), lalu jalankan: wifiwho monitor --config {path}",
        "cfg_router_password": "Config-nya nyebut router. Isi {env} dengan password-nya dulu.",
        "mon_not_authorized": "Nggak nge-scan: {path} belum nyatakan jaringan ini diizinkan. Isi authorized = yes di [site] cuma kalau {net} punya kamu atau kamu punya izin buat memantaunya.",
        "mon_no_network": "Nggak nge-scan: isi network di [site] pada {path} dengan jaringan yang boleh di-scan di lokasi ini, misalnya {net}.",
        "mon_wrong_network": "Nggak nge-scan: komputer ini ada di {net}, tapi {path} buat {expected}.",
        "mon_started": "Memantau {site} ({net}) tiap {secs} detik. Notifikasi: {channels}.",
        "mon_no_channels": "nggak ada, cuma log ini",
        "mon_scan_line": "[{when}] {n} perangkat, {events} kejadian",
        "mon_scan_failed": "Scan gagal, dicoba lagi putaran berikutnya: {err}",
        "alert_missing_secret": "Saluran notifikasi dilewati, {what}",
        "alert_none": "Belum ada saluran notifikasi di config.",
        "alert_test_subject": "{site}: tes notifikasi",
        "alert_test": "Tes notifikasi dari Who's On My WiFi di {site}. Kalau pesan ini kebaca, notifikasinya jalan.",
        "alert_sent": "Notifikasi terkirim lewat {channel}.",
        "alert_failed": "Notifikasi lewat {channel} gagal: {err}",
        "alert_new": "{n} perangkat baru",
        "alert_offline": "{n} offline",
        "alert_online": "{n} online lagi",
        "alert_back": "{n} muncul lagi setelah berhari-hari",
        "alert_footer": "Jaringan {net}, {when}.",
        "ev_new": "Baru",
        "ev_offline": "Offline",
        "ev_online": "Online lagi",
        "ev_back": "Muncul lagi",
        "ev_days": "hilang {days} hari",
        "hist_empty": "Belum ada riwayat. Jalankan: wifiwho monitor --init, lalu wifiwho monitor",
        "hist_scan_devices": "{n} perangkat",
        "os_error": "Nggak bisa selesai: {err}",
        "evi_title": "Bukti: tiap data asalnya dari mana",
        "evi_last_seen": "Terakhir kelihatan",
        "evi_none": "Belum ada bukti yang tercatat untuk perangkat ini.",
        "evi_demo": "Perangkat demo: sumber di bawah cuma contoh, bukan hasil scan beneran.",
        "evi_hint": "Cek sendiri: cocokkan IP dan MAC dengan daftar DHCP di router, atau jalankan 'arp -a'.",
        "evf_ip": "Alamat IP",
        "evf_mac": "Alamat MAC",
        "evf_vendor": "Merek",
        "evf_name": "Nama",
        "evf_model": "Model",
        "evf_vendor_class": "Vendor class DHCP",
        "evf_type": "Jenis perangkat",
        "evf_ports": "Port terbuka",
        "evf_traffic": "Pemakaian",
        "evf_role": "Peran",
        "evs_arp": "tabel ARP (cache tetangga komputer ini)",
        "evs_ping": "membalas ping",
        "evs_ssdp": "membalas pencarian UPnP",
        "evs_router": "lease DHCP / daftar host di router",
        "evs_mdns": "nama mDNS (Bonjour)",
        "evs_netbios": "nama NetBIOS (Windows)",
        "evs_upnp": "deskripsi perangkat UPnP",
        "evs_dns": "reverse DNS",
        "evs_oui": "daftar vendor IEEE (separuh awal MAC)",
        "evs_macbit": "bit MAC acak nyala: mereknya nggak bisa diketahui",
        "evs_rules": "tebakan dari data di atas",
        "evs_ai": "petunjuk AI (tebakan, bukan pengukuran)",
        "evs_tcp": "tes koneksi TCP",
        "evs_self": "alamat komputer ini sendiri",
        "evs_route": "default route komputer ini",
        "evs_label": "nama yang kamu kasih",
        "evs_demo": "data demo",
        "speed_privacy": "Tes kecepatan cuma ngobrol sama {server}, dan cuma pas kamu jalanin. Hasilnya disimpan di komputer ini aja.",
        "t_router": "Router",
        "t_phone": "HP",
        "t_tablet": "Tablet",
        "t_computer": "Laptop / PC",
        "t_tv": "Smart TV",
        "t_media": "Perangkat streaming",
        "t_speaker": "Speaker pintar",
        "t_iot": "Perangkat IoT",
        "t_camera": "Kamera / CCTV",
        "t_printer": "Printer",
        "t_console": "Konsol game",
        "t_nas": "NAS / Server",
        "t_ap": "Access point / Mesh",
        "t_unknown": "Nggak dikenal",
    },
}


def _normalize(code: str | None) -> str | None:
    if not code:
        return None
    code = code.strip().lower().replace("-", "_")
    if code in ("c", "posix"):
        return None
    base = code.split(".")[0].split("_")[0]
    # "in" is the legacy ISO code for Indonesian (still used by some Java/Android stacks)
    if base in ("id", "in", "indonesian"):
        return "id"
    return "en" if base else None


def _windows_ui_language() -> str | None:
    if sys.platform != "win32":
        return None
    try:
        import ctypes

        lcid = ctypes.windll.kernel32.GetUserDefaultUILanguage()  # type: ignore[attr-defined]
        return locale.windows_locale.get(lcid)
    except Exception:
        return None


def detect_lang(explicit: str | None = None) -> str:
    """Return 'id' or 'en'."""
    for candidate in (explicit, os.environ.get("WHOSONMYWIFI_LANG")):
        norm = _normalize(candidate)
        if candidate and norm in SUPPORTED:
            return norm
    for var in ("LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG"):
        val = os.environ.get(var)
        if val:
            # LANGUAGE can be a list like "id:en"
            norm = _normalize(val.split(":")[0])
            if norm:
                return norm
    win = _normalize(_windows_ui_language())
    if win:
        return win
    try:
        norm = _normalize(locale.getlocale()[0])
        if norm:
            return norm
    except Exception:
        pass
    return "en"


class T:
    """Translator bound to one language."""

    def __init__(self, lang: str = "en"):
        self.lang = lang if lang in SUPPORTED else "en"

    def __call__(self, key: str, **kw) -> str:
        text = STRINGS[self.lang].get(key) or STRINGS["en"].get(key) or key
        return text.format(**kw) if kw else text

    def type_label(self, device_type: str) -> str:
        return self(f"t_{device_type}")
