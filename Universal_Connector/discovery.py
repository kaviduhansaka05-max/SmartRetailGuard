"""Owner-initiated discovery on one selected, directly connected private subnet.
No passwords, HTTP login, port forwarding or camera settings are involved.
"""
import concurrent.futures as cf
import ipaddress
import socket
import time
import uuid
import re
from dataclasses import dataclass
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

PORTS = {554:'RTSP', 8554:'Alternate RTSP', 10554:'Alternate RTSP',
         80:'HTTP / possible ONVIF', 443:'HTTPS / possible ONVIF',
         8080:'Alternate HTTP', 8000:'Possible Hikvision client',
         8899:'Possible ONVIF', 85:'Alternate web', 9000:'Possible native DVR client',
         18004:'Possible legacy mobile service', 34567:'Possible DVR-IP',
         37777:'Possible Dahua client', 5000:'Custom service'}
RTSP_PORTS={554,8554,10554}

def local_ip(value):
    ip=ipaddress.IPv4Address(value.strip())
    # Strictly private LAN, link local or loopback (for explicit test only).
    if not any(ip in ipaddress.IPv4Network(n) for n in
               ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16','169.254.0.0/16','127.0.0.0/8')):
        raise ValueError('Enter a private local IPv4 address, not an internet address.')
    if ip.is_unspecified or ip.is_multicast: raise ValueError('Invalid address')
    return str(ip)

@dataclass(frozen=True)
class Adapter:
    name: str
    ip: str
    network: str
    restricted: bool = False
    def label(self):
        return f'{self.name} • {self.network}' + (' (local /24)' if self.restricted else '')

def adapters():
    import psutil
    result=[]
    stats=psutil.net_if_stats()
    for name, addrs in psutil.net_if_addrs().items():
        if name in stats and not stats[name].isup: continue
        for a in addrs:
            if a.family!=socket.AF_INET or not a.netmask:continue
            try:
                ip=local_ip(a.address)
                if ip.startswith('127.'):continue
                net=ipaddress.IPv4Interface(f'{ip}/{a.netmask}').network
                limited=net.prefixlen<24
                if limited: net=ipaddress.IPv4Interface(f'{ip}/24').network
                # Verify entire scan range stays private.
                local_ip(str(net.network_address));local_ip(str(net.broadcast_address))
                result.append(Adapter(name,ip,str(net),limited))
            except ValueError: continue
    return result

def tcp_open(host, port, timeout=.3):
    try:
        with socket.create_connection((host,port),timeout=timeout):return True
    except OSError:return False

def rtsp_signature(host,port):
    """OPTIONS without credentials, only on a user selected device."""
    try:
        with socket.create_connection((host,port),timeout=1.25) as s:
            s.settimeout(1.25)
            s.sendall(f'OPTIONS rtsp://{host}:{port}/ RTSP/1.0\r\nCSeq: 1\r\nUser-Agent: SmartRetailGuard\r\n\r\n'.encode())
            return s.recv(256).startswith(b'RTSP/')
    except OSError:return False

def ws_discover(adapter, stop, seconds=2.5):
    probe=f'''<?xml version="1.0" encoding="UTF-8"?>
<e:Envelope xmlns:e="http://www.w3.org/2003/05/soap-envelope"
 xmlns:w="http://schemas.xmlsoap.org/ws/2004/08/addressing"
 xmlns:d="http://schemas.xmlsoap.org/ws/2005/04/discovery"
 xmlns:n="http://www.onvif.org/ver10/network/wsdl">
 <e:Header><w:MessageID>urn:uuid:{uuid.uuid4()}</w:MessageID>
 <w:To>urn:schemas-xmlsoap-org:ws:2005:04:discovery</w:To>
 <w:Action>http://schemas.xmlsoap.org/ws/2005/04/discovery/Probe</w:Action></e:Header>
 <e:Body><d:Probe><d:Types>n:NetworkVideoTransmitter</d:Types></d:Probe></e:Body>
</e:Envelope>'''.encode()
    result={}
    net=ipaddress.IPv4Network(adapter.network)
    try:
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM,socket.IPPROTO_UDP) as s:
            s.bind((adapter.ip,0))
            s.setsockopt(socket.IPPROTO_IP,socket.IP_MULTICAST_IF,socket.inet_aton(adapter.ip))
            s.setsockopt(socket.IPPROTO_IP,socket.IP_MULTICAST_TTL,1)
            s.settimeout(.25)
            s.sendto(probe,('239.255.255.250',3702))
            end=time.monotonic()+seconds
            while not stop.is_set() and time.monotonic()<end:
                try:data,source=s.recvfrom(32768)
                except socket.timeout:continue
                host=source[0]
                if ipaddress.IPv4Address(host) not in net or host==adapter.ip:continue
                if b'<!DOCTYPE' in data.upper() or b'<!ENTITY' in data.upper():continue
                try:root=ET.fromstring(data)
                except ET.ParseError:continue
                for el in root.iter():
                    if el.tag.rsplit('}',1)[-1]=='XAddrs':
                        for url in (el.text or '').split():
                            try:
                                p=urlsplit(url)
                                if p.hostname==host and p.scheme in ('http','https') and not p.username and not p.password:
                                    result.setdefault(host,set()).add(url)
                            except ValueError:pass
    except OSError:pass
    return result

def discover(adapter, stop, progress=lambda *_:None, extras=()):
    net=ipaddress.IPv4Network(adapter.network)
    if net.num_addresses>256:raise ValueError('Scan one /24 or smaller subnet.')
    # More focused discovery: initial TCP connections to common CCTV ports;
    # generic HTTP-only devices do appear, clearly labeled as candidates.
    ws=ws_discover(adapter,stop)
    ports=sorted(set(PORTS)|set(extras))
    # A bounded number of short TCP connects, never attempts authentication.
    hosts=[str(ip) for ip in net.hosts() if str(ip)!=adapter.ip]
    def one(host):
        found=[]
        for p in ports:
            if stop.is_set():break
            if tcp_open(host,p,.16):found.append(p)
        return host,found
    rows={}
    with cf.ThreadPoolExecutor(max_workers=32) as pool:
        futures=[pool.submit(one,h) for h in hosts]
        for count,f in enumerate(cf.as_completed(futures),1):
            host,found=f.result()
            if found or host in ws:rows[host]={'ports':found,'onvif':sorted(ws.get(host,[]))}
            progress(count,len(hosts))
    return dict(sorted(rows.items(),key=lambda x:ipaddress.IPv4Address(x[0])))

def inspect_ports(host, stop, extras=(), advertised=()):
    host=local_ip(host)
    ports=set(PORTS)|set(extras)
    for uri in advertised:
        p=urlsplit(uri)
        if p.hostname==host:ports.add(p.port or (443 if p.scheme=='https' else 80))
    result={}
    for port in sorted(ports):
        if stop.is_set():break
        if tcp_open(host,port,.35):
            protocol='RTSP verified' if rtsp_signature(host,port) else PORTS.get(port,'Open TCP')
            result[port]=protocol
    return result
