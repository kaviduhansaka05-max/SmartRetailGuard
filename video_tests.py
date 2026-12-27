"""Isolated recorded-footage tests. A short-lived capability can write only its own run."""
import hashlib,json,re,secrets,time,math
from flask import request,g,abort
from push_notifications import run,one,enqueue_device

MODES=('shop','cashier','both','analytics')
STATUSES=('ready','running','completed','failed','cancelled')
def digest(s):return hashlib.sha256(s.encode()).hexdigest()
def upgrade(c,pg):
    run(c,'''CREATE TABLE IF NOT EXISTS srg_video_tests(
        id text PRIMARY KEY, store_id integer NOT NULL REFERENCES srg_store(id) ON DELETE CASCADE,
        token_hash text NOT NULL, created double precision NOT NULL, updated double precision NOT NULL,
        expires double precision NOT NULL, phase text NOT NULL, mode text NOT NULL,
        progress integer NOT NULL DEFAULT 0, summary text NOT NULL DEFAULT '{}')''')
    run(c,'''CREATE TABLE IF NOT EXISTS srg_video_test_events(
        run_id text NOT NULL REFERENCES srg_video_tests(id) ON DELETE CASCADE,
        id text NOT NULL, kind text NOT NULL, title text NOT NULL, risk text NOT NULL,
        details text NOT NULL, seconds double precision NOT NULL, PRIMARY KEY(run_id,id))''')
    run(c,'CREATE INDEX IF NOT EXISTS srg_video_tests_store ON srg_video_tests(store_id,created)')
    if pg:
        for table in ('srg_video_tests','srg_video_test_events'):
            run(c,f'ALTER TABLE {table} ENABLE ROW LEVEL SECURITY')
            run(c,f'REVOKE ALL ON {table} FROM PUBLIC')
            for role in ('anon','authenticated'):
                if one(c,'SELECT rolname FROM pg_roles WHERE rolname=:r',r=role):
                    run(c,f'REVOKE ALL ON {table} FROM {role}')

def queue_test(c,sid,kind):
    if not one(c,'SELECT id FROM srg_store WHERE id=:s AND notify=1',s=sid):return 0
    cat='cashier' if kind=='Cashier' else 'shopfloor'
    title='TEST · Cashier anomaly alert' if cat=='cashier' else 'TEST · Theft-risk alert'
    return sum(bool(enqueue_device(c,d,cat,{'title':title,'body':'Recorded-video test only. Open SmartRetailGuard to review the result.','url':'/?view=video-tests'}))
        for d in run(c,'SELECT * FROM srg_push_devices WHERE store_id=:s AND '+cat+'=1',s=sid).mappings())

def valid_text(x,n):
    if not isinstance(x,str) or not 0<len(x)<=n:abort(400)
    return x
def numeric(x,low,high):
    if type(x) not in (float,int) or not math.isfinite(x) or not low<=x<=high:abort(400)
    return x
def install(app,db,hosted):
    @app.post('/video-tests/create')
    def video_test_create():
        if not hosted:abort(404)
        now=time.time();key=secrets.token_hex(16);token=secrets.token_urlsafe(32)
        with db.begin() as c:
            # Serialize quota checks for the same account on PostgreSQL.
            if c.dialect.name=='postgresql':run(c,'SELECT id FROM srg_store WHERE id=:s FOR UPDATE',s=g.store_id)
            if run(c,'SELECT count(*) FROM srg_video_tests WHERE store_id=:s AND created>:t',s=g.store_id,t=now-86400).scalar()>=20:
                return {'error':'Daily limit of 20 recorded-video tests reached.'},429
            run(c,"INSERT INTO srg_video_tests(id,store_id,token_hash,created,updated,expires,phase,mode) VALUES(:i,:s,:h,:t,:t,:e,'ready','')",i=key,s=g.store_id,h=digest(token),t=now,e=now+86400)
        return {'id':key,'ticket':token}
    @app.get('/video-tests/list')
    def video_test_list():
        if not hosted:abort(404)
        with db.connect() as c:
            rows=[]
            for x in run(c,'SELECT id,created,updated,expires,phase,mode,progress,summary FROM srg_video_tests WHERE store_id=:s ORDER BY created DESC LIMIT 20',s=g.store_id).mappings():
                row=dict(x);row['summary']=json.loads(row['summary'])
                if row['phase'] in ('ready','running') and row['expires']<time.time():row['phase']='expired'
                row['events']=[dict(e) for e in run(c,'SELECT id,kind,title,risk,details,seconds FROM srg_video_test_events WHERE run_id=:i ORDER BY seconds LIMIT 1000',i=x.id).mappings()]
                rows.append(row)
            return {'runs':rows}
    @app.post('/video-tests/cancel')
    def video_test_cancel():
        if not hosted:abort(404)
        key=valid_text(request.json.get('id'),32)
        with db.begin() as c:
            run(c,"UPDATE srg_video_tests SET phase='cancelled',token_hash='',updated=:t WHERE id=:i AND store_id=:s AND phase IN ('ready','running')",t=time.time(),i=key,s=g.store_id)
        return {'ok':True}
    @app.post('/api/video-tests/<key>')
    def video_test_worker(key):
        if not hosted:abort(404)
        # No session or camera token grants this capability.
        a=request.headers.get('Authorization','')
        if not re.fullmatch(r'Test [A-Za-z0-9_-]{43}',a) or not re.fullmatch(r'[a-f0-9]{32}',key):abort(401)
        if not request.is_json:abort(400)
        d=request.get_json()
        if not isinstance(d,dict):abort(400)
        with db.begin() as c:
            x=one(c,'SELECT * FROM srg_video_tests WHERE id=:i AND token_hash=:h AND expires>:t'+(' FOR UPDATE' if c.dialect.name=='postgresql' else ''),i=key,h=digest(a[5:]),t=time.time())
            if not x:abort(401)
            action=d.get('action')
            if action=='begin':
                if x.phase!='ready' or d.get('mode') not in MODES:abort(409)
                run(c,"UPDATE srg_video_tests SET phase='running',mode=:m,updated=:t WHERE id=:i",m=d['mode'],t=time.time(),i=key)
                return {'ok':True}
            if x.phase!='running':abort(409)
            if action=='update':
                progress=int(numeric(d.get('progress',0),0,99))
                events=d.get('events',[])
                if not isinstance(events,list) or len(events)>50:abort(400)
                total=run(c,'SELECT count(*) FROM srg_video_test_events WHERE run_id=:i',i=key).scalar()
                queued=added=0
                for e in events:
                    if not isinstance(e,dict):abort(400)
                    eid=valid_text(e.get('id'),32);kind=e.get('kind')
                    if not re.fullmatch('[a-f0-9]{32}',eid) or kind not in ('Shop floor','Cashier') or x.mode=='analytics' or (x.mode=='shop' and kind!='Shop floor') or (x.mode=='cashier' and kind!='Cashier'):abort(400)
                    title=valid_text(e.get('title'),160);risk=valid_text(e.get('risk'),40);details=valid_text(e.get('details'),1500);seconds=numeric(e.get('seconds'),0,86400)
                    if total>=1000:break
                    n=run(c,'INSERT INTO srg_video_test_events(run_id,id,kind,title,risk,details,seconds) VALUES(:j,:i,:k,:n,:r,:d,:s) ON CONFLICT(run_id,id) DO NOTHING',j=key,i=eid,k=kind,n=title,r=risk,d=details,s=seconds).rowcount
                    if n:total+=1;added+=1;queued+=queue_test(c,x.store_id,kind)
                run(c,'UPDATE srg_video_tests SET progress=:p,updated=:t WHERE id=:i',p=max(x.progress,progress),t=time.time(),i=key)
                return {'added':added,'queued':queued,'total':total}
            if action in ('completed','failed'):
                summary=d.get('summary',{})
                if not isinstance(summary,dict):abort(400)
                try:encoded=json.dumps(summary,allow_nan=False)
                except (TypeError,ValueError):abort(400)
                if len(encoded)>16000:abort(400)
                if 'zones' in summary and (not isinstance(summary['zones'],list) or len(summary['zones'])>4 or any(not isinstance(z,dict) or not isinstance(z.get('name'),str) for z in summary['zones'])):abort(400)
                if 'warnings' in summary and (not isinstance(summary['warnings'],list) or any(not isinstance(w,str) for w in summary['warnings'])):abort(400)
                # Only displayed as escaped text; no media or paths accepted from worker.
                allowed={'frames','duration','entries','exits','net_flow','avg_people','peak_people','zones','warnings','error','analytics','busiest_zone'}
                if set(summary)-allowed:abort(400)
                run(c,'UPDATE srg_video_tests SET phase=:p,progress=:n,summary=:s,updated=:t,token_hash=\'\' WHERE id=:i',p=action,n=100 if action=='completed' else x.progress,s=json.dumps(summary),t=time.time(),i=key)
                return {'ok':True}
            abort(400)
