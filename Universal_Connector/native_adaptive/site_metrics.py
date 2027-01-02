"""Accumulate only observed intervals, preserve crossing events across tracker resets."""
from collections import defaultdict
from datetime import datetime
import json
import math
import time
import uuid

LABELS={
 'SAM5_REPEATED_BENDING':'Repeated bending or squatting',
 'SAM10_HOLDING_LOOKING_AWAY':'Holding a product while looking away',
 'SAM4_HEAD_SHOULDER_CHANGES':'Repeated head or shoulder turns',
 'SAM3_REPEATED_PATROLLING':'Repeated movement around the same area'}
WEIGHTS={k:w for k,w in zip(LABELS,(3,2,2,2))}
CASH={
 'COUNTER_TO_HIP_REVIEW':('Possible counter-to-pocket movement','Urgent'),
 'DRAWER_OPEN_NO_CUSTOMER':('Drawer open; no customer visible','Review'),
 'CASH_NO_VISIBLE_HANDOVER':('Cash visible without expected handover','High')}

def behavior_alerts(events, state):
    # Original engine emits activations with type/module/sbs_after_event, not labels.
    # One alert per increased risk band, using the latest score per tracked person.
    pending={}
    for e in events:
        if e.get('type')!='BEHAVIOUR_DETECTED' or e.get('module') not in LABELS:continue
        pid=e['person_id']; prev=state.setdefault(pid,{'seen':set(),'band':0})
        prev['seen'].add(e['module'])
        pending[pid]=int(e.get('sbs_after_event',0))
    out=[]
    for pid,score in pending.items():
        if score<5:continue
        band=3 if score>=9 else 2 if score>=7 else 1
        entry=state[pid]
        if band<=entry['band']:continue
        entry['band']=band
        cues=' · '.join(f'{LABELS[k]} (+{WEIGHTS[k]})' for k in LABELS if k in entry['seen'])
        out.append({'title':'Suspicious behaviour detected','risk':('Review','High','Urgent')[band-1],
                    'details':f'Suspect Behaviour Score: {score} points · {cues} · Review CCTV footage before action.',
                    'person_id':pid})
    return out

def incident(record):
    module=record['module']; e=record['event']
    if module=='behaviour':
        if not e.get('title'):return None
        return dict(kind='Shop floor',title=e['title'],risk=e['risk'],details=e['details'])
    if module=='observation' and e.get('event_type')=='OBJECT_NEAR_ESTIMATED_POCKET':
        return dict(kind='Shop floor',title='Object near estimated pocket (observation)',risk='Observation',details=e['interpretation'])
    if module=='concealment':
        if e.get('event_type')=='EARLY_POCKET_REVIEW':
            return dict(kind='Shop floor',title='Pocket interaction - review',risk='Review',details=e['interpretation'])
        if e.get('event_type')=='POSSIBLE_CONCEALMENT_REVIEW' and e.get('evidence_level')=='MULTI_CUE_SEQUENCE':
            return dict(kind='Shop floor',title='Possible theft detected',risk='Urgent',
                details='100DOH multi-cue product concealment sequence. Item identity and insertion remain unverified; review footage.')
        if e.get('event_type') in ('HAND_GUIDED_REVIEW','POCKET_INTERACTION_REVIEW'):
            return dict(kind='Shop floor',title='Hand-object interaction review',risk='Review',
                details='Limited hand/object evidence; disappearance alone does not establish theft. Review footage.')
    if module=='cashier' and e.get('event_type') in CASH:
        title,risk=CASH[e['event_type']]
        return dict(kind='Cashier',title=title,risk=risk,details=str(e.get('reason') or 'Review footage.'))
    return None

class Metrics:
    def __init__(self,path):
        self.path=path;self.last={};self.pending={}
    def flush(self,cid):
        row=self.pending.pop(cid,None)
        if row:
            row['packet']['zones']=list(row['packet']['zones'].values())
            with self.path.open('a',encoding='utf-8') as f:f.write(json.dumps(row,allow_nan=False)+'\n')
    def forget(self,cid):
        self.flush(cid);self.last.pop(cid,None)
    def close(self):
        for cid in list(self.pending):self.flush(cid)
    def sample(self,cid,item,p,gen,events,metrics,coverage,stamp=None):
        role=item.get('role')
        if role not in ('entrance','floor','cashier'):return
        snap=metrics.get('analytics')
        if not isinstance(snap,dict):return
        # Service arrival mapped to wall-clock; not the DVR clock.
        stamp=time.time()-(time.monotonic()-p.captured) if stamp is None else stamp
        bucket=int(stamp//15)
        previous=self.last.get(cid)
        duration=0.
        if previous and previous[0:2]==(p.epoch,gen):
            gap=p.captured-previous[2]
            if 0<gap<=1.2:
                # Apply measured interval only inside the current 15-second bucket.
                duration=min(gap,max(0.,stamp-bucket*15)) if previous[3]!=bucket else gap
        self.last[cid]=(p.epoch,gen,p.captured,bucket)
        existing=self.pending.get(cid)
        if existing and existing['stamp']!=bucket*15:self.flush(cid)
        if cid not in self.pending:
            self.pending[cid]={'id':uuid.uuid4().hex,'camera_id':cid,'stamp':bucket*15,
                'packet':{'role':role,'entered':0,'exited':0,'observed_seconds':0.,'queue_now':None,'zones':{},'coverage':'sampled','capabilities':{}}}
        packet=self.pending[cid]['packet']
        packet['observed_seconds']+=duration
        packet['coverage']=coverage
        if role=='entrance':
            packet['entered']+=sum(e.get('event')=='entry' for m,e in events if m=='analytics')
            packet['exited']+=sum(e.get('event')=='exit' for m,e in events if m=='analytics')
        if role=='cashier':
            packet['queue_now']=int(snap['queue_now'])
            c=metrics.get('cashier',{})
            packet['capabilities']={k:c[k] for k in ('has_drawer','has_cash','same_frame_100doh') if k in c}
        for z in item.get('zones',[]):
            zid=z['id']; data=snap.get('zones',{}).get(zid)
            if not data:continue
            count=max(0,int(data['now']))
            acc=packet['zones'].setdefault(zid,{'id':zid,'name':z['name'],'type':z['type'],
                 'person_seconds':0.,'observed_seconds':0.,'maximum_detected':0})
            acc['person_seconds']+=count*duration
            acc['observed_seconds']+=duration
            acc['maximum_detected']=max(acc['maximum_detected'],count)
