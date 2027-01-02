"""Preserve the uploaded application's authenticated ingest and WebRTC API."""
import base64
import http.client
import io
import json
import re
import socket
import ssl
import threading
import time
from urllib.parse import urlsplit
from rtc_connector import relay

MAX_BATCH=16
MAX_BODY=5_500_000
HOSTED_SNAPSHOT_INTERVAL=5.0 # zone setup and authorized snapshots only
LOCAL_PREVIEW_INTERVAL=.25 # preserve standalone legacy analysis
class HttpStatus(Exception):
    def __init__(self,status):
        self.status=status
        super().__init__(f'HTTP {status}')

def website_host(raw):
    raw=raw.strip().rstrip('/')
    if raw in ('127.0.0.1:8766','http://127.0.0.1:8766'):return '127.0.0.1:8766'
    p=urlsplit(raw if '://' in raw else 'https://'+raw)
    if p.scheme!='https' or not p.hostname or p.username or p.password or p.path not in ('','/') or p.query or p.fragment or not re.fullmatch(r'[A-Za-z0-9.-]+',p.hostname):
        raise ValueError('Enter your trusted HTTPS website hostname (no path).')
    if p.port not in (None,443):raise ValueError('Use the HTTPS website on port 443.')
    return p.hostname

def post(host,token,path,data):
    body=json.dumps(data,separators=(',',':')).encode()
    conn=(http.client.HTTPConnection if host=='127.0.0.1:8766' else http.client.HTTPSConnection)(host,timeout=8)
    try:
        conn.request('POST',path,body,{'Content-Type':'application/json','Authorization':'Bearer '+token})
        r=conn.getresponse()
        r.read(65536)
        if not 200<=r.status<300:raise HttpStatus(r.status)
        if r.status != 204 and 'text/html' in (r.getheader('Content-Type') or '').lower():
            raise RuntimeError('Website returned HTML instead of the camera API response.')
    finally:conn.close()

def batches(frames):
    # Server caps both 16 frames/request and 6 MB body.
    out={};size=20
    for ident, enc in frames.items():
        est=len(ident)+len(enc)+8
        if out and (len(out)>=MAX_BATCH or size+est>MAX_BODY):
            yield out;out={};size=20
        out[ident]=enc;size+=est
    if out:yield out

def encode(image):
    img=image.copy().convert('RGB')
    img.thumbnail((1280,720))
    f=io.BytesIO();img.save(f,'JPEG',quality=78)
    return base64.b64encode(f.getvalue()).decode('ascii')

class Share:
    def __init__(self,host,token,sources,report,post_fn=post,relay_fn=relay,ai=False,ai_report=None,ai_debug=False):
        self.host=website_host(host);self.token=token;self.sources=dict(sources)
        self.report=report;self.post=post_fn;self.relay=relay_fn;self.ai=ai;self.ai_debug=bool(ai and ai_debug);self.edge=None;self.ai_report=ai_report or report
        if not 1<=len(self.sources)<=5:raise ValueError("Select one to five enabled cameras.")
        self.stop=threading.Event();self.thread=None;self.rtc=[];self.failure=None
    def start(self):
        self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()
    def start_rtc(self):
        ids=list(self.sources)
        for k in range(0,len(ids),MAX_BATCH):
            group={i:self.sources[i].buffer for i in ids[k:k+MAX_BATCH]}
            t=threading.Thread(target=self.relay,args=(self.host,self.token,group,self.stop,self.report),daemon=True)
            t.start();self.rtc.append(t)
    def run(self):
        registered=False;started_rtc=False;last={};delay=1;stage="registration"
        last_rtc_restart=0
        interval=LOCAL_PREVIEW_INTERVAL if self.host=='127.0.0.1:8766' and not self.ai else HOSTED_SNAPSHOT_INTERVAL
        for s in self.sources.values():s.sent=0;s.relay_status='Registering'
        try:
            while not self.stop.is_set():
                tick=time.monotonic()
                try:
                    if not registered:
                        stage='registration'
                        self.report(f"Registering {len(self.sources)} selected cameras…")
                        self.post(self.host,self.token,'/api/live-cameras',{'cameras':[{'camera_id':i,'display_name':c.name} for i,c in self.sources.items()]})
                        for c in self.sources.values():c.relay_status='Registered'
                        registered=True
                        if not started_rtc:
                            self.start_rtc();started_rtc=True;last_rtc_restart=tick
                            if self.ai:
                                from edge_bridge import EdgeBridge
                                self.edge=EdgeBridge(self.sources,self.host,self.token,self.ai_report,self.stop,debug=self.ai_debug)
                                self.edge.start()
                        self.report('Website authenticated. WebRTC live video starting; zone snapshots every few seconds.')
                    # An unexpected relay exit must not leave registered cameras
                    # indefinitely without heartbeats. Never restart over a live relay.
                    if started_rtc and not any(t.is_alive() for t in self.rtc) and tick-last_rtc_restart>10:
                        last_rtc_restart=tick
                        self.rtc=[]
                        self.report('Restarting interrupted live transport…')
                        self.start_rtc()
                    stage='zone snapshot upload'
                    frames={};stamps={}
                    for ident,c in self.sources.items():
                        im,stamp=c.buffer.read()
                        if im is None or tick-stamp>3:
                            c.relay_status='Waiting for live video';continue
                        if last.get(ident)==stamp:continue
                        frames[ident]=encode(im);stamps[ident]=stamp
                    for batch in batches(frames):
                        if self.stop.is_set():return
                        stage="zone snapshot upload"
                        self.post(self.host,self.token,'/api/ingest-batch',{'frames':batch})
                        for ident in batch:
                            last[ident]=stamps[ident]
                            self.sources[ident].sent+=1;self.sources[ident].relay_status='Snapshot ready'
                    delay=1
                    self.stop.wait(max(.02,interval-(time.monotonic()-tick)))
                except HttpStatus as e:
                    if registered and stage=="zone snapshot upload" and e.status not in (401,403):
                        self.report(f"Zone snapshot upload HTTP {e.status}; live video remains independent.")
                        self.stop.wait(delay);delay=min(20,delay*2)
                        continue
                    error=f'HTTP {e.status} during {stage}'
                    if e.status in (401,403):
                        self.failure=error+' â€” device token rejected. Check the correct store token.'
                    elif e.status in (400,404,405,409,413):
                        self.failure=error+' â€” server rejected the camera ID, endpoint or payload.'
                    elif 300<=e.status<400:
                        self.failure=error+' â€” unexpected redirect. Check the website hostname.'
                    if self.failure:
                        for c in self.sources.values():c.relay_status=error
                        self.report(self.failure)
                        return
                    registered=False
                    for c in self.sources.values():c.relay_status=error+' Â· retrying'
                    self.report(error+' Â· retrying automatically.')
                    self.stop.wait(delay);delay=min(20,delay*2)
                except Exception as e:
                    if registered and stage=="zone snapshot upload" and not isinstance(e,ssl.SSLCertVerificationError):
                        self.report(f"Zone snapshot upload interrupted ({type(e).__name__}); live video remains independent.")
                        self.stop.wait(delay);delay=min(20,delay*2)
                        continue
                    if isinstance(e,ssl.SSLCertVerificationError):
                        self.failure='TLS certificate verification failed. Check Windows date/time and website certificate.'
                        for c in self.sources.values():c.relay_status='TLS verification failed'
                        self.report(self.failure)
                        return
                    if isinstance(e,RuntimeError) and str(e)=='Website returned HTML instead of the camera API response.':
                        self.failure=str(e)
                        for c in self.sources.values():c.relay_status='Unexpected website response'
                        self.report(self.failure)
                        return
                    registered=False
                    reason='DNS lookup failed' if isinstance(e,socket.gaierror) else 'Connection timed out' if isinstance(e,TimeoutError) else type(e).__name__
                    for c in self.sources.values():c.relay_status=reason+' Â· retrying'
                    self.report(f'{reason} during {stage} Â· retrying automatically.')
                    self.stop.wait(delay);delay=min(20,delay*2)
        finally:
            self.stop.set()
            self.token='' # release held token reference after sender finishes

