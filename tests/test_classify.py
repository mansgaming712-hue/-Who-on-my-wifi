import pytest

from whosonmywifi.classify import classify
from whosonmywifi.models import Device


@pytest.mark.parametrize(
    "kw,expected",
    [
        ({"vendor": "MikroTik", "open_ports": [8291]}, "router"),
        ({"hostname": "Budis-iPhone"}, "phone"),
        ({"hostname": "Ayu-iPad"}, "tablet"),
        ({"vendor": "Xiaomi", "hostname": "Redmi-Note-13"}, "phone"),
        ({"hostname": "DESKTOP-ABC123", "vendor": "Intel"}, "computer"),
        ({"vendor": "LG", "hostname": "LG-webOS-TV"}, "tv"),
        ({"vendor": "Google", "open_ports": [8008, 8009]}, "media"),
        ({"vendor": "Espressif (ESP32/ESP8266)"}, "iot"),
        ({"vendor": "Hikvision", "open_ports": [554]}, "camera"),
        ({"hostname": "EPSON-L3250", "open_ports": [9100]}, "printer"),
        ({"vendor": "Sony PlayStation", "hostname": "PS5-Kamar"}, "console"),
        ({"vendor": "Synology", "open_ports": [5000]}, "nas"),
    ],
)
def test_classify(kw, expected):
    assert classify(Device(ip="192.168.1.9", **kw))[0] == expected


def test_gateway_is_router():
    assert classify(Device(ip="192.168.1.1", is_gateway=True))[0] == "router"


def test_random_mac_alone_is_phone():
    dtype, reason = classify(Device(ip="192.168.1.9", randomized_mac=True))
    assert dtype == "phone" and "random" in reason


def test_nothing_known():
    assert classify(Device(ip="192.168.1.9"))[0] == "unknown"


def test_user_fingerprints_override(tmp_path, monkeypatch):
    import json

    from whosonmywifi import classify as c
    from whosonmywifi.store import config_dir

    config_dir().mkdir(parents=True, exist_ok=True)
    (config_dir() / "fingerprints.json").write_text(
        json.dumps({"rules": [{"id": "mine", "type": "camera", "hostname": ["^warung"], "weight": 5}]})
    )
    c.load_rules.cache_clear()
    assert classify(Device(ip="192.168.1.9", hostname="warung-cam"))[0] == "camera"


def test_fingerprint_db_is_valid():
    import json
    from importlib import resources

    from whosonmywifi.classify import DEVICE_TYPES

    data = json.loads((resources.files("whosonmywifi") / "data" / "fingerprints.json").read_text())
    ids = [r["id"] for r in data["rules"]]
    assert len(ids) == len(set(ids)), "rule ids must be unique"
    for r in data["rules"]:
        assert r["type"] in DEVICE_TYPES, r["id"]
        assert set(r) <= {"id", "type", "vendor", "ports", "hostname", "dhcp_class", "weight", "note"}, r["id"]
