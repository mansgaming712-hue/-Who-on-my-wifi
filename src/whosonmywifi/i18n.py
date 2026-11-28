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
        "no_network": "Could not detect your local network. Are you connected to WiFi/LAN?",
        "dashboard_at": "Dashboard running at {url}  (Ctrl+C to stop)",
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
        "no_network": "Jaringan lokal nggak kedeteksi. Udah nyambung ke WiFi/LAN?",
        "dashboard_at": "Dashboard jalan di {url}  (Ctrl+C buat berhenti)",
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
