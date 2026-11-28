import pytest

from whosonmywifi.oui import is_randomized, is_valid_mac, lookup_vendor, normalize_mac, short_vendor


@pytest.mark.parametrize("raw", ["AA:BB:CC:DD:EE:FF", "aa-bb-cc-dd-ee-ff", "aabb.ccdd.eeff", "aabbccddeeff", "a:b:c:d:e:f"])
def test_normalize_mac(raw):
    out = normalize_mac(raw)
    assert len(out) == 17 and out.count(":") == 5 and out == out.lower()


def test_normalize_short_octets():
    assert normalize_mac("a:b:c:d:e:f") == "0a:0b:0c:0d:0e:0f"


@pytest.mark.parametrize("bad", ["", "zz:zz:zz:zz:zz:zz", "aa:bb:cc", "192.168.1.1"])
def test_normalize_rejects(bad):
    with pytest.raises(ValueError):
        normalize_mac(bad)


def test_invalid_special_macs():
    assert not is_valid_mac("ff:ff:ff:ff:ff:ff")
    assert not is_valid_mac("00:00:00:00:00:00")
    assert is_valid_mac("48:8f:5a:11:22:01")


def test_randomized():
    assert is_randomized("3a:91:c4:7d:e2:22")  # 0x3a has the local bit
    assert is_randomized("de:ad:be:ef:00:01")
    assert not is_randomized("48:8f:5a:11:22:01")
    assert not is_randomized("not a mac")


def test_vendor_lookup_bundled_db():
    assert lookup_vendor("48:8f:5a:00:00:01") == "MikroTik"
    assert lookup_vendor("8c:85:90:00:00:01") == "Apple"
    assert lookup_vendor("34:be:00:00:00:01") == "Samsung"
    assert lookup_vendor("3a:91:c4:7d:e2:22") == ""


def test_short_vendor_trims_suffixes():
    assert short_vendor("Shenzhen Something Technology Co.,Ltd") == "Shenzhen Something Technology"
    assert short_vendor("Beijing Xiaomi Mobile Software Co., Ltd") == "Xiaomi"
    assert short_vendor("") == ""
