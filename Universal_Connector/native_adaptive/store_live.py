"""Replay-clock occupancy, coverage-aware store statistics and local JSON contract."""
import csv
import json
import math
import os
from collections import defaultdict, Counter
from datetime import datetime
from pathlib import Path

def stamp(epoch):
    return datetime.fromtimestamp(epoch).astimezone().isoformat(timespec='seconds') if epoch is not None else None

def cashiers_for(queue,target=3):
    # Transparent operational estimate, not measured checkout service capacity.
    return None if queue is None else max(1,math.ceil(queue/max(1,int(target))))

class StoreTimeline:
    def __init__(self,cameras):
        self.names={c['id']:c['name'] for c in cameras}
        self.queue_ids={c['id'] for c in cameras if c['role']=='cashier' and any(z['type']=='Cashier Queue Zone' for z in c['zones'])}
        self.latest={}
        self.bins=defaultdict(dict)
        self.adaptive=Counter()
        self.adaptive_by_camera=defaultdict(Counter)
        self.begin=None

    def add(self,cid,row):
        if row.get('cashier_hand_fallback_executed') is not None:
            state='full' if row['cashier_hand_fallback_executed'] else 'skipped'
            why=row.get('cashier_hand_gate_reason') or 'unspecified'
            for counts in (self.adaptive,self.adaptive_by_camera[cid]):
                counts[state]+=1;counts['reason:'+why]+=1
        source=row.get('source_s');people=row.get('people')
        if source is None or people is None or not math.isfinite(source) or source<0:return
        obs=dict(source_s=float(source),people=int(people),
                 queue=int(row['queue_people']) if cid in self.queue_ids and row.get('queue_people') is not None else None)
        prior=self.latest.get(cid)
        if prior is None or source>=prior['source_s']:self.latest[cid]=obs
        # Latest real sample inside each one-second window; no forward filling.
        bucket=self.bins[int(source)]
        prev=bucket.get(cid)
        if prev is None or source>=prev['source_s']:bucket[cid]=obs

    def current(self,states,elapsed,target=3,now_epoch=None):
        """Only current, non-ended camera observations enter the live sum."""
        cameras=[]
        for cid,name in self.names.items():
            state=states.get(cid,{})
            obs=self.latest.get(cid)
            active=state.get('active',False)
            lag=max(0.,elapsed-obs['source_s'],(state.get('raw_source_s') or 0.)-obs['source_s']) if obs else None
            # Rate-adjusted freshness bound, a status rule only (not inference sampling).
            limit=max(2.,3./max(.01,state.get('rate',3)))
            usable=bool(active and obs is not None and lag<=limit)
            cameras.append(dict(camera_id=cid,camera=name,role=state.get('role'),status=state.get('status','loading'),
                                active=active,usable=usable,lag_s=round(lag,2) if lag is not None else None,
                                observation_time=stamp(self.begin+obs['source_s']) if self.begin is not None and obs else None,
                                last_people=obs['people'] if obs else None,people=obs['people'] if usable else None,
                                queue=obs['queue'] if usable else None))
        valid=[c for c in cameras if c['usable']]
        active=[c for c in cameras if c['active']]
        available=[c for c in active if c['last_people'] is not None]
        q=[c for c in valid if c['camera_id'] in self.queue_ids and c['queue'] is not None]
        qs=[dict(camera=c['camera'],camera_id=c['camera_id'],people=c['queue'],recommended_cashiers=cashiers_for(c['queue'],target)) for c in q]
        return dict(clock_time=stamp(now_epoch),people_visible=sum(c['people'] for c in valid) if valid else None,
                    latest_active_people=sum(c['last_people'] for c in available) if available else None,latest_active_coverage=len(available),
                    camera_coverage=len(valid),active_camera_count=len(active),configured_camera_count=len(cameras),
                    all_active_covered=bool(active) and len(valid)==len(active),
                    all_configured_covered=bool(cameras) and len(valid)==len(cameras),
                    most_crowded_camera=max(valid,key=lambda c:c['people']) if valid else None,
                    queue_people=sum(c['queue'] for c in q) if q else None,
                    queue_coverage=len(q),configured_queues=len(self.queue_ids),
                    recommended_cashiers=sum(v['recommended_cashiers'] for v in qs) if qs else None,
                    queue_target_per_cashier=int(target),queues=qs,cameras=cameras)

    def history(self):
        for second,bucket in sorted(self.bins.items()):
            yield dict(source_second=second,observation_time=stamp(self.begin+second) if self.begin is not None else None,
                       people_visible=sum(v['people'] for v in bucket.values()),camera_coverage=len(bucket),
                       configured_cameras=len(self.names),all_configured_covered=bool(self.names) and len(bucket)==len(self.names),
                       queue_people=sum(v['queue'] for v in bucket.values() if v['queue'] is not None) if any(v['queue'] is not None for v in bucket.values()) else None,
                       queue_coverage=sum(v['queue'] is not None for v in bucket.values()))

    def peaks(self,target=3):
        """Compare only same-second windows with all configured camera feeds."""
        peak=None;last=None;partial_peak=None;last_queue=None;peak_queue=None;hours={}
        n=0
        for row in self.history():
            if partial_peak is None or row['people_visible']>partial_peak['people_visible']:partial_peak=row
            if self.queue_ids and row['queue_coverage']==len(self.queue_ids):
                bucket=self.bins[row['source_second']]
                count=row['queue_people']
                queue_obs=dict(source_second=row['source_second'],observation_time=row['observation_time'],
                               queue_people=count,recommended_cashiers=sum(cashiers_for(bucket[cid]['queue'],target) for cid in self.queue_ids))
                last_queue=queue_obs
                if peak_queue is None or count>peak_queue['queue_people']:peak_queue=queue_obs
            if not row['all_configured_covered']:continue
            n+=1;last=row
            if peak is None or row['people_visible']>peak['people_visible']:peak=row
            if self.begin is None:continue
            dt=datetime.fromtimestamp(self.begin+row['source_second']).astimezone()
            key=dt.replace(minute=0,second=0,microsecond=0).isoformat()
            h=hours.setdefault(key,dict(hour_start=key,seconds_observed=0,sum_visible=0,peak_visible=0))
            h['seconds_observed']+=1;h['sum_visible']+=row['people_visible'];h['peak_visible']=max(h['peak_visible'],row['people_visible'])
        hourly=[]
        for h in hours.values():
            total=h.pop('sum_visible');h['mean_visible']=round(total/h['seconds_observed'],2);hourly.append(h)
        return dict(peak_observation=peak,last_full_observation=last,highest_observed_sum=partial_peak,
                    last_complete_queue=last_queue,peak_complete_queue=peak_queue,complete_windows=n,hourly=hourly,busiest_observed_hour=max(hourly,key=lambda h:h['mean_visible']) if hourly else None,
                    basis='One-second replay-clock windows, latest sample per camera per window. Peak and hourly means use only complete all-configured-camera windows; no extrapolation. Short sessions do not establish a typical daily peak.')

    def gate_summary(self):
        def pack(c):
            return dict(full_hand_passes=c['full'],skipped_hand_passes=c['skipped'],
                        gate_reasons={k[7:]:v for k,v in c.items() if k.startswith('reason:')})
        return dict(**pack(self.adaptive),cameras=[dict(camera=self.names[cid],**pack(c)) for cid,c in self.adaptive_by_camera.items()])

def write_snapshot(path,data):
    """Atomic replace; website adapters can read without seeing half-written JSON."""
    path=Path(path);tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(data,indent=2,allow_nan=False),encoding='utf-8')
    os.replace(tmp,path)

def write_timeline(path,timeline):
    fields=['source_second','observation_time','people_visible','camera_coverage','configured_cameras','all_configured_covered','queue_people','queue_coverage']
    with Path(path).open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(timeline.history())
