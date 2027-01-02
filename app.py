from flask import Flask, request as req, session, g, jsonify, abort, send_file, Response
from sqlalchemy import create_engine,text,event as sa_event
from sqlalchemy.exc import IntegrityError
from tenant_schema import upgrade
from werkzeug.security import generate_password_hash,check_password_hash
from dotenv import load_dotenv
from pathlib import Path
from PIL import Image
import monitoring
import push_notifications as mobile_push
import video_tests
import ai_live
import live_selection
from vision import owner_view
import os,time,json,re,io,hashlib,secrets,threading,smtplib,ssl,base64,binascii
from email.message import EmailMessage
from collections import deque
BASE=Path(__file__).resolve().parent
load_dotenv(BASE/'.env')
app=Flask(__name__)
hosted=os.getenv('HOSTED')=='1'
url=os.getenv('DATABASE_URL') or 'sqlite:///'+str(BASE/'store.db')
if hosted and (not url.startswith('postgresql://') or len(os.getenv('SECRET_KEY',''))<32): raise RuntimeError('Hosted mode requires PostgreSQL and SECRET_KEY')
app.config.update(MAX_CONTENT_LENGTH=6000000,SECRET_KEY=os.getenv('SECRET_KEY') or secrets.token_hex(32),SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SECURE=hosted,SESSION_COOKIE_SAMESITE='Strict',PERMANENT_SESSION_LIFETIME=28800)
pg=url.startswith('postgresql://')
if pg:
    from importlib.util import find_spec
    url=url.replace('postgresql://','postgresql+psycopg2://' if find_spec('psycopg2') else 'postgresql+psycopg://',1)
db=create_engine(url,pool_pre_ping=True,connect_args={'sslmode':'require'} if pg else {})
if not pg:
    @sa_event.listens_for(db,'connect')
    def sqlite_fk(conn,record):
        conn.execute('PRAGMA foreign_keys=ON')
def run(conn,stmt,**kw): return conn.execute(text(stmt),kw)
def one(c,stmt,**kw): return run(c,stmt,**kw).mappings().first()
if pg:
    try:
        with db.connect() as conn:run(conn,'select 1')
    except Exception as exc:
        reason=str(exc).lower()
        if any(x in reason for x in ('resolve host','getaddrinfo','translate host')):
            raise SystemExit('Supabase hostname could not be resolved. Check the pooler hostname in .env and your DNS connection. See README_WEB.txt.') from None
        raise SystemExit('PostgreSQL is unavailable. Verify the database URL, password and network. See README_WEB.txt.') from None
with db.begin() as c:
    if not pg:
        for stmt in (BASE/'schema.sql').read_text().split('-- Supabase')[0].split(';'):
            if stmt.strip(): run(c,stmt)
    if not one(c,'select * from srg_store where id=1') and hosted:
        p=os.environ['OWNER_PASSWORD']
        if len(p)<12: raise RuntimeError('Use 12+ characters')
        run(c,"insert into srg_store(id,store,email,password_hash,token_hash,notify) values(1,'My shop',:e,:p,'',1)",e=os.environ['OWNER_EMAIL'].lower(),p=generate_password_hash(p))
    upgrade(c, pg)
    mobile_push.upgrade_push(c, pg)
    video_tests.upgrade(c, pg)
    ai_live.upgrade(c, pg)
    live_selection.upgrade(c)
push_config=mobile_push.configure(hosted)
frames={}
attempts=deque(maxlen=64)
auth_lock=threading.Lock()
def digest(b): return hashlib.sha256(b).hexdigest()
def store(c, sid=None): return one(c,'select * from srg_store where id=:s',s=sid if sid is not None else g.store_id)
def frame_key(i): return (g.store_id,i) if hosted else i
def registered_ids(c):
    ids=set(run(c,'select id from srg_cameras where store_id=:s',s=g.store_id).scalars())
    active=live_selection.get(c,g.store_id)
    return set(sorted(ids)[:live_selection.LIMIT]) if active is None else ids & active
def edge_selected():
    with db.connect() as c:return live_selection.edge(c,g.store_id)
def value(v,n=120): return str(v or '').strip()[:n]
def valid(v): return isinstance(v,str) and bool(re.fullmatch('[A-Za-z0-9_-]{1,64}',v))
@app.before_request
def guard():
    if not hosted and req.host.split(':')[0] not in ('127.0.0.1','localhost'): abort(403)
    if req.endpoint=='video_test_worker':return
    if req.endpoint in ('register','ingest','ingest_batch','push','rtc_poll','rtc_answer_post','rtc_stop','select_live_cameras','ai_device_config','ai_telemetry','ai_incident'):
        a=req.headers.get('Authorization','')
        if not a.startswith('Bearer ') or len(a)>256:abort(401)
        with db.connect() as c:
            row=one(c,"select id from srg_store where token_hash=:t and token_hash<>''"+('' if hosted else ' and id=1'),t=digest(a[7:].encode()))
        if not row:abort(401)
        g.store_id=row.id
        return
    g.store_id=session.get('store_id')
    if not isinstance(g.store_id,int) or (not hosted and g.store_id!=1):g.store_id=None
    if g.store_id is not None:
        with db.connect() as c:
            if not store(c):g.store_id=None;session.clear()
    if req.endpoint=='footage_upload':
        if not g.store_id:abort(401)
        if req.headers.get('X-SRG')!='1' or req.mimetype!='multipart/form-data':abort(403)
        req.max_content_length=monitoring.MAX+1024*1024
        return
    if req.method=='POST' and (not req.is_json or req.headers.get('X-SRG')!='1'): abort(403)
    if req.endpoint not in ('index','static','auth','state','health','service_worker') and not g.store_id:abort(401)
@app.after_request
def headers(r):
    r.headers.update({'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY','Content-Security-Policy':"default-src 'self'; img-src 'self' data:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"})
    return r
@app.get('/')
def index(): return send_file(BASE/'static/index.html')
@app.get('/sw.js')
def service_worker():
    r=send_file(BASE/'static/sw.js',mimetype='application/javascript')
    r.headers['Service-Worker-Allowed']='/'
    return r
@app.get('/health')
def health(): return {'ok':True}
@app.post('/auth')
def auth():
    d=req.get_json(silent=True)
    if not isinstance(d,dict):abort(400)
    if d.get('logout'):
        with db.begin() as c:mobile_push.revoke_device(c,mobile_push.device_cookie(req))
        session.clear()
        r=jsonify(ok=True);r.delete_cookie(mobile_push.COOKIE,path='/',secure=hosted,httponly=True,samesite='Strict')
        return r
    e=d.get('email','');p=d.get('password','')
    if not isinstance(e,str) or not isinstance(p,str) or len(e)>254 or len(p)>256:abort(400)
    e=e.strip().lower()
    # The per-process limiter protects password hashing and account creation.
    now=time.monotonic()
    with auth_lock:
        while attempts and now-attempts[0]>60:attempts.popleft()
        if len(attempts)>=32:abort(429)
        attempts.append(now)
    signup=d.get('signup') is True and hosted
    try:
        with db.begin() as c:
            first=not hosted and not store(c,1) and d.get('setup') is True
            if signup or first:
                name=d.get('store','')
                if not isinstance(name,str) or not 1<=len(name.strip())<=120 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',e) or not 12<=len(p)<=256:
                    return {'error':'Enter a store name, valid email and password with at least 12 characters.'},400
                if d.get('confirm')!=p:return {'error':'Passwords do not match.'},400
                sid=secrets.randbelow(2147483645)+2 if signup else 1
                run(c,"insert into srg_store(id,store,email,password_hash,token_hash,notify,email_verified) values(:i,:s,:e,:p,'',1,:v)",i=sid,s=name.strip(),e=e,p=generate_password_hash(p),v=int(first))
            else:
                row=one(c,'select * from srg_store where lower(email)=:e'+('' if hosted else ' and id=1'),e=e)
                if not row or not check_password_hash(row.password_hash,p):abort(401)
                sid=row.id
            mobile_push.revoke_device(c,mobile_push.device_cookie(req),except_store=sid)
    except IntegrityError:
        return {'error':'Unable to create this account. Try signing in or use a different email.'},409
    session.clear(); session['owner']=True;session['store_id']=sid;session.permanent=True
    return {}
@app.get('/state')
def state():
    with db.connect() as c:
        if not g.store_id:return {'setup':not hosted and not bool(store(c,1)), 'signup':hosted,'hosted':hosted}
        r=store(c)
        cams=[]
        active=registered_ids(c)
        for m in run(c,'select id,name,zone from srg_cameras where store_id=:s order by name',s=g.store_id).mappings():
            if m.id not in active:continue
            ts=frames.get(frame_key(m.id),(0,))[0]
            cams.append(dict(m,analysis={'mode':'off','zones':{},'info':'Analysis on shop computer','warnings':[],'processed':0} if hosted else monitoring.camera_info(m.id),online=(time.time()-ts<15 or (hosted and rtc_available(g.store_id,m.id))),ts=ts))
        events=[owner_view(dict(x)) for x in run(c,'select id,kind,title,details,source,risk,created,status,notes from srg_events where store_id=:s order by created desc limit 2000',s=g.store_id).mappings()]
        return dict(hosted=hosted,store=r.store,email=r.email,notify=r.notify,db='PostgreSQL' if pg else 'Local SQLite',cams=cams,events=events,paired=bool(r.token_hash),email_verified=bool(r.email_verified),mail=bool(r.email_verified and os.getenv('SMTP_HOST')))
@app.post('/manage')
def manage():
    d=req.json
    with db.begin() as c:
        if 'token' in d:
            t=secrets.token_urlsafe(32)
            run(c,'update srg_store set token_hash=:t where id=:sid',t=digest(t.encode()),sid=g.store_id)
            return {'token':t}
        if 'store' in d:
            run(c,'update srg_store set store=:s,notify=:n where id=:sid',s=value(d['store']) or 'My shop',n=int(bool(d['notify'])),sid=g.store_id)
        elif 'zone' in d:
            if not valid(d['id']):abort(400)
            run(c,'insert into srg_cameras(store_id,id,name,zone) values(:sid,:i,:n,:z) on conflict(store_id,id) do update set name=:n,zone=:z',sid=g.store_id,i=d['id'],n=value(d['name']) or d['id'],z=value(d['zone']))
        elif d.get('status') in ('New','Reviewing','Resolved','Dismissed'):
            run(c,'update srg_events set status=:s,notes=:n where id=:i and store_id=:sid',sid=g.store_id,s=d['status'],n=value(d['notes'],1500),i=d['id'])
        else:abort(400)
    return {}
@app.post('/api/live-cameras')
def select_live_cameras():
    obj=req.get_json(silent=True)
    arr=obj.get('cameras') if isinstance(obj,dict) else None
    if not isinstance(arr,list) or not 1<=len(arr)<=live_selection.LIMIT:return {'error':'Select one to five cameras.'},400
    if any(not isinstance(x,dict) or not valid(x.get('camera_id')) for x in arr):abort(400)
    ids={x['camera_id'] for x in arr}
    if len(ids)!=len(arr):abort(400)
    with db.begin() as c:
        live_selection.lock(c,g.store_id)
        for x in arr:
            i=x['camera_id']
            run(c,"insert into srg_cameras(store_id,id,name,zone) values(:sid,:i,:n,'') on conflict(store_id,id) do nothing",sid=g.store_id,i=i,n=value(x.get('display_name')) or i)
        live_selection.set_ids(c,g.store_id,ids)
    return {'ok':True,'limit':live_selection.LIMIT}

@app.post('/api/register')
def register():
    d=req.get_json(silent=True)
    i=d.get('camera_id','') if isinstance(d,dict) else ''
    if not valid(i):abort(400)
    with db.begin() as c:
        live_selection.lock(c,g.store_id)
        active=registered_ids(c)
        if live_selection.edge(c,g.store_id) and i not in active:return {'error':'Use the current connector to change active cameras.'},409
        if len(active | {i})>live_selection.LIMIT:return {'error':'Maximum five active cameras. Update connector or select a new camera set.'},409
        run(c,"insert into srg_cameras(store_id,id,name,zone) values(:sid,:i,:n,'') on conflict(store_id,id) do nothing",sid=g.store_id,i=i,n=value(d.get('display_name')) or i)
        live_selection.set_ids(c,g.store_id,active | {i},live_selection.edge(c,g.store_id))
    return {'ok':True}
@app.post('/api/ingest/<i>')
def ingest(i):
    with db.connect() as c:
        if i not in registered_ids(c):abort(404)
    try:
        im=Image.open(io.BytesIO(req.data))
        if im.format!='JPEG' or im.width*im.height>9000000:abort(400)
        # Validate/decode the JPEG once; camera connectors already encode JPEG.
        im.load()
        if im.width<=1280 and im.height<=720 and im.mode=='RGB':
            payload=req.data
        else:
            im.thumbnail((1280,720));b=io.BytesIO();im.convert('RGB').save(b,'JPEG',quality=84)
            payload=b.getvalue()
    except (OSError,ValueError):abort(400)
    frames[frame_key(i)]=(time.time(),payload)
    if not hosted and not edge_selected():monitoring.receive(i,*frames[i])
    return '',204
@app.post('/api/ingest-batch')
def ingest_batch():
    # One authenticated request and one camera registry read for the grid.
    obj=req.get_json(silent=True)
    batch=obj.get('frames') if isinstance(obj,dict) else None
    if not isinstance(batch,dict) or not 1<=len(batch)<=16:abort(400)
    if any(not isinstance(i,str) or not valid(i) for i in batch):abort(400)
    with db.connect() as c:
        registered=registered_ids(c)
    if not set(batch).issubset(registered):abort(404)
    decoded={}
    try:
        for i,encoded in batch.items():
            if not isinstance(encoded,str) or len(encoded)>2000000:abort(400)
            payload=base64.b64decode(encoded,validate=True)
            with Image.open(io.BytesIO(payload)) as im:
                if im.format!='JPEG' or im.width>1280 or im.height>720 or min(im.size)<16 or im.mode!='RGB':abort(400)
                im.load()
            decoded[i]=payload
    except (OSError,ValueError,binascii.Error):abort(400)
    stamp=time.time()
    for i,payload in decoded.items():
        frames[frame_key(i)]=(stamp,payload)
        if not hosted and not edge_selected():monitoring.receive(i,stamp,payload)
    return '',204

@app.post('/preview-batch')
def preview_batch():
    # The normal owner-session and CSRF checks apply. Only frames that
    # changed are returned, without waiting for detection.
    obj=req.get_json(silent=True)
    known=obj.get('known') if isinstance(obj,dict) else None
    if not isinstance(known,dict) or len(known)>16:abort(400)
    if any(not isinstance(i,str) or not valid(i) or not isinstance(v,str) or len(v)>64 for i,v in known.items()):abort(400)
    out={}
    with db.connect() as c:active=registered_ids(c)
    now=time.time()
    for i,seq in known.items():
        if i not in active:continue
        stamp,raw=frames.get(frame_key(i),(0,None))
        if raw is None or now-stamp>15:continue
        marker=str(stamp)
        if marker!=seq:
            out[i]={'seq':marker,'jpeg':base64.b64encode(raw).decode('ascii')}
    return {'frames':out,'transport':'batch-v2'}

@app.get('/frame/<i>')
def frame(i):
    with db.connect() as c:
        if i not in registered_ids(c):abort(404)
    t,b=frames.get(frame_key(i),(0,None))
    if time.time()-t>15:abort(404)
    return Response(b if hosted or edge_selected() else monitoring.preview(i,b),mimetype='image/jpeg')
def mail(address,count,summary=None):
    try:
        msg=EmailMessage()
        msg['Subject']='SmartRetailGuard • '+(summary['title'] if summary else 'New activity for review')
        msg['From']=os.environ['SMTP_USER'];msg['To']=address
        body=(f"{summary['risk']} · {summary['source']}\n{summary['details']}" if summary else f'{count} new alerts.')
        msg.set_content(body+'\nSign in to review the footage before taking action.')
        with smtplib.SMTP_SSL(os.environ['SMTP_HOST'],int(os.getenv('SMTP_PORT','465')),context=ssl.create_default_context(),timeout=15) as smtp:
            smtp.login(os.environ['SMTP_USER'],os.environ['SMTP_PASSWORD']);smtp.send_message(msg)
    except Exception:app.logger.warning('Email delivery failed. Check SMTP configuration.')
@app.post('/api/events')
def push():return import_report()
@app.post('/import')
def import_report():
    d=req.json
    if not isinstance(d,dict):abort(400)
    items=d.get('events')
    if not isinstance(items,list) or len(items)>2000:abort(400)
    src=value(d.get('camera_id') or str(d.get('source_video','')).replace(chr(92),'/').split('/')[-1]) or 'Unassigned'
    count=0;new_events=[]
    with db.begin() as c:
        for j,e in enumerate(items):
            if not isinstance(e,dict):abort(400)
            cash='behaviour' not in e and ('event_type' in e or 'label' in e)
            title=value(e.get('label') or e.get('behaviour') or e.get('event_type'))
            if not title:abort(400)
            kind='Cashier' if cash else 'Shop floor'
            sec=e.get('video_seconds',e.get('time_s'))
            detail=' · '.join(str(x) for x in (e.get('reason') or e.get('details'),e.get('method'),f'{sec}s' if sec!=None else '',f"Track {e['track_id']}" if e.get('track_id')!=None else '',f"{e['points']} points" if 'points' in e else '') if x)
            key=digest(json.dumps([src,str(d.get('source_video','')).replace(chr(92),'/').split('/')[-1],e],sort_keys=True).encode())
            risk='Priority' if e.get('priority')==True or (not cash and ('THRESHOLD' in str(e.get('event_type')) or '100DOH' in str(e.get('method')))) else 'Review'
            added=run(c,"insert into srg_events(store_id,id,kind,title,details,source,risk,created,status,notes) values(:sid,:i,:k,:t,:d,:a,:r,:c,'New','') on conflict(store_id,id) do nothing",sid=g.store_id,i=key,k=kind,t=title,d=value(detail,1500),a=src,r=risk,c=time.time(),).rowcount
            if added:
                count+=added;new_events.append({'id':key,'kind':kind})
        r=store(c)
        mobile_push.enqueue_alerts(c,g.store_id,new_events)
    if count and r.notify and r.email_verified and os.getenv('SMTP_HOST'):threading.Thread(target=mail,args=(r.email,count),daemon=True).start()
    return {'added':count}
@app.get('/download')
def download():return send_file(BASE/'Connector.zip',as_attachment=True)
def publish_event(key,source,kind,title,rank,detail,stamp):
    with db.begin() as c:
        run(c,"insert into srg_events(store_id,id,kind,title,details,source,risk,created,status,notes) values(1,:i,:k,:t,:d,:a,:r,:c,'New','')",i=key,k=kind,t=title,d=value(detail,1500),a=source,r=rank,c=stamp)
        r=store(c,1)
        mobile_push.enqueue_alerts(c,1,[{'id':key,'kind':kind}])
    if r and r.notify and r.email_verified and os.getenv('SMTP_HOST'):
        threading.Thread(target=mail,args=(r.email,1,owner_view(dict(kind=kind,title=title,risk=rank,source=source,details=detail))),daemon=True).start()

def ai_mail(address,count):
    if os.getenv('SMTP_HOST'):
        threading.Thread(target=mail,args=(address,count),daemon=True).start()
ai_live.install(app,db,mobile_push.enqueue_alerts,ai_mail)
if not hosted:monitoring.install(app,publish_event,frames)
from rtc_server import install as install_rtc
def rtc_registered():
    with db.connect() as c:
        return registered_ids(c)
rtc_available=install_rtc(app, hosted, rtc_registered)
mobile_push.install(app,db,hosted,push_config)
video_tests.install(app,db,hosted)
if __name__=='__main__':
    import webbrowser,waitress
    if hosted:mobile_push.start_worker(db,push_config,frames)
    if not hosted:threading.Timer(1,lambda:webbrowser.open('http://127.0.0.1:8766')).start()
    waitress.serve(app,host='0.0.0.0' if hosted else '127.0.0.1',port=int(os.getenv('PORT','8766')),threads=12)
