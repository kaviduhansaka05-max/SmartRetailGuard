"""Live CCTV adapter for the already-tested Native Adaptive model bank.
Only the latest decoded RGB frame is requested; no video decode or cloud inference.
"""
import base64
import http.client
import json
import math
import queue
import sys
import threading
import time
import uuid
from collections import deque

RATE=3
MAX_CAMERAS=5
MAX_STALE=2.0

def log(message):print(message,flush=True)

class HttpError(Exception):
    def __init__(self,status):self.status=status;super().__init__('HTTP '+str(status))

def request(host,token,path,body=None,timeout=5):
    cls=http.client.HTTPConnection if host.startswith('127.0.0.1:') else http.client.HTTPSConnection
    conn=cls(host,timeout=timeout)
    try:
        headers={'Authorization':'Bearer '+token}
        if body is not None:headers['Content-Type']='application/json'
        conn.request('GET' if body is None else 'POST',path,
                     None if body is None else json.dumps(body,allow_nan=False,separators=(',',':')).encode(),headers)
        r=conn.getresponse()
        if not 200<=r.status<300:raise HttpError(r.status)
        raw=r.read(27_000_001)
        if len(raw)>27_000_000:raise ValueError('Response too large')
        return r.status,dict(r.getheaders()),raw
    finally:conn.close()

def grab(port,key,cid,last):
    import numpy as np
    status,h,raw=request('127.0.0.1:'+str(port),key,'/frame/'+cid,timeout=3)
    if status==204:return None
    w,hgt=int(h['X-Width']),int(h['X-Height'])
    stamp=float(h['X-Capture-Monotonic'])
    if not 0<w*hgt<=9_000_000 or len(raw)!=w*hgt*3 or not math.isfinite(stamp):raise ValueError('Invalid frame')
    if stamp<=last or not 0<=time.monotonic()-stamp<=MAX_STALE:return None
    return np.frombuffer(raw,dtype=np.uint8).reshape(hgt,w,3)[:,:,::-1].copy(),stamp

class Outbox:
    def __init__(self,host,token,stop):
        self.host=host;self.token=token;self.stop=stop
        self.alerts=queue.Queue(maxsize=128);self.telemetry=queue.Queue(maxsize=128)
        self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()
    def put(self,path,row):
        q=self.alerts if path=='/ai/incident' else self.telemetry
        try:q.put_nowait((path,row))
        except queue.Full:log('UPLOAD QUEUE FULL: '+path+' not queued (network outage/overload). Check logs and website.')
    def run(self):
        retry=deque();delay=0.5
        while not self.stop.is_set():
            try:
                try:item=self.alerts.get_nowait()
                except queue.Empty:
                    if retry:item=retry.popleft()
                    else:item=self.telemetry.get(timeout=.3)
            except queue.Empty:continue
            path,row=item
            try:
                request(self.host,self.token,path,row,timeout=8)
                delay=.5
                if path=='/ai/incident':log('Alert delivered '+row['camera_id']+' '+row['title']+' receipt delay %.2fs'%(time.time()-row['stamp']))
            except HttpError as e:
                if e.status in (400,401,403,404,409,413):
                    log('Upload rejected '+path+' '+str(e));continue
                if len(retry)<128:retry.append(item)
                else:log('Retry queue full: packet lost')
                self.stop.wait(delay);delay=min(8,delay*2)
            except Exception as e:
                if len(retry)<128:retry.append(item)
                else:log('Retry queue full: packet lost')
                log('Upload retry '+path+' '+type(e).__name__)
                self.stop.wait(delay);delay=min(8,delay*2)

def event_payload(cid,p,module,e,marked,stamp):
    from site_metrics import incident
    import cv2
    alert=incident({'module':module,'event':e})
    if not alert or alert['risk']=='Observation':return None
    body=dict(alert,id=uuid.uuid4().hex,camera_id=cid,stamp=stamp,
              analysis_delay_s=round(max(0,time.monotonic()-p.captured),3))
    evidence=e.get('_person_evidence') or {}
    crop=evidence.get('alert')
    # Never attach another person's crop; fallback is the labelled full scene.
    image=crop['image'] if crop is not None else marked
    if image is not None:
        try:
            h,w=image.shape[:2];scale=min(1,960/max(h,w))
            if scale<1:image=cv2.resize(image,(max(1,round(w*scale)),max(1,round(h*scale))),interpolation=cv2.INTER_AREA)
            ok,b=cv2.imencode('.jpg',image,[cv2.IMWRITE_JPEG_QUALITY,82])
            if ok and len(b)<=1_500_000:
                body['jpeg']=base64.b64encode(b).decode('ascii')
                body['details']=(body['details']+' · '+('Associated person crop at alert sample.' if crop is not None else 'Full scene at alert sample.'))[:1350]
        except Exception as exc:log('Evidence encoding failed '+type(exc).__name__)
    return body

def item_for(cid,cfg):
    from multi_session import make_item,validate_camera
    c=dict(cfg,id=cid)
    validate_camera(c)
    item=make_item(c,True)
    # The website accepts rectangle points in either ordering. Use min/max.
    if c['role']=='cashier':
        for zone in c['zones']:
            k={'Cashier Zone':'cashier','Cashier Queue Zone':'queue'}[zone['type']]
            pts=zone['points'];xs=[p[0] for p in pts];ys=[p[1] for p in pts]
            item['cashier_zones'][k]=[min(xs),min(ys),max(xs),max(ys)]
    return item

class LiveCamera(threading.Thread):
    def __init__(self,cid,cfg,bank,connection,outbox,stop):
        super().__init__(name='AI-'+cid,daemon=True)
        self.cid=cid;self.cfg=cfg;self.bank=bank;self.connection=connection;self.outbox=outbox
        self.stop=stop;self.cancel=threading.Event()
    def run(self):
        from lab_run import Packet
        from site_metrics import Metrics
        cid=self.cid;cfg=self.cfg;outbox=self.outbox
        class LiveMetrics(Metrics):
            def flush(self,ident):
                row=self.pending.pop(ident,None)
                if row:
                    row['packet']['zones']=list(row['packet']['zones'].values())
                    row['stamp']=row['packet'].get('sample_stamp',row['stamp'])
                    outbox.put('/ai/telemetry',row)
        accumulator=LiveMetrics(None)
        item=item_for(cid,cfg)
        try:logic=self.bank.acquire(self.connection['root'],cfg['role'],RATE,True,True).new_camera(item)
        except Exception as e:log('MODEL INIT FAILED '+cid+' '+str(e));return
        log('AI camera ready '+cid+' '+cfg['role'])
        last=0.;begin=time.monotonic();next_due=begin;count=0;window_start=begin;window_count=0;sequence=0
        try:
            while not self.stop.is_set() and not self.cancel.is_set():
                delay=next_due-time.monotonic()
                if delay>0:
                    self.cancel.wait(min(delay,.2));continue
                next_due=time.monotonic()+1/RATE
                try:data=grab(self.connection['port'],self.connection['key'],cid,last)
                except Exception as e:
                    log('Frame bridge unavailable '+cid+' '+type(e).__name__);self.cancel.wait(1);continue
                if data is None:continue
                image,stamp=data;last=stamp;sequence+=1
                p=Packet(image,sequence,max(0.,stamp-begin),stamp)
                try:events,marked,timings=logic.analyze(p)
                except Exception as e:
                    log('Inference failed '+cid+' '+type(e).__name__+': '+str(e));self.cancel.wait(2);continue
                if self.stop.is_set() or self.cancel.is_set():break
                capture_wall=time.time()-(time.monotonic()-stamp)
                for module,e in events:
                    try:
                        body=event_payload(cid,p,module,e,marked,capture_wall)
                        if body:outbox.put('/ai/incident',body)
                    except Exception as exc:log('Incident conversion failed '+type(exc).__name__)
                count+=1;window_count+=1
                now=time.monotonic()
                # Counts use actual observed intervals, not skipped/unseen frames.
                metrics=dict(logic.metrics)
                analytics=dict(metrics.get('analytics',{}))
                if cfg['role']=='cashier':
                    q=metrics.get('cashier',{}).get('diagnostics',{}).get('queue_count')
                    if q is not None:analytics['queue_now']=int(q)
                metrics['analytics']=analytics
                due=max(window_count,math.ceil((now-window_start)*RATE))
                accumulator.sample(cid,item,p,0,events,metrics,'target_met' if window_count>=.85*due else 'reduced',capture_wall)
                if cid in accumulator.pending:
                    packet=accumulator.pending[cid]['packet']
                    packet.update(people_now=int(metrics.get('visible_detections',0)),
                        sample_stamp=capture_wall, analysis_delay_s=round(now-stamp,3),analyzed_samples=window_count,due_samples=due)
                if now-window_start>=5:
                    accumulator.flush(cid)
                    log(f'{cid}: {window_count/(now-window_start):.2f} AI fps, {window_count}/{due} due, delay {now-stamp:.2f}s')
                    window_count=0;window_start=now
        finally:accumulator.close()

def main():
    connection=json.loads(sys.stdin.readline())
    if not 1<=len(connection['ids'])<=MAX_CAMERAS:raise ValueError('Maximum five cameras')
    import cv2
    from playback_runtime import configure_cv
    from multi_session import SharedBank
    configure_cv(cv2)
    stop=threading.Event()
    # Parent exit stops this process even if no camera is configured.
    def watchdog():
        while not stop.wait(2):
            try:request('127.0.0.1:'+str(connection['port']),connection['key'],'/health',timeout=2)
            except Exception:stop.set();return
    threading.Thread(target=watchdog,daemon=True).start()
    # One shared model bank, all role paths available. Exact Native Adaptive settings.
    bank=SharedBank(connection['root'],{'floor','cashier','entrance'},RATE,True,True,
                    batch_size=4,hand_accel=True,profile='Native Adaptive')
    outbox=Outbox(connection['host'],connection['token'],stop)
    cameras={}
    log('Native Adaptive live worker: waiting for website camera roles/regions.')
    while not stop.is_set():
        try:
            _,_,raw=request(connection['host'],connection['token'],'/api/ai/config')
            configured=json.loads(raw)['cameras']
            for cid in connection['ids']:
                cfg=configured.get(cid)
                desired=cfg if cfg and cfg.get('role') in ('entrance','floor','cashier') else None
                old=cameras.get(cid)
                if old and old.cfg!=desired:
                    old.cancel.set()
                    # Do not overlap old and new trackers for one camera.
                    if old.is_alive():continue
                    cameras.pop(cid);old=None
                if desired and old is None:
                    t=LiveCamera(cid,desired,bank,connection,outbox,stop);cameras[cid]=t;t.start()
        except Exception as e:log('Config poll failed '+type(e).__name__+' '+str(e))
        stop.wait(3)
    for t in cameras.values():t.cancel.set()
    log('Native Adaptive worker stopped.')
if __name__=='__main__':main()
