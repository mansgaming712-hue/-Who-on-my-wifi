import ipaddress

from whosonmywifi import netinfo

IP_ADDR = """1: lo    inet 127.0.0.1/8 scope host lo
2: wlan0    inet 192.168.1.23/24 brd 192.168.1.255 scope global dynamic wlan0"""

IFCONFIG = """en0: flags=8863<UP,BROADCAST,SMART,RUNNING,SIMPLEX,MULTICAST> mtu 1500
	inet 10.0.0.42 netmask 0xffffff00 broadcast 10.0.0.255"""

IPCONFIG = """Wireless LAN adapter Wi-Fi:
   IPv4 Address. . . . . . . . . . . : 192.168.100.7
   Subnet Mask . . . . . . . . . . . : 255.255.252.0
   Default Gateway . . . . . . . . . : 192.168.100.1"""

PROC_ROUTE = """Iface	Destination	Gateway 	Flags	RefCnt	Use	Metric	Mask		MTU	Window	IRTT
wlan0	00000000	0101A8C0	0003	0	0	600	00000000	0	0	0
wlan0	0001A8C0	00000000	0001	0	0	600	00FFFFFF	0	0	0"""

ROUTE_PRINT = """IPv4 Route Table
Active Routes:
Network Destination        Netmask          Gateway       Interface  Metric
          0.0.0.0          0.0.0.0    192.168.100.1    192.168.100.7     35"""


def test_prefix_parsers():
    assert netinfo.parse_ip_addr(IP_ADDR, "192.168.1.23") == 24
    assert netinfo.parse_ifconfig(IFCONFIG, "10.0.0.42") == 24
    assert netinfo.parse_ipconfig(IPCONFIG, "192.168.100.7") == 22
    assert netinfo.parse_ip_addr(IP_ADDR, "10.9.9.9") is None


def test_gateway_parsers():
    assert netinfo.parse_proc_route(PROC_ROUTE) == "192.168.1.1"
    assert netinfo.parse_route_get("   route to: default\n    gateway: 10.0.0.1\n") == "10.0.0.1"
    assert netinfo.parse_route_print(ROUTE_PRINT) == "192.168.100.1"


def test_build_localnet_and_clamp():
    ln = netinfo.build_localnet("192.168.1.23", 24, "192.168.1.1")
    assert ln.cidr == "192.168.1.0/24" and not ln.clamped_from
    big = netinfo.build_localnet("10.20.30.40", 8)
    assert big.cidr == "10.20.30.0/24" and big.clamped_from == "10.0.0.0/8"
    assert netinfo.build_localnet("192.168.1.5", None).cidr == "192.168.1.0/24"


def test_home_range_only():
    ok = ["192.168.1.0/24", "10.0.0.0/24", "172.16.5.0/24", "100.64.1.0/24"]
    bad = ["8.8.8.0/24", "192.0.2.0/24", "169.254.1.0/24", "127.0.0.0/24", "203.0.113.0/24"]
    for n in ok:
        assert netinfo.is_home_range(ipaddress.IPv4Network(n)), n
    for n in bad:
        assert not netinfo.is_home_range(ipaddress.IPv4Network(n)), n
