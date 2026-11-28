from whosonmywifi import discover, mdns

PROC_ARP = """IP address       HW type     Flags       HW address            Mask     Device
192.168.1.1      0x1         0x2         48:8f:5a:11:22:01     *        wlan0
192.168.1.50     0x1         0x0         00:00:00:00:00:00     *        wlan0
192.168.1.66     0x1         0x2         DE:AD:BE:EF:66:66     *        wlan0"""

IP_NEIGH = """192.168.1.1 dev wlan0 lladdr 48:8f:5a:11:22:01 REACHABLE
192.168.1.9 dev wlan0  FAILED
192.168.1.77 dev wlan0 lladdr 0c:fe:45:77:77:77 STALE"""

MAC_ARP = """? (192.168.1.1) at 48:8f:5a:11:22:1 on en0 ifscope [ethernet]
? (192.168.1.255) at ff:ff:ff:ff:ff:ff on en0 ifscope [ethernet]
? (192.168.1.30) at (incomplete) on en0 ifscope [ethernet]"""

WIN_ARP = """Interface: 192.168.1.7 --- 0xb
  Alamat Internet       Alamat Fisik          Jenis
  192.168.1.1           48-8f-5a-11-22-01     dinamis
  192.168.1.255         ff-ff-ff-ff-ff-ff     statis"""


def test_parse_proc_net_arp():
    assert discover.parse_proc_net_arp(PROC_ARP) == {"192.168.1.1": "48:8f:5a:11:22:01", "192.168.1.66": "de:ad:be:ef:66:66"}


def test_parse_ip_neigh():
    assert discover.parse_ip_neigh(IP_NEIGH) == {"192.168.1.1": "48:8f:5a:11:22:01", "192.168.1.77": "0c:fe:45:77:77:77"}


def test_parse_arp_a_mac_and_windows_any_language():
    assert discover.parse_arp_a(MAC_ARP) == {"192.168.1.1": "48:8f:5a:11:22:01"}
    assert discover.parse_arp_a(WIN_ARP) == {"192.168.1.1": "48:8f:5a:11:22:01"}


def test_ping_cmd_has_target():
    assert discover.ping_cmd("192.168.1.5")[-1] == "192.168.1.5"


def _ptr_response(name: str) -> bytes:
    import struct

    q = mdns.build_query("192.168.1.22", txid=0)[12:]
    rdata = b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\x00"
    header = struct.pack("!HHHHHH", 0, 0x8400, 1, 1, 0, 0)
    answer = b"\xc0\x0c" + struct.pack("!HHIH", 12, 1, 120, len(rdata)) + rdata
    return header + q + answer


def test_mdns_roundtrip_parse():
    assert mdns.clean_name(mdns.parse_ptr_response(_ptr_response("Ayus-iPhone.local"))) == "Ayus-iPhone"
    assert mdns.parse_ptr_response(b"short") == ""
