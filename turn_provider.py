"""Optional Cloudflare Realtime TURN credentials; no external dependency.
Only authenticated signaling handlers call this module. API secrets are server-only.
"""
import json
import os
import re
import threading
import time
import urllib.request
from collections import OrderedDict

TTL=43200 # 12h viewing credential; refresh cache well before expiration
CACHE_SECONDS=3600
RETRY_SECONDS=30
class ManagedTurn:
    def __init__(self, opener=None):
        self.opener=opener or urllib.request.urlopen
        self.lock=threading.Lock()
        self.cache=OrderedDict()
        self.retry_until=0
    def get(self, store_id):
        key=os.getenv('CF_TURN_KEY_ID','').strip()
        secret=os.getenv('CF_TURN_KEY_TOKEN','').strip()
        if not key and not secret:
            return [],'not-configured'
        if not key or not secret or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}',key):
            return [],'invalid-configuration'
        allowed={v.strip() for v in os.getenv('CF_TURN_ALLOWED_STORE_IDS','').split(',') if v.strip()}
        if str(store_id) not in allowed:
            return [],'store-not-enabled'
        # Account credentials are never returned to clients: only temporary ICE credentials.
        ident=(key,store_id)
        with self.lock:
            now=time.monotonic()
            current=self.cache.get(ident)
            if current and now < current[0]:
                self.cache.move_to_end(ident)
                return current[2],'ready'
            if now < self.retry_until:
                return (current[2],'ready-cached') if current and now<current[1] else ([], 'provider-unavailable')
            try:
                start=now
                url='https://rtc.live.cloudflare.com/v1/turn/keys/'+key+'/credentials/generate-ice-servers'
                request=urllib.request.Request(url,data=json.dumps({'ttl':TTL}).encode(),
                    headers={'Authorization':'Bearer '+secret,'Content-Type':'application/json','User-Agent':'SmartRetailGuard/1.0'},method='POST')
                with self.opener(request,timeout=4) as response:
                    raw=json.loads(response.read(65536))
                servers=[]
                for entry in raw.get('iceServers',[]):
                    urls=entry.get('urls',[])
                    if isinstance(urls,str):urls=[urls]
                    allowed=[u for u in urls if isinstance(u,str) and u.startswith(('turn:','turns:')) and ':53?' not in u and not u.endswith(':53')]
                    if allowed and isinstance(entry.get('username'),str) and isinstance(entry.get('credential'),str) and entry['username'] and entry['credential']:
                        # Keep UDP paths and TLS 443; never supply API key/token to remote viewer.
                        servers.append(dict(urls=allowed,username=entry['username'],credential=entry['credential']))
                if not servers:raise ValueError('No TURN credentials returned')
                self.cache[ident]=(start+CACHE_SECONDS,start+TTL-120,servers)
                self.cache.move_to_end(ident)
                while len(self.cache)>256:self.cache.popitem(last=False)
                self.retry_until=0
                return servers,'ready'
            except Exception:
                self.retry_until=time.monotonic()+RETRY_SECONDS
                if current and time.monotonic()<current[1]:return current[2],'ready-cached'
                return [],'provider-unavailable'

def connector_ice(servers):
    """aiortc supports one TURN allocation server, browser supports multiple.
    Default to UDP; administrators may explicitly use TLS443 on the shop PC."""
    mode=os.getenv('SRG_TURN_CONNECTOR_TRANSPORT','udp').lower()
    result=[]
    for server in servers:
        urls=server['urls']
        if isinstance(urls,str):urls=[urls]
        if 'username' not in server:
            result.append(dict(server));continue
        order=sorted(dict.fromkeys(urls),key=lambda u: 0 if (u.startswith('turns:') and ':443' in u if mode=='tls' else u.startswith('turn:') and 'transport=udp' in u) else 1)
        result.append(dict(server,urls=order))
    return result
