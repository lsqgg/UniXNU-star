#!/usr/bin/env python3
"""Host-side USB-ECM helper for Xiaomi 11 Ultra iOS (192.168.7.1 <-> 192.168.7.2):
- Configures enx02005e77ee01 with 192.168.7.1/24
- Enables IPv4 forwarding + NAT MASQUERADE out eth0
- Runs a minimal RFC 2131 DHCP server offering 192.168.7.2/24, gw 192.168.7.1, DNS 8.8.8.8 / 1.1.1.1
- Captures UDP 5140 kernel console log to the requested file (if given)
"""
import os, select, socket, struct, subprocess, sys, time
from pathlib import Path

HOST_IP = "192.168.7.1"
PHONE_IP = "192.168.7.2"
SUBNET_MASK = "255.255.255.0"
DNS_SERVERS = ["223.5.5.5", "8.8.8.8"]
MAGIC = b"\x63\x82\x53\x63"

def setup_nat(iface: str):
    Path("/proc/sys/net/ipv4/ip_forward").write_text("1\n")
    # Pick default outbound interface
    out_if = "eth0"
    r = subprocess.run(["ip", "route", "show", "default"], capture_output=True, text=True)
    for tok in r.stdout.split():
        pass
    parts = r.stdout.split()
    if "dev" in parts:
        out_if = parts[parts.index("dev") + 1]
    for rule in (
        ["-t", "nat", "-C", "POSTROUTING", "-s", "192.168.7.0/24", "-o", out_if, "-j", "MASQUERADE"],
        ["-C", "FORWARD", "-i", iface, "-o", out_if, "-j", "ACCEPT"],
        ["-C", "FORWARD", "-i", out_if, "-o", iface, "-m", "state", "--state", "RELATED,ESTABLISHED", "-j", "ACCEPT"],
    ):
        if subprocess.run(["iptables"] + rule, stderr=subprocess.DEVNULL).returncode != 0:
            add = [x if x != "-C" else "-A" for x in rule]
            subprocess.check_call(["iptables"] + add)
    print(f"[host] NAT ready: {iface} ({HOST_IP}/24) <-> {out_if}", flush=True)

def find_iface():
    r = subprocess.run(["ip", "-o", "link"], capture_output=True, text=True)
    for line in r.stdout.splitlines():
        if "02:00:5e:77:ee:01" in line:
            name = line.split(": ")[1].split("@")[0]
            if name != "usb0":
                return name
    return None

def parse_dhcp_options(data: bytes):
    opts = {}
    i = 0
    while i < len(data):
        code = data[i]
        i += 1
        if code == 0:
            continue
        if code == 255:
            break
        if i >= len(data):
            break
        ln = data[i]
        i += 1
        opts[code] = data[i:i + ln]
        i += ln
    return opts

def build_dhcp_reply(req: bytes, msg_type: int):
    xid = req[4:8]
    flags = req[10:12]
    chaddr = req[28:44]
    pkt = bytearray(236)
    pkt[0] = 2  # BOOTREPLY
    pkt[1] = 1  # Ethernet
    pkt[2] = 6  # hlen
    pkt[4:8] = xid
    pkt[10:12] = flags
    pkt[16:20] = socket.inet_aton(PHONE_IP)
    pkt[20:24] = socket.inet_aton(HOST_IP)
    pkt[28:44] = chaddr
    pkt.extend(MAGIC)
    pkt.extend(bytes([53, 1, msg_type]))  # OFFER=2, ACK=5
    pkt.extend(bytes([54, 4]) + socket.inet_aton(HOST_IP))
    pkt.extend(bytes([51, 4]) + struct.pack("!I", 86400))
    pkt.extend(bytes([1, 4]) + socket.inet_aton(SUBNET_MASK))
    pkt.extend(bytes([3, 4]) + socket.inet_aton(HOST_IP))
    pkt.extend(bytes([6, 4 * len(DNS_SERVERS)]) + b"".join(socket.inet_aton(d) for d in DNS_SERVERS))
    pkt.append(255)
    if len(pkt) < 300:
        pkt.extend(b"\x00" * (300 - len(pkt)))
    return bytes(pkt)

def main():
    once = "--once" in sys.argv[1:]
    args = [a for a in sys.argv[1:] if a != "--once"]
    log_path = Path(args[0]) if len(args) > 0 and args[0] != "-" else None
    duration = int(args[1]) if len(args) > 1 else (15 if once else 165)
    if log_path and log_path.exists():
        print(f"Refusing to overwrite {log_path}", file=sys.stderr)
        sys.exit(1)

    subprocess.run(["modprobe", "cdc_ether"], stderr=subprocess.DEVNULL)

    if once:
        deadline = time.monotonic() + duration
        while time.monotonic() < deadline:
            iface = find_iface()
            if iface:
                r1 = subprocess.run(["ip", "addr", "replace", f"{HOST_IP}/24", "dev", iface], stderr=subprocess.DEVNULL)
                r2 = subprocess.run(["ip", "link", "set", iface, "up"], stderr=subprocess.DEVNULL)
                if r1.returncode == 0 and r2.returncode == 0:
                    setup_nat(iface)
                    subprocess.run(["ping", "-c", "1", "-W", "2", PHONE_IP], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return
            time.sleep(0.25)
        print("[host] USB-ECM interface (02:00:5e:77:ee:01) not found before timeout", file=sys.stderr)
        sys.exit(1)

    log_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    log_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    log_sock.bind(("0.0.0.0", 5140))

    dhcp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    dhcp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    dhcp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    dhcp_sock.bind(("0.0.0.0", 67))

    iface = None
    nat_done = False
    log_f = log_path.open("xb") if log_path else None
    total_log = 0
    dhcp_count = 0
    deadline = time.monotonic() + duration

    print(f"[host] Listening UDP 5140 (log) + UDP 67 (DHCP) for {duration}s...", flush=True)
    try:
        while time.monotonic() < deadline:
            if not nat_done:
                iface = find_iface()
                if iface:
                    r1 = subprocess.run(["ip", "addr", "replace", f"{HOST_IP}/24", "dev", iface], stderr=subprocess.DEVNULL)
                    r2 = subprocess.run(["ip", "link", "set", iface, "up"], stderr=subprocess.DEVNULL)
                    if r1.returncode == 0 and r2.returncode == 0:
                        try:
                            dhcp_sock.setsockopt(socket.SOL_SOCKET, 25, iface.encode() + b"\x00")
                        except OSError:
                            pass
                        setup_nat(iface)
                        subprocess.Popen(["ping", "-c", "1", "-W", "1", PHONE_IP], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        nat_done = True

            rlist, _, _ = select.select([log_sock, dhcp_sock], [], [], 0.2)
            for s in rlist:
                if s is log_sock:
                    data, addr = log_sock.recvfrom(65535)
                    if addr[0] == PHONE_IP and log_f:
                        log_f.write(data)
                        log_f.flush()
                        total_log += len(data)
                elif s is dhcp_sock:
                    req, addr = dhcp_sock.recvfrom(4096)
                    if len(req) < 240 or req[0] != 1 or req[236:240] != MAGIC:
                        continue
                    opts = parse_dhcp_options(req[240:])
                    mtype = opts.get(53, b"\x00")[0]
                    mac = ":".join(f"{b:02x}" for b in req[28:34])
                    if mtype == 1:  # DISCOVER
                        rep = build_dhcp_reply(req, 2)
                        dhcp_sock.sendto(rep, ("255.255.255.255", 68))
                        dhcp_count += 1
                        print(f"[dhcp] DISCOVER from {mac} -> OFFER {PHONE_IP}", flush=True)
                    elif mtype == 3:  # REQUEST
                        rep = build_dhcp_reply(req, 5)
                        dhcp_sock.sendto(rep, ("255.255.255.255", 68))
                        dhcp_count += 1
                        print(f"[dhcp] REQUEST from {mac} -> ACK {PHONE_IP} (gw {HOST_IP}, dns {DNS_SERVERS})", flush=True)
    finally:
        if log_f:
            log_f.close()
        print(f"[host] Done: saved {total_log} log bytes, handled {dhcp_count} DHCP msgs", flush=True)

if __name__ == "__main__":
    main()
