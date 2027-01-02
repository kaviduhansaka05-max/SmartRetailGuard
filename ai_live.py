"""Tenant-scoped camera calibration, AI incidents, evidence and measured analytics."""
import base64
import binascii
import hashlib
import io
import json
import math
import re
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from PIL import Image
import live_selection

TZ = timezone(timedelta(hours=5, minutes=30))
ID = re.compile(r'[A-Za-z0-9_-]{1,64}\Z')
HEX = re.compile(r'[a-f0-9]{32}\Z')
ROLES = {'entrance','floor','cashier','off'}
ZONES = {'Entrance Zone','Shelf Zone','Cashier Zone','Cashier Queue Zone','Gathering Zone'}
def valid_id(x): return isinstance(x,str) and ID.fullmatch(x) is not None
def valid_hex(x): return isinstance(x,str) and HEX.fullmatch(x) is not None
def number(x,lo=0,hi=1): return type(x) in (int,float) and math.isfinite(x) and lo<=x<=hi
def point(x): return isinstance(x,list) and len(x)==2 and all(number(n) for n in x)
def label(x): return isinstance(x,str) and 0<len(x.strip())<=100

def polygon_area(pts):
    return abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(pts,pts[1:]+pts[:1])))/2

def rectangle(pts):
    if len(pts)!=4:return None
    xs=sorted(set(p[0] for p in pts)); ys=sorted(set(p[1] for p in pts))
    if len(xs)!=2 or len(ys)!=2 or {tuple(p) for p in pts}!={(x,y) for x in xs for y in ys}:
        return None
    return [xs[0],ys[0],xs[1],ys[1]]

def normalize(doc):
    if not isinstance(doc,dict): raise ValueError('Invalid camera configuration')
    role=doc.get('role')
    if not isinstance(role,str) or role not in ROLES: raise ValueError('Choose a camera role')
    zones=doc.get('zones',[])
    if not isinstance(zones,list) or len(zones)>24: raise ValueError('Maximum 24 zones per camera')
    allowed={'entrance':{'Entrance Zone'},'floor':{'Shelf Zone','Gathering Zone'},
             'cashier':{'Cashier Zone','Cashier Queue Zone'},'off':set()}[role]
    out=[]; ids=set()
    for z in zones:
        if not isinstance(z,dict) or not valid_id(z.get('id')) or not label(z.get('name')) or not isinstance(z.get('type'),str) or z.get('type') not in allowed:
            raise ValueError('Invalid zone name, ID or zone type for this role')
        if z['id'] in ids: raise ValueError('Duplicate zone ID')
        ids.add(z['id'])
        pts=z.get('points')
        if not isinstance(pts,list) or not 3<=len(pts)<=20 or not all(point(p) for p in pts) or polygon_area(pts)<.0004:
            raise ValueError('Draw a visible region with at least three points')
        q={k:z[k] for k in ('id','name','type','points')}
        if z['type']=='Entrance Zone':
            if not point(z.get('inside_point')): raise ValueError('Click the inside-shop side of the entrance')
            # Inside click must be outside the doorway polygon's bounding box, so the orientation is explicit.
            x,y=z['inside_point']; xs=[p[0] for p in pts]; ys=[p[1] for p in pts]
            if min(xs)<=x<=max(xs) and min(ys)<=y<=max(ys):
                raise ValueError('Inside-shop point must be beyond the doorway region')
            q['inside_point']=z['inside_point']
        if z['type'] in ('Cashier Zone','Cashier Queue Zone') and rectangle(pts) is None:
            raise ValueError('Cashier and queue zones must be rectangles')
        out.append(q)
    if role=='entrance' and len(out)!=1:
        raise ValueError('Mark exactly one doorway per entrance camera')
    if role=='cashier':
        if sorted(z['type'] for z in out)!=['Cashier Queue Zone','Cashier Zone']:
            raise ValueError('Mark one cashier rectangle and one customer queue rectangle')
        a,b=[rectangle(z['points']) for z in out]
        if min(a[2],b[2])>max(a[0],b[0]) and min(a[3],b[3])>max(a[1],b[1]):
            raise ValueError('Cashier and customer queue rectangles must not overlap')
    return {'role':role,'zones':out}

def default_camera_config(camera, active):
    # Explicit stored roles still override this default (including explicit off).
    return {'name':camera['name'],'role':'floor' if camera['id'] in active else 'off','zones':[]}

def queue_recommendation(avg):
    n=math.floor(avg+.5)
    if n<=2:return 'Normal','One cashier is manageable.'
    if n<=4:return 'Moderate','Prepare support for the cashier.'
    if n<=7:return 'High','Suggest opening another cashier.'
    return 'Very high','Additional staff support is needed.'

def summarize(rows,configs,now,days,active=None):
    start=(datetime.fromtimestamp(now,TZ).replace(hour=0,minute=0,second=0,microsecond=0)-timedelta(days=days-1))
    hourly=defaultdict(lambda:[0,0]); zones={}; latest={}; observed=defaultdict(float)
    total_entries=0; total_exits=0; has_count=False
    occupancy_bins=defaultdict(dict)
    active=set(configs) if active is None else set(active)
    for cid,ts,packet in rows:
        if not start.timestamp()<=ts<=now+60:continue
        h=datetime.fromtimestamp(ts,TZ).strftime('%Y-%m-%d %H:00')
        if packet['role']=='entrance' and (packet['observed_seconds']>0 or packet['entered'] or packet['exited']):
            has_count=True; total_entries+=packet['entered']; total_exits+=packet['exited']
            hourly[h][0]+=packet['entered']; hourly[h][1]+=packet['exited']
        observed[cid]+=packet['observed_seconds']
        sample=packet.get('sample_stamp',ts)
        if packet.get('people_now') is not None and cid in active and packet['role']==configs.get(cid,{}).get('role'):
            bucket=int(sample//5)
            prior=occupancy_bins[bucket].get(cid)
            if prior is None or sample>=prior[0]:occupancy_bins[bucket][cid]=(sample,packet['people_now'])
        if cid not in latest or ts>=latest[cid][0]:latest[cid]=(ts,packet)
        for z in packet['zones']:
            key=(cid,z['id'])
            acc=zones.setdefault(key,dict(id=z['id'],camera_id=cid,name=z['name'],type=z['type'],person_seconds=0.,observed_seconds=0.,maximum_detected=0))
            acc['person_seconds']+=z['person_seconds']; acc['observed_seconds']+=z['observed_seconds']
            acc['maximum_detected']=max(acc['maximum_detected'],z['maximum_detected'])
    shelf=[]; total=sum(x['person_seconds'] for x in zones.values() if x['type']=='Shelf Zone')
    for z in zones.values():
        duration=z['observed_seconds']; avg=z['person_seconds']/duration if duration else None
        z.update(average_detected_people=round(avg,2) if avg is not None else None,
                 person_minutes=round(z['person_seconds']/60,2),activity_level='Not classified',
                 activity_share_percent=round(100*z['person_seconds']/total,2) if total and z['type']=='Shelf Zone' else None)
        if z['type']=='Shelf Zone' and avg is not None:shelf.append(z)
        if z['type']=='Cashier Queue Zone' and avg is not None:
            z['level'],z['recommendation']=queue_recommendation(avg)
        z['name']=configs.get(z['camera_id'],{}).get('name',z['camera_id'])+' · '+z['name']
    # Compare only within one camera (different perspectives are not comparable).
    for cid in {z['camera_id'] for z in shelf}:
        subset=[z for z in shelf if z['camera_id']==cid]
        if len(subset)<2:continue
        high=max(z['average_detected_people'] for z in subset);low=min(z['average_detected_people'] for z in subset)
        for z in subset:
            a=z['average_detected_people']
            z['activity_level']='Similar traffic' if high-low<.05 else 'Hot' if a==high else 'Cold' if a==low else 'Moderate'
    current=[]
    for cid,c in configs.items():
        stamp,p=latest.get(cid,(0,{}))
        sample=p.get('sample_stamp',stamp)
        fresh=cid in active and -2<=now-sample<=12 and c.get('role')==p.get('role')
        live_avg=None;live_recommendation=None
        if fresh and p.get('role')=='cashier':
            q=next((z for z in p.get('zones',[]) if z['type']=='Cashier Queue Zone' and z['observed_seconds']>0),None)
            if q:
                live_avg=round(q['person_seconds']/q['observed_seconds'],2);_,live_recommendation=queue_recommendation(live_avg)
        current.append({'id':cid,'name':c.get('name',cid),'role':c.get('role','off'),
                        'zones':c.get('zones',[]),'fresh':fresh,'last_sample':stamp or None,'observed_seconds':round(observed[cid],2),
                        'active':cid in active,'people_now':p.get('people_now') if fresh else None,
                        'analysis_delay_s':p.get('analysis_delay_s') if fresh else None,
                        'analyzed_samples':p.get('analyzed_samples') if fresh else None,'due_samples':p.get('due_samples') if fresh else None,
                        'queue_now':p.get('queue_now') if fresh and p.get('role')=='cashier' else None,
                        'queue_average_recent':live_avg,'queue_recommendation_recent':live_recommendation,
                        'capabilities':p.get('capabilities',{}) if fresh else {},
                        'coverage':p.get('coverage','not observed') if fresh else 'not observed'})
    recommendations=[]
    for z in zones.values():
        if z.get('recommendation'):
            recommendations.append({'finding':z['name']+': '+str(z['average_detected_people'])+' average customers','recommendation':z['recommendation'],'basis':'Table 17; average over observed sampled intervals only'})
        if z['activity_level'] in ('Hot','Cold'):
            recommendations.append({'finding':z['name']+' · '+z['activity_level'],'recommendation':'Consider promotional placement or layout review.' if z['activity_level']=='Hot' else 'Review visibility and product placement.','basis':'Relative observed shelf occupancy within this camera'})
    if hourly and any(v[0]>0 for v in hourly.values()):
        busiest=max(hourly,key=lambda h:hourly[h][0])
        recommendations.append({'finding':'Peak observed entry hour: '+busiest,'recommendation':'Plan staff support and distribute high-demand products to reduce crowding.','basis':'Observed directional doorway entries'})
    measured=[c for c in current if c['people_now'] is not None]
    complete=[(k,sum(v[1] for v in b.values())) for k,b in occupancy_bins.items() if active and set(b)==active]
    peak=max(complete,key=lambda x:x[1],default=None)
    crowded=max(measured,key=lambda c:c['people_now'],default=None)
    crowded_zone=max((z for z in zones.values() if z['average_detected_people'] is not None),key=lambda z:z['average_detected_people'],default=None)
    queue=[c['queue_now'] for c in current if c['queue_now'] is not None]
    return {'people_visible':sum(c['people_now'] for c in measured) if measured else None,
            'measured_cameras':len(measured),'active_cameras':len(active),
            'crowded_camera':None if crowded is None else {'name':crowded['name'],'people':crowded['people_now']},
            'crowded_zone':None if crowded_zone is None else {'name':crowded_zone['name'],'average':crowded_zone['average_detected_people']},
            'peak_occupancy':None if peak is None else {'time':datetime.fromtimestamp(peak[0]*5,TZ).isoformat(),'people':peak[1]},
            'queue_people':sum(queue) if queue else None,'recommended_cashiers':max(1,math.ceil(sum(queue)/3)) if queue else None,
            'format':'SmartRetailGuard-Live-Analytics-v1','days':days,'period_start':start.isoformat(),
            'total_entries':total_entries if has_count else None,'total_exits':total_exits if has_count else None,
            'estimated_inside_at_end':None,'peak_entry_period':max(hourly,key=lambda h:hourly[h][0]) if hourly and any(x[0] for x in hourly.values()) else None,
            'hourly_traffic':[{'period':h,'entered':v[0],'exited':v[1]} for h,v in sorted(hourly.items())],
            'zone_statistics':list(zones.values()),'busiest_zones':[z['name'] for z in sorted(shelf,key=lambda z:z['average_detected_people'],reverse=True)[:1]],
            'business_recommendations':recommendations,'cameras':current,'complete_video':False,
            'basis':'Observed sampled intervals only; not a full-day count. Doorway passages, not unique customers; no cross-camera deduplication.'}

def upgrade(c,pg):
    from sqlalchemy import text
    if pg:c.execute(text('SELECT pg_advisory_xact_lock(736027411)'))
    for sql in [
      'CREATE TABLE IF NOT EXISTS srg_ai_config (store_id integer NOT NULL REFERENCES srg_store(id), camera_id text NOT NULL, config text NOT NULL, PRIMARY KEY(store_id,camera_id))',
      'CREATE TABLE IF NOT EXISTS srg_ai_batch (store_id integer NOT NULL REFERENCES srg_store(id), id text NOT NULL, camera_id text NOT NULL, stamp double precision NOT NULL, payload text NOT NULL, PRIMARY KEY(store_id,id))',
      'CREATE INDEX IF NOT EXISTS srg_ai_batch_period ON srg_ai_batch(store_id,stamp)',
      'CREATE TABLE IF NOT EXISTS srg_ai_evidence (store_id integer NOT NULL REFERENCES srg_store(id), id text NOT NULL, image '+('bytea' if pg else 'blob')+' NOT NULL, PRIMARY KEY(store_id,id))']:
        c.execute(text(sql))

def install(app,db,notify,mail):
    from flask import request, g, abort, Response
    from sqlalchemy import text
    def rows(c,sql,**params):return c.execute(text(sql),params)
    def registered(c,cid):
        return rows(c,'SELECT name FROM srg_cameras WHERE store_id=:s AND id=:i',s=g.store_id,i=cid).scalar()
    def configs(c):
        active=live_selection.get(c,g.store_id) or set()
        result={x['id']:default_camera_config(x,active) for x in rows(c,'SELECT id,name FROM srg_cameras WHERE store_id=:s',s=g.store_id).mappings()}
        for x in rows(c,'SELECT camera_id,config FROM srg_ai_config WHERE store_id=:s',s=g.store_id).mappings():
            if x['camera_id'] in result:result[x['camera_id']].update(json.loads(x['config']))
        return result
    def active_camera(c,cid):
        ids=live_selection.get(c,g.store_id)
        return ids is not None and cid in ids and registered(c,cid) is not None
    def bad(error):return {'error':str(error)},400
    @app.get('/ai/config')
    def ai_config_get():
        with db.connect() as c:return {'cameras':configs(c)}
    @app.get('/api/ai/config')
    def ai_device_config():
        with db.connect() as c:
            active=live_selection.get(c,g.store_id)
            result=configs(c)
            return {'cameras':{k:v for k,v in result.items() if active is not None and k in active}}
    @app.post('/ai/config')
    def ai_config_set():
        d=request.get_json(silent=True)
        if not isinstance(d,dict) or not valid_id(d.get('camera_id')):abort(400)
        cid=d['camera_id']
        try: v=normalize(d)
        except ValueError as e:return bad(e)
        with db.begin() as c:
            # Lock the tenant row to serialize role changes on PostgreSQL.
            if c.dialect.name=='postgresql':rows(c,'SELECT id FROM srg_store WHERE id=:s FOR UPDATE',s=g.store_id)
            if registered(c,cid) is None:abort(404)
            if v['role']=='cashier' and any(k!=cid and a['role']=='cashier' for k,a in configs(c).items() if k in (live_selection.get(c,g.store_id) or {cid})):
                return {'error':'Only one dedicated cashier camera is supported by this version.'},409
            rows(c,'INSERT INTO srg_ai_config(store_id,camera_id,config) VALUES(:s,:i,:v) ON CONFLICT(store_id,camera_id) DO UPDATE SET config=:v',s=g.store_id,i=cid,v=json.dumps(v))
        return {'ok':True}
    @app.post('/ai/telemetry')
    def ai_telemetry():
        d=request.get_json(silent=True)
        if not isinstance(d,dict) or not valid_hex(d.get('id')) or not valid_id(d.get('camera_id')):abort(400)
        stamp=d.get('stamp'); p=d.get('packet')
        if not number(stamp,time.time()-86400*31,time.time()+120) or not isinstance(p,dict):abort(400)
        if not isinstance(p.get('role'),str) or p.get('role') not in ROLES-{'off'} or not number(p.get('observed_seconds'),0,120):abort(400)
        if any(type(p.get(k)) is not int or not 0<=p[k]<=10000 for k in ('entered','exited')):abort(400)
        if p['role']!='entrance' and (p['entered'] or p['exited']):abort(400)
        if p.get('queue_now') is not None and (type(p['queue_now']) is not int or not 0<=p['queue_now']<=1000):abort(400)
        if not isinstance(p.get('zones'),list) or len(p['zones'])>24:abort(400)
        for z in p['zones']:
            if not isinstance(z,dict) or not valid_id(z.get('id')) or not label(z.get('name')) or not isinstance(z.get('type'),str) or z.get('type') not in ZONES:abort(400)
            if not number(z.get('observed_seconds'),0,120) or not number(z.get('person_seconds'),0,120000) or type(z.get('maximum_detected')) is not int or not 0<=z['maximum_detected']<=1000:abort(400)
        for k,lo,hi in [('people_now',0,1000),('analysis_delay_s',0,300),('sample_stamp',time.time()-86400*31,time.time()+120),('analyzed_samples',0,10000),('due_samples',0,10000)]:
            if k in p and not number(p[k],lo,hi):abort(400)
        if any(k in p and type(p[k]) is not int for k in ('people_now','analyzed_samples','due_samples')):abort(400)
        if p.get('due_samples',0)<p.get('analyzed_samples',0):abort(400)
        if p.get('coverage') not in ('sampled','reduced','target_met') or not isinstance(p.get('capabilities'),dict):abort(400)
        if any(k not in ('has_drawer','has_cash','same_frame_100doh') or type(v) is not bool for k,v in p['capabilities'].items()):abort(400)
        if len(json.dumps(p))>40000:abort(400)
        with db.begin() as c:
            if not active_camera(c,d['camera_id']):abort(404)
            cfg=configs(c)[d['camera_id']]
            if p['role']!=cfg.get('role') or not {z['id'] for z in p['zones']}.issubset({z['id'] for z in cfg.get('zones',[])}):return {'error':'Camera configuration changed'},409
            n=rows(c,'INSERT INTO srg_ai_batch(store_id,id,camera_id,stamp,payload) VALUES(:s,:i,:cid,:t,:p) ON CONFLICT(store_id,id) DO NOTHING',s=g.store_id,i=d['id'],cid=d['camera_id'],t=stamp,p=json.dumps(p)).rowcount
        return {'added':n}
    @app.get('/ai/analytics')
    def ai_analytics():
        days=7 if request.args.get('days')=='7' else 1
        now=time.time();start=(datetime.fromtimestamp(now,TZ).replace(hour=0,minute=0,second=0,microsecond=0)-timedelta(days=days-1)).timestamp()
        with db.connect() as c:
            rs=rows(c,'SELECT camera_id,stamp,payload FROM srg_ai_batch WHERE store_id=:s AND stamp>=:t ORDER BY stamp LIMIT 250001',s=g.store_id,t=start).fetchall()
            if len(rs)>250000:return {'error':'Too many measurements for this period; choose today.'},422
            return summarize([(cid,float(t),json.loads(p)) for cid,t,p in rs],configs(c),now,days,live_selection.get(c,g.store_id))
    @app.post('/ai/incident')
    def ai_incident():
        d=request.get_json(silent=True)
        if not isinstance(d,dict) or not valid_hex(d.get('id')) or not valid_id(d.get('camera_id')):abort(400)
        if d.get('kind') not in ('Cashier','Shop floor') or d.get('risk') not in ('Review','High','Urgent') or not label(d.get('title')):abort(400)
        details=d.get('details')
        if not isinstance(details,str) or len(details)>1500:abort(400)
        # Use an actual event timestamp if within the replay window; never accept future timestamps.
        stamp=d.get('stamp')
        if not number(stamp,time.time()-86400*31,time.time()+120):abort(400)
        image=None
        if d.get('jpeg'):
            try:
                image=base64.b64decode(d['jpeg'],validate=True)
                if not 0<len(image)<=1_500_000:raise ValueError()
                with Image.open(io.BytesIO(image)) as im:
                    if im.format!='JPEG' or im.width*im.height>8_300_000:raise ValueError()
                    im.verify()
            except (ValueError,TypeError,binascii.Error,OSError,Image.DecompressionBombError):abort(400)
        with db.begin() as c:
            if not active_camera(c,d['camera_id']):abort(404)
            name=registered(c,d['camera_id'])
            if 'analysis_delay_s' in d and number(d['analysis_delay_s'],0,300):
                details=(details+' · Local analysis delay: %.2fs · Website receipt delay: %.2fs.'%(d['analysis_delay_s'],max(0,time.time()-stamp)))[:1500]
            eid=hashlib.sha256(('srg-ai:'+d['id']).encode()).hexdigest()
            n=rows(c,"INSERT INTO srg_events(store_id,id,kind,title,details,source,risk,created,status,notes) VALUES(:s,:i,:k,:t,:d,:src,:r,:ts,'New','') ON CONFLICT(store_id,id) DO NOTHING",s=g.store_id,i=eid,k=d['kind'],t=d['title'],d=details,src=(name+' ('+d['camera_id']+')')[:120],r=d['risk'],ts=stamp).rowcount
            if image and n:
                rows(c,'INSERT INTO srg_ai_evidence(store_id,id,image) VALUES(:s,:i,:b) ON CONFLICT(store_id,id) DO NOTHING',s=g.store_id,i=eid,b=image)
            r=rows(c,'SELECT email,notify,email_verified FROM srg_store WHERE id=:s',s=g.store_id).mappings().first()
            if n:notify(c,g.store_id,[{'id':eid,'kind':d['kind']}])
        if n and r and r['notify'] and r['email_verified']:mail(r['email'],n)
        return {'added':n,'event_id':eid}
    @app.get('/ai/evidence/<eid>')
    def ai_evidence(eid):
        if not re.fullmatch('[a-f0-9]{64}',eid):abort(404)
        with db.connect() as c:
            b=rows(c,'SELECT image FROM srg_ai_evidence WHERE store_id=:s AND id=:i',s=g.store_id,i=eid).scalar()
        if b is None:abort(404)
        return Response(bytes(b),mimetype='image/jpeg',headers={'Cache-Control':'private, no-store'})

    @app.post('/ai/evidence/delete')
    def ai_evidence_delete():
        d=request.get_json(silent=True)
        eid=d.get('event_id') if isinstance(d,dict) else None
        if not isinstance(eid,str) or not re.fullmatch('[a-f0-9]{64}',eid):abort(400)
        with db.begin() as c:
            rows(c,'DELETE FROM srg_ai_evidence WHERE store_id=:s AND id=:i',s=g.store_id,i=eid)
        return {'ok':True}
