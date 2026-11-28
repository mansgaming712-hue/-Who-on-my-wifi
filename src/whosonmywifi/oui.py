"""MAC address helpers and vendor (OUI) lookup.

The bundled ``data/oui.tsv.gz`` holds the IEEE MA-L registry. Run
``whos-on-my-wifi update-oui`` to download a fresh copy into your user config dir.
"""

from __future__ import annotations

import gzip
import re
from functools import lru_cache
from importlib import resources
from pathlib import Path

from .models import safe_text
from .store import config_dir

_MAC_RE = re.compile(r"^([0-9a-f]{1,2}[:\-]){5}[0-9a-f]{1,2}$|^[0-9a-f]{12}$|^([0-9a-f]{4}\.){2}[0-9a-f]{4}$")

IEEE_OUI_CSV_URL = "https://standards-oui.ieee.org/oui/oui.csv"

# Long registry names -> the brand people actually recognize.
_SHORT_NAMES = [
    ("apple", "Apple"),
    ("samsung", "Samsung"),
    ("xiaomi", "Xiaomi"),
    ("beijing xiaomi", "Xiaomi"),
    ("guangdong oppo", "OPPO"),
    ("oppo", "OPPO"),
    ("vivo mobile", "vivo"),
    ("realme", "realme"),
    ("oneplus", "OnePlus"),
    ("huawei", "Huawei"),
    ("honor device", "Honor"),
    ("infinix", "Infinix"),
    ("tecno", "TECNO"),
    ("transsion", "Transsion (Infinix/TECNO/itel)"),
    ("google", "Google"),
    ("motorola", "Motorola"),
    ("lenovo", "Lenovo"),
    ("asustek", "ASUS"),
    ("hewlett packard", "HP"),
    ("hp inc", "HP"),
    ("dell", "Dell"),
    ("acer", "Acer"),
    ("intel corporate", "Intel"),
    ("intel", "Intel"),
    ("microsoft", "Microsoft"),
    ("azurewave", "AzureWave (WiFi module)"),
    ("liteon", "Lite-On (WiFi module)"),
    ("lite-on", "Lite-On (WiFi module)"),
    ("hon hai", "Foxconn"),
    ("realtek", "Realtek"),
    ("mediatek", "MediaTek"),
    ("qualcomm", "Qualcomm"),
    ("murata", "Murata (WiFi module)"),
    ("routerboard", "MikroTik"),
    ("mikrotik", "MikroTik"),
    ("tp-link", "TP-Link"),
    ("tp link", "TP-Link"),
    ("mercusys", "Mercusys"),
    ("tenda", "Tenda"),
    ("shenzhen tenda", "Tenda"),
    ("d-link", "D-Link"),
    ("netgear", "Netgear"),
    ("ubiquiti", "Ubiquiti"),
    ("cisco", "Cisco"),
    ("ruijie", "Ruijie"),
    ("zte", "ZTE"),
    ("fiberhome", "FiberHome"),
    ("fiberhome telecommunication", "FiberHome"),
    ("tenda technology", "Tenda"),
    ("totolink", "TOTOLINK"),
    ("zyxel", "Zyxel"),
    ("linksys", "Linksys"),
    ("espressif", "Espressif (ESP32/ESP8266)"),
    ("tuya", "Tuya"),
    ("raspberry pi", "Raspberry Pi"),
    ("hangzhou hikvision", "Hikvision"),
    ("hikvision", "Hikvision"),
    ("zhejiang dahua", "Dahua"),
    ("dahua", "Dahua"),
    ("ezviz", "EZVIZ"),
    ("lg electronics", "LG"),
    ("lg innotek", "LG"),
    ("sony interactive", "Sony PlayStation"),
    ("sony", "Sony"),
    ("tcl", "TCL"),
    ("hisense", "Hisense"),
    ("sharp", "Sharp"),
    ("panasonic", "Panasonic"),
    ("nintendo", "Nintendo"),
    ("roku", "Roku"),
    ("amazon technologies", "Amazon"),
    ("amazon", "Amazon"),
    ("sonos", "Sonos"),
    ("canon", "Canon"),
    ("seiko epson", "Epson"),
    ("epson", "Epson"),
    ("brother", "Brother"),
    ("synology", "Synology"),
    ("qnap", "QNAP"),
    ("vmware", "VMware"),
    ("oracle", "VirtualBox"),
    ("nokia", "Nokia"),
]


def normalize_mac(mac: str) -> str:
    """Return ``aa:bb:cc:dd:ee:ff`` or raise ValueError."""
    if not mac:
        raise ValueError("empty MAC")
    s = mac.strip().lower()
    if not _MAC_RE.match(s):
        raise ValueError(f"invalid MAC: {mac!r}")
    hexchars = re.sub(r"[^0-9a-f]", "", s)
    if ":" in s or "-" in s:
        parts = re.split(r"[:\-]", s)
        hexchars = "".join(p.zfill(2) for p in parts)
    if len(hexchars) != 12:
        raise ValueError(f"invalid MAC: {mac!r}")
    return ":".join(hexchars[i : i + 2] for i in range(0, 12, 2))


def is_valid_mac(mac: str) -> bool:
    try:
        m = normalize_mac(mac)
    except ValueError:
        return False
    return m not in ("00:00:00:00:00:00", "ff:ff:ff:ff:ff:ff")


def is_randomized(mac: str) -> bool:
    """True for locally administered MACs (iOS/Android/Windows "private address")."""
    try:
        first = int(normalize_mac(mac)[:2], 16)
    except ValueError:
        return False
    return bool(first & 0x02) and not bool(first & 0x01)


def _user_oui_path() -> Path:
    return config_dir() / "oui.tsv.gz"


@lru_cache(maxsize=1)
def _table() -> dict[str, str]:
    table: dict[str, str] = {}
    user = _user_oui_path()
    try:
        if user.exists():
            fh = gzip.open(user, "rt", encoding="utf-8")
        else:
            ref = resources.files("whosonmywifi") / "data" / "oui.tsv.gz"
            fh = gzip.open(ref.open("rb"), "rt", encoding="utf-8")  # type: ignore[arg-type]
        with fh:
            for line in fh:
                if not line or line[0] == "#":
                    continue
                key, _, name = line.rstrip("\n").partition("\t")
                if key and name:
                    table[key] = name
    except Exception:
        pass
    return table


def raw_vendor(mac: str) -> str:
    try:
        key = normalize_mac(mac).replace(":", "")[:6].upper()
    except ValueError:
        return ""
    return _table().get(key, "")


def short_vendor(name: str) -> str:
    if not name:
        return ""
    low = name.lower()
    for needle, short in _SHORT_NAMES:
        if low.startswith(needle) or f" {needle}" in f" {low}":
            return short
    # Trim the usual suffixes: "Foo Technology Co.,Ltd" -> "Foo Technology"
    cleaned = re.split(r",| co\.| corp| inc| ltd| limited| gmbh| llc| s\.a\.| technologies", name, flags=re.I)[0]
    return cleaned.strip() or name


def lookup_vendor(mac: str) -> str:
    return short_vendor(raw_vendor(mac))


MAX_OUI_DOWNLOAD = 64 * 1024 * 1024


def update_oui(url: str = IEEE_OUI_CSV_URL, timeout: float = 60.0) -> int:
    """Download the latest IEEE OUI CSV into the user config dir. Returns entry count."""
    import csv
    import io
    import urllib.request

    req = urllib.request.Request(url, headers={"User-Agent": "whos-on-my-wifi"})  # noqa: S310 (fixed https URL)
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (fixed https URL)
        raw = resp.read(MAX_OUI_DOWNLOAD + 1)
    if len(raw) > MAX_OUI_DOWNLOAD:  # the real list is a few MB; anything this big isn't it
        raise RuntimeError("downloaded OUI list is too large")
    text = raw.decode("utf-8", errors="replace")
    rows: dict[str, str] = {}
    for row in csv.reader(io.StringIO(text)):
        if len(row) >= 3 and re.fullmatch(r"[0-9A-Fa-f]{6}", row[1].strip()):
            name = safe_text(row[2], 120).replace("\t", " ")
            if name:
                rows[row[1].strip().upper()] = name
    if len(rows) < 1000:
        raise RuntimeError("downloaded OUI list looks incomplete")
    path = _user_oui_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as f:
        f.write(f"# IEEE MA-L downloaded from {url}\n")
        for k in sorted(rows):
            f.write(f"{k}\t{rows[k]}\n")
    _table.cache_clear()
    return len(rows)
