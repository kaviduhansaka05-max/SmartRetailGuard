"""Live CCTV adapter for the already-tested Native Adaptive model bank.
Only the latest decoded RGB frame is requested; no video decode or cloud inference.
"""
import base64
import os
from pathlib import Path
from live_ai_diagnostics import LocalView, Window
import http.client
import json
import math
import logging
import warnings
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
    """Alert traffic and analytics traffic never block one another."""
    def __init__(self,host,token,stop,view=None,send=request):
        self.host=host;self.token=token;self.stop=stop;self.view=view;self.send=send
        self.alerts=queue.Queue(maxsize=128);self.telemetry=queue.Queue(maxsize=128)
        self.threads=[threading.Thread(target=self.run,args=(q,),daemon=True) for q in (self.alerts,self.telemetry)]
        for t in self.threads:t.start()
    def put(self,path,row):
        is_alert=path=='/ai/incident'
        q=self.alerts if is_alert else self.telemetry
        try:q.put_nowait((path,row))
        except queue.Full:
            log('UPLOAD QUEUE FULL: '+path+' not queued (network outage/overload).')
            if is_alert and self.view:self.view.delivery(row['camera_id'],'Alert queue full; not sent')
            return False
        if is_alert:
            log('Alert queued '+row['camera_id']+' '+row['title'])
            if self.view:self.view.delivery(row['camera_id'],'Queued: '+row['title'])
        return True
    def run(self,q):
        while not self.stop.is_set():
            try:path,row=q.get(timeout=.3)
            except queue.Empty:continue
            alert=path=='/ai/incident';delay=.5;completed=False
            while not self.stop.is_set():
                try:
                    _,_,raw=self.send(self.host,self.token,path,row,timeout=8)
                    if alert:
                        receipt=json.loads(raw)
                        if receipt.get('added') not in (0,1) or not receipt.get('event_id'):
                            raise ValueError('Invalid incident receipt')
                        log('Alert delivered '+row['camera_id']+' '+row['title']+' receipt delay %.2fs'%(time.time()-row['stamp']))
                        if self.view:self.view.delivery(row['camera_id'],'Delivered: '+row['title'])
                    completed=True
                    break
                except HttpError as e:
                    if e.status in (400,401,403,404,409,413):
                        log('Upload rejected '+path+' '+str(e)+' camera '+row['camera_id'])
                        if alert and self.view:self.view.delivery(row['camera_id'],'Rejected: '+str(e))
                        completed=True
                        break
                    log('Upload retry '+path+' '+str(e))
                except Exception as e:log('Upload retry '+path+' '+type(e).__name__)
                if alert and self.view:self.view.delivery(row['camera_id'],'Retrying: '+row['title'])
                self.stop.wait(delay);delay=min(8,delay*2)
            if self.stop.is_set() and alert and not completed:log('Alert upload interrupted by stop '+row['camera_id'])

def event_payload(cid,p,module,e,marked,stamp):
    from site_metrics import incident
    import cv2
    alert=incident({'module':module,'event':e})
    if not alert or alert['risk']=='Observation':return None
    body=dict(alert,id=uuid.uuid4().hex,camera_id=cid,stamp=stamp,
              analysis_delay_s=round(max(0,time.monotonic()-p.captured),3))
    evidence=e.get('_person_evidence') or {}
    crop=evidence.get('alert') if isinstance(evidence,dict) else None
    crop=crop if isinstance(crop,dict) and crop.get('image') is not None else None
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
    item['live']=True
    item['diagnostic_overlay']=os.getenv('SRG_AI_DEBUG')=='1'
    # The website accepts rectangle points in either ordering. Use min/max.
    if c['role']=='cashier':
        for zone in c['zones']:
            k={'Cashier Zone':'cashier','Cashier Queue Zone':'queue'}[zone['type']]
            pts=zone['points'];xs=[p[0] for p in pts];ys=[p[1] for p in pts]
            item['cashier_zones'][k]=[min(xs),min(ys),max(xs),max(ys)]
    return item

class LiveCamera(threading.Thread):
    def __init__(self,cid,cfg,bank,connection,outbox,stop,view=None):
        super().__init__(name='AI-'+cid,daemon=True)
        self.cid=cid;self.cfg=cfg;self.bank=bank;self.connection=connection;self.outbox=outbox
        self.stop=stop;self.cancel=threading.Event();self.view=view
    def run(self):
        try:self.process()
        except Exception as e:
            log('AI CAMERA WORKER FAILED '+self.cid+' '+type(e).__name__+': '+str(e))
            if self.view:self.view.status(self.cid,self.cfg['name'],self.cfg['role'],'Worker failed; retrying')
    def process(self):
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
        except Exception as e:
            log('MODEL INIT FAILED '+cid+' '+str(e))
            if self.view:self.view.status(cid,cfg['name'],cfg['role'],'Model initialization failed')
            return
        log('AI camera ready '+cid+' '+cfg['role']+' '+cfg['name'])
        if self.view:self.view.status(cid,cfg['name'],cfg['role'],'Waiting for first analyzed frame')
        window=Window();last_summary={};last_report=0.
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
                queued=0
                for module,e in events:
                    try:
                        body=event_payload(cid,p,module,e,marked,capture_wall)
                        if body:
                            log('AI event generated '+cid+' '+body['title'])
                            if outbox.put('/ai/incident',body):queued+=1
                    except Exception as exc:log('Incident conversion failed '+type(exc).__name__)
                count+=1;window_count+=1
                now=time.monotonic()
                # Counts use actual observed intervals, not skipped/unseen frames.
                metrics=dict(logic.metrics)
                window.sample(image,metrics,events,queued)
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
                    last_summary=window.summary()
                    last_summary.update(fps=round(window_count/(now-window_start),2),delay=round(now-stamp,2),due=due)
                    if os.getenv('SRG_AI_DEBUG')=='1' or now-last_report>=30 or last_summary['queued']:
                        log('AI DIAGNOSTIC '+cid+' '+cfg['name']+' '+json.dumps(last_summary,separators=(',',':')))
                        last_report=now
                    window=Window()
                    window_count=0;window_start=now
                if self.view:self.view.sample(cid,cfg['name'],cfg['role'],marked,metrics,last_summary)
        finally:accumulator.close()

def restart_due(retries,cid,now,delay=15):
    if cid not in retries:
        retries[cid]=now+delay
        log('AI camera worker stopped '+cid+'; retry in '+str(delay)+'s')
    if now<retries[cid]:return False
    retries.pop(cid,None)
    return True

def main():
    connection=json.loads(sys.stdin.readline())
    if not 1<=len(connection['ids'])<=MAX_CAMERAS:raise ValueError('Maximum five cameras')
    import cv2
    from playback_runtime import configure_cv
    from multi_session import SharedBank
    configure_cv(cv2)
    class DeprecationNoise(logging.Filter):
        def filter(self,record):
            return "'half' is deprecated and will be removed in the future" not in record.getMessage()
    logger=logging.getLogger('ultralytics')
    logger.addFilter(DeprecationNoise())
    for handler in logger.handlers:handler.addFilter(DeprecationNoise())
    warnings.filterwarnings('once',message=r".*'half' is deprecated.*")
    log('Live AI diagnostics v1; original model thresholds and weights retained.')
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
    view=LocalView(Path(__file__).resolve().parent.parent/'diagnostics',os.getenv('SRG_AI_DEBUG')=='1')
    outbox=Outbox(connection['host'],connection['token'],stop,view)
    cameras={};retry_after={}
    def update_view():
        while not stop.wait(1):view.render()
    threading.Thread(target=update_view,daemon=True).start()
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
                    cameras.pop(cid);retry_after.pop(cid,None);old=None
                if not desired:
                    view.status(cid,(cfg or {}).get('name',cid),'off','AI off / not assigned')
                    retry_after.pop(cid,None)
                if old and desired and not old.is_alive():
                    # Old code retained dead threads permanently when their configuration was unchanged.
                    if not restart_due(retry_after,cid,time.monotonic()):continue
                    cameras.pop(cid,None);old=None
                if desired and old is None:
                    view.status(cid,desired['name'],desired['role'],'Initializing')
                    t=LiveCamera(cid,desired,bank,connection,outbox,stop,view);cameras[cid]=t;t.start()
        except Exception as e:log('Config poll failed '+type(e).__name__+' '+str(e))
        stop.wait(3)
    for t in cameras.values():t.cancel.set()
    for t in cameras.values():t.join(timeout=2)
    view.close()
    log('Native Adaptive worker stopped.')
if __name__=='__main__':main()
