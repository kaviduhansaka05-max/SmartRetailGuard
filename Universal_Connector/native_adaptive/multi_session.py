"""Independent camera sessions with bounded exact-config GPU microbatches."""
import copy, json, threading, time, uuid
from pathlib import Path
from lab_run import Replay
from batch_inference import BatchScheduler

class FairLock:
    def __init__(self):
        self.condition=threading.Condition(); self.next=0; self.serving=0
    def __enter__(self):
        with self.condition:
            ticket=self.next;self.next+=1
            self.condition.wait_for(lambda:self.serving==ticket)
    def __exit__(self,*args):
        with self.condition:self.serving+=1;self.condition.notify_all()

class ResidentModels:
    """One completed model bank only; never share a live scheduler or trackers."""
    def __init__(self):self.key=None;self.bank=None
    def take(self,key):
        bank=self.bank if self.key==key else None
        self.key=None;self.bank=None
        return bank
    def keep(self,key,bank):
        self.key=key;self.bank=bank
    def clear(self):
        self.key=None;self.bank=None

class SharedBank:
    def __init__(self,root,roles,rate,hybrid,fp16,factory=None,batch_size=4,hand_accel=False,profile="Reference",resident=None):
        self.args=(root,roles,rate,hybrid,fp16); self.factory=factory
        self.lock=FairLock(); self.bank=None; self.failure=None
        self.batch_size=batch_size;self.hand_accel=hand_accel;self.profile=profile
        self.resident=resident if profile in ("Native Engine","Native Ultra","Native Adaptive") else None
        if resident is not None and self.resident is None:resident.clear()
        self.cache_key=(str(Path(root).resolve()) if root is not None else None,tuple(sorted(roles)),rate,hybrid,fp16,batch_size,hand_accel,profile,factory)
        self.reused=False;self.init_seconds=0.
        if self.resident is not None:self.bank=self.resident.take(self.cache_key)
        if self.bank is not None:
            self.reused=True
            if hasattr(self.bank,'begin_session'):self.bank.begin_session()
        self.scheduler=BatchScheduler(self.run_wave,batch_size, .025 if batch_size>1 else 0)
    def run_wave(self,jobs):
        # Keep original tracker constructors and all GPU inference mutually exclusive.
        # Each packet's rules still run in source order using camera-local state.
        with self.lock:
            caches=[{} for _ in jobs]
            stats=[{} for _ in jobs]
            if len(jobs)>1 and hasattr(self.bank,'prefetch'):
                caches,stats=self.bank.prefetch([(j.logic,j.packet) for j in jobs])
            for j,cache,stat in zip(jobs,caches,stats):
                self.bank.rates={k:j.rate for k in ('core','concealment','cashier')}
                self.bank._prefetched=cache
                try:
                    events,marked,timings=j.logic.analyze(j.packet)
                    # Counts are not durations; replay/report keeps them separately.
                    timings.update(stat)
                    timings['scheduler_wave_size']=len(jobs)
                    j.result=(events,marked,timings)
                except Exception as exc:
                    j.error=exc
                finally:
                    self.bank._prefetched={}
                    self.scheduler.complete(j)
    def acquire(self,root,role,rate,hybrid,fp16):
        with self.lock:
            if self.failure:raise RuntimeError(self.failure)
            if self.bank is None:
                t=time.perf_counter()
                try:
                    if self.factory is None:
                        from lab_models import LabModels
                        self.factory=LabModels
                    self.bank=self.factory(*self.args)
                    if hasattr(self.bank,"hand_accel_enabled"):self.bank.hand_accel_enabled=self.hand_accel
                    if hasattr(self.bank,"study_profile"):self.bank.study_profile=self.profile
                    if hasattr(self.bank,"configure_acceleration"):self.bank.configure_acceleration(self.profile,self.batch_size)
                except Exception as ex:
                    self.failure=str(ex);raise
                finally:self.init_seconds=time.perf_counter()-t
        return BankProxy(self,rate)

class BankProxy:
    def __init__(self,shared,rate):self.shared=shared;self.rate=rate;self.reused=shared.reused;self.paths=shared.bank.paths if hasattr(shared.bank,'paths') else {}
    def new_camera(self,item):
        with self.shared.lock:
            logic=self.shared.bank.new_camera(item)
        return LogicProxy(self.shared,self.rate,logic)

class LogicProxy:
    def __init__(self,shared,rate,logic):self.shared=shared;self.rate=rate;self.logic=logic
    @property
    def metrics(self):return self.logic.metrics
    @property
    def resets(self):return self.logic.resets
    def analyze(self,p):
        return self.shared.scheduler.submit(self.logic,self.rate,p)

def validate_camera(c):
    if not c['name'].strip():raise ValueError('Camera name is required')
    if c['role'] not in ('floor','entrance','cashier'):raise ValueError('Unknown camera role')
    zones=c['zones']; types=[z['type'] for z in zones]
    if c['role']=='cashier' and not all(types.count(t)==1 for t in ('Cashier Zone','Cashier Queue Zone')):
        raise ValueError(c['name']+': mark one cashier work area and one queue area.')
    if c['role']=='entrance' and 'Entrance Zone' not in types:
        raise ValueError(c['name']+': mark an entrance zone and inward arrow.')
    for z in zones:
        if z['type']=='Entrance Zone' and not z.get('inside_point'):
            raise ValueError(c['name']+': complete the entrance arrow.')

def make_item(c,roi):
    item=dict(id=c['id'],role=c['role'],analytics=True,theft=c['role']=='floor',
              roi_rescue=bool(roi and c['role']=='floor'),zones=copy.deepcopy(c['zones']))
    if c['role']=='cashier':
        bytype={z['type']:z for z in c['zones']}
        item['cashier_zones']={k:[*bytype[t]['points'][0],*bytype[t]['points'][2]] for k,t in
            [('cashier','Cashier Zone'),('queue','Cashier Queue Zone')]}
    return item

class Session:
    def __init__(self,cameras,root,folder,rate=3,hybrid=True,fp16=True,roi=True,bank_factory=None,mode='reference',batch_size=4,hand_accel=False,profile="Reference",resident=None):
        if not cameras:raise ValueError('Add videos first.')
        if profile in ("Lite B","Native Ultra","Native Adaptive") and not hybrid:raise ValueError(profile+" requires Hybrid C")
        ids=[c['id'] for c in cameras]; names=[c['name'].strip().casefold() for c in cameras]
        if len(ids)!=len(set(ids)) or len(names)!=len(set(names)):raise ValueError('Each camera needs a unique ID and name.')
        for c in cameras:validate_camera(c)
        self.cameras=copy.deepcopy(cameras); self.folder=Path(folder);self.runs={}
        self.start_time=None;self.start_epoch=None;self.barrier=threading.Barrier(len(cameras),action=self._mark_start)
        self.bank=SharedBank(root,{c['role'] for c in cameras},rate,hybrid,fp16,bank_factory,batch_size,hand_accel,profile,resident)
        for c in self.cameras:
            config=dict(root=str(root),video=c['video'],name=c['name'],camera_id=c['id'],role=c['role'],
                rate=rate,mode=mode,hybrid=hybrid,fp16=fp16,roi_rescue=roi,truth='unknown',truth_start_s=None,zones=c['zones'],max_yolo_batch=batch_size,hand_acceleration_requested=hand_accel or profile in ("Native Fast","Native Engine","Native Ultra","Native Adaptive","Lite A","Lite B"),study_profile=profile)
            self.runs[c['id']]=Replay(config,make_item(c,roi),self.folder/c['id'],self.bank.acquire,self._gate,self.barrier.abort)
    def retain_models(self):
        if self.active():return False
        self.bank.scheduler.close()
        if self.bank.resident is None:return False
        if self.bank.bank is None or self.bank.failure or any(r.error or r.status!="completed" for r in self.runs.values()):
            self.bank.resident.clear();return False
        self.bank.resident.keep(self.bank.cache_key,self.bank.bank)
        return True
    def _mark_start(self):
        self.start_time=time.perf_counter()+.1
        self.start_epoch=time.time()+.1
        for r in self.runs.values():r.config['session_start_epoch']=self.start_epoch
    def _gate(self):
        self.barrier.wait()
        return self.start_time
    def start(self):
        self.folder.mkdir(parents=True,exist_ok=True)
        (self.folder/'cameras.json').write_text(json.dumps(self.cameras,indent=2),encoding='utf-8')
        for r in self.runs.values():r.start()
    def stop(self):
        for r in self.runs.values():r.stop()
        self.barrier.abort()
    def active(self):
        active=any(r.worker and r.worker.is_alive() for r in self.runs.values())
        if not active and self.start_time is not None:self.bank.scheduler.close()
        return active

def staffing(avg):
    if avg is None:return 'No queue data'
    if avg<=2:return '1 cashier manageable'
    if avg<=4:return 'Prepare cashier support'
    if avg<=7:return 'Open another cashier'
    return 'Additional staff support needed'

class Rollup:
    """Sample-based aggregates; camera identities are never merged."""
    def __init__(self,cameras):
        self.names={c['id']:c['name'] for c in cameras}
        self.zones={c['id']:{z['id']:z for z in c['zones']} for c in cameras}
        self.role={c['id']:c['role'] for c in cameras}
        self.data={c['id']:dict(n=0,total=0,peak=0,zone={},q=0,qn=0,entered=None,exited=None) for c in cameras}
    def add(self,cid,row):
        d=self.data[cid];n=row.get('people',0);d['total']+=n;d['n']+=1;d['peak']=max(d['peak'],n)
        for k in ('entered','exited'):
            if row.get(k) is not None:d[k]=row[k]
        counts=json.loads(row.get('zone_counts','{}'))
        for zid,n in counts.items():
            if n is None:continue
            z=d['zone'].setdefault(zid,[0,0,0]);z[0]+=n;z[1]+=1;z[2]=max(z[2],n)
        if self.role[cid]=='cashier' and row.get('queue_people') is not None:
            d['q']+=row['queue_people'];d['qn']+=1;d['queue_now']=row['queue_people']
    def summary(self):
        cameras=[];zones=[];queues=[];entries=[];exits=[]
        for cid,d in self.data.items():
            name=self.names[cid]
            if d['n']:cameras.append(dict(camera=name,mean=d['total']/d['n'],peak=d['peak'],samples=d['n']))
            if d['entered'] is not None:entries.append(d['entered'])
            if d['exited'] is not None:exits.append(d['exited'])
            for zid,(total,n,peak) in d['zone'].items():
                z=self.zones[cid].get(zid,{})
                if n:zones.append(dict(camera=name,zone=z.get('name',zid),type=z.get('type',''),mean=total/n,peak=peak,samples=n))
            if d['qn']:
                mean=d['q']/d['qn'];queues.append(dict(camera=name,mean=mean,current=d.get('queue_now'),recommendation=staffing(mean),samples=d['qn']))
        cameras.sort(key=lambda x:x['mean'],reverse=True);zones.sort(key=lambda x:x['mean'],reverse=True)
        return dict(entered=sum(entries) if entries else None,exited=sum(exits) if exits else None,
            cameras=cameras,zones=zones,queues=queues)
