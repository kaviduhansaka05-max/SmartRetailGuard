"""Authenticated, per-device Web Push. The durable queue contains no CCTV images.
Only the cloud process sends; local analysis can enqueue into the same database.
"""
import base64
import hashlib
import json
import logging
import os
import re
import secrets
import threading
import time
from urllib.parse import urlsplit
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

LOG = logging.getLogger('srg.push')
COOKIE = 'srg_push_device'
FLAGS = ('shopfloor', 'cashier', 'offline')
MAX_DEVICES = 12
TTL = 600


def run(conn, stmt, **kw):
    return conn.execute(text(stmt), kw)


def one(conn, stmt, **kw):
    return run(conn, stmt, **kw).mappings().first()


def hashstr(s):
    return hashlib.sha256(s.encode()).hexdigest()


def b64(data):
    return base64.urlsafe_b64encode(data).decode().rstrip('=')


def unb64(s):
    if not isinstance(s, str) or not re.fullmatch(r'[A-Za-z0-9_-]+={0,2}', s) or len(s) > 256:
        raise ValueError('invalid key')
    return base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))


def configure(hosted):
    """Return a validated config; missing/invalid secrets never break the website."""
    if not hosted:
        return None
    private = os.getenv('VAPID_PRIVATE_KEY', '').strip()
    subject = os.getenv('VAPID_SUBJECT', '').strip()
    if not private or not subject:
        return None
    try:
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives import serialization
        import pywebpush  # optional for local-only installations
        raw = unb64(private)
        if len(raw) != 32 or not re.fullmatch(r'mailto:[^\s@]+@[^\s@]+\.[^\s@]+', subject):
            raise ValueError('invalid VAPID configuration')
        key = ec.derive_private_key(int.from_bytes(raw, 'big'), ec.SECP256R1())
        public = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        return {'private': b64(raw), 'public': b64(public), 'subject': subject}
    except Exception:
        LOG.warning('Web Push configuration invalid. Check VAPID_PRIVATE_KEY, VAPID_SUBJECT and pywebpush.')
        return None


def upgrade_push(c, pg):
    # Called inside the existing startup schema transaction/advisory lock.
    run(c, '''CREATE TABLE IF NOT EXISTS srg_push_devices (
        id text primary key, store_id integer NOT NULL REFERENCES srg_store(id) ON DELETE CASCADE,
        device_id text NOT NULL UNIQUE, endpoint text NOT NULL, p256dh text NOT NULL, auth text NOT NULL,
        shopfloor integer NOT NULL DEFAULT 1, cashier integer NOT NULL DEFAULT 1,
        offline integer NOT NULL DEFAULT 1, updated double precision NOT NULL)''')
    run(c, '''CREATE TABLE IF NOT EXISTS srg_push_jobs (
        id text primary key, store_id integer NOT NULL REFERENCES srg_store(id) ON DELETE CASCADE,
        device_id text NOT NULL REFERENCES srg_push_devices(id) ON DELETE CASCADE,
        category text NOT NULL, payload text NOT NULL, status text NOT NULL,
        attempts integer NOT NULL DEFAULT 0, created double precision NOT NULL,
        due double precision NOT NULL, updated double precision NOT NULL, detail text NOT NULL DEFAULT '')''')
    run(c, 'CREATE INDEX IF NOT EXISTS srg_push_devices_store ON srg_push_devices(store_id)')
    run(c, 'CREATE INDEX IF NOT EXISTS srg_push_jobs_ready ON srg_push_jobs(status,due)')
    run(c, 'CREATE INDEX IF NOT EXISTS srg_push_jobs_device ON srg_push_jobs(device_id,created)')
    if pg:
        for table in ('srg_push_devices', 'srg_push_jobs'):
            run(c, f'ALTER TABLE {table} ENABLE ROW LEVEL SECURITY')
            run(c, f'REVOKE ALL ON {table} FROM PUBLIC')
            for role in ('anon', 'authenticated'):
                if one(c, 'SELECT rolname FROM pg_roles WHERE rolname=:r', r=role):
                    run(c, f'REVOKE ALL ON {table} FROM {role}')


def valid_endpoint(endpoint):
    """Only known browser push services; no arbitrary URL/host or redirects."""
    if not isinstance(endpoint, str) or not 30 <= len(endpoint) <= 2048 or any(ord(x) <= 32 or ord(x) >= 127 for x in endpoint):
        return False
    try:
        u = urlsplit(endpoint)
        if u.scheme != 'https' or u.username is not None or u.password is not None or u.port not in (None,443) or u.fragment or not u.path.startswith('/') or u.path == '/' or '\\' in endpoint:
            return False
        host = u.hostname or ''
        # These domains are controlled by browser push-service providers.
        return host in ('fcm.googleapis.com','updates.push.services.mozilla.com','web.push.apple.com') or host.endswith('.push.apple.com') or host.endswith('.notify.windows.com')
    except ValueError:
        return False


def validate_subscription(obj):
    if not isinstance(obj, dict) or not valid_endpoint(obj.get('endpoint')) or not isinstance(obj.get('keys'),dict):
        raise ValueError('Unsupported push subscription.')
    keys = obj['keys']
    pub, auth = unb64(keys.get('p256dh')), unb64(keys.get('auth'))
    if len(pub) != 65 or len(auth) != 16 or pub[0] != 4:
        raise ValueError('Invalid subscription keys.')
    from cryptography.hazmat.primitives.asymmetric import ec
    ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), pub)
    return obj['endpoint'], b64(pub), b64(auth)


def device_cookie(request):
    raw = request.cookies.get(COOKIE, '')
    return raw if re.fullmatch(r'[A-Za-z0-9_-]{43}', raw) else None


def revoke_device(c, cookie, except_store=None):
    if not cookie:
        return
    # Cookie is a random device capability; not a request-supplied store ID.
    stmt = 'DELETE FROM srg_push_devices WHERE device_id=:d'
    if except_store is not None:
        stmt += ' AND store_id<>:s'
    run(c, stmt, d=hashstr(cookie), s=except_store)


def set_cookie(response, cookie, hosted):
    response.set_cookie(COOKIE, cookie, max_age=31536000, httponly=True,
                        secure=hosted, samesite='Strict', path='/')
    return response


def current_device(c, sid, cookie):
    if not cookie:
        return None
    return one(c,'SELECT * FROM srg_push_devices WHERE store_id=:s AND device_id=:d', s=sid,d=hashstr(cookie))


def payload(category, count=1, event=None, tag=None):
    if category == 'test':
        title, body, view = 'SmartRetailGuard test notification', 'Your phone notification test is ready. Tap to open SmartRetailGuard.', 'settings'
    elif category == 'shopfloor':
        title, body, view = 'Theft-risk alert' if count==1 else f'{count} new theft-risk review cues', 'Open SmartRetailGuard to review the activity. This is not proof of theft.', 'alerts'
    elif category == 'cashier':
        title, body, view = 'Cashier anomaly alert' if count==1 else f'{count} new cashier review cues', 'Open SmartRetailGuard to review the checkout activity.', 'alerts'
    else:
        title, body, view = 'Camera feed interrupted' if count==1 else f'{count} camera feeds interrupted', 'Open live monitoring to check the connection.', 'cameras'
    url = '/?view=' + view
    if view == 'alerts' and isinstance(event,str) and re.fullmatch(r'[a-f0-9]{32,64}',event):
        url += '&event=' + event
    return {'title':title, 'body':body, 'url':url, 'tag':tag or secrets.token_hex(16)}


def enqueue_device(c, d, category, message, now=None):
    now = time.time() if now is None else now
    # Limit a device's outstanding queue; dashboard events remain in its DB.
    if category != 'test' and run(c,"SELECT count(*) FROM srg_push_jobs WHERE device_id=:d AND status IN ('queued','sending') AND created>:x",d=d.id,x=now-TTL).scalar() >= 50:
        return None
    job_id = secrets.token_hex(24)
    message = dict(message,tag='srg-'+job_id)
    run(c, '''INSERT INTO srg_push_jobs(id,store_id,device_id,category,payload,status,attempts,created,due,updated,detail)
        VALUES(:i,:s,:d,:c,:p,'queued',0,:t,:t,:t,'')''',
        i=job_id,s=d.store_id,d=d.id,c=category,p=json.dumps(message,separators=(',',':')),t=now)
    return job_id


def enqueue_alerts(c, sid, events):
    """Called in the same transaction as newly inserted incident records.
    Group large JSON imports per category to avoid notification storms.
    """
    if not events or not one(c,'SELECT id FROM srg_store WHERE id=:s AND notify=1',s=sid):
        return 0
    devices = list(run(c,'SELECT * FROM srg_push_devices WHERE store_id=:s',s=sid).mappings())
    queued=0
    for category,kind in (('shopfloor','Shop floor'),('cashier','Cashier')):
        matches = [x for x in events if x['kind']==kind]
        if not matches:
            continue
        msg=payload(category,len(matches),matches[0]['id'] if len(matches)==1 else None)
        for d in devices:
            if d[category] and enqueue_device(c,d,category,msg):queued+=1
    return queued


def enqueue_offline(c, sid, count):
    if not one(c,'SELECT id FROM srg_store WHERE id=:s AND notify=1',s=sid):return 0
    return sum(bool(enqueue_device(c,d,'offline',payload('offline',count))) for d in run(c,'SELECT * FROM srg_push_devices WHERE store_id=:s AND offline=1',s=sid).mappings())


def install(app, db, hosted, config):
    from flask import request, g, jsonify, abort

    @app.post('/push/status')
    def push_status():
        cookie = device_cookie(request) or secrets.token_urlsafe(32)
        with db.connect() as c:
            d=current_device(c,g.store_id,cookie)
            last=None
            if d:
                last=one(c,"SELECT id,status,detail,updated FROM srg_push_jobs WHERE store_id=:s AND device_id=:d AND category='test' ORDER BY created DESC LIMIT 1",s=g.store_id,d=d.id)
        return set_cookie(jsonify(configured=bool(config),public_key=config['public'] if config else None,
            subscribed=bool(d), endpoint_id=d.id if d else None,
            preferences={f:bool(d[f]) for f in FLAGS} if d else {f:True for f in FLAGS},
            last_test=dict(last) if last else None),cookie,hosted)

    @app.post('/push/subscribe')
    def push_subscribe():
        if not config:return {'error':'Mobile push is not configured on this server.'},503
        obj=request.get_json(silent=True)
        if not isinstance(obj,dict):abort(400)
        try:
            endpoint,public,auth=validate_subscription(obj.get('subscription'))
        except (ValueError,TypeError):return {'error':'Unsupported or invalid browser subscription.'},400
        prefs=obj.get('preferences')
        if not isinstance(prefs,dict) or any(type(prefs.get(f)) is not bool for f in FLAGS):abort(400)
        cookie=device_cookie(request) or secrets.token_urlsafe(32)
        sid=g.store_id; ident=hashstr(endpoint); dev=hashstr(cookie); now=time.time()
        try:
            with db.begin() as c:
                # Serialize first subscriptions for a shop on PostgreSQL.
                if c.dialect.name=='postgresql':run(c,'SELECT id FROM srg_store WHERE id=:s FOR UPDATE',s=sid)
                existing=one(c,'SELECT store_id,device_id FROM srg_push_devices WHERE id=:i',i=ident)
                if existing and existing.store_id!=sid:
                    return {'error':'This browser subscription belongs to another account. Disable and re-enable it.'},409
                previous=one(c,'SELECT id,store_id FROM srg_push_devices WHERE device_id=:d',d=dev)
                if not existing and (not previous or previous.store_id!=sid) and run(c,'SELECT count(*) FROM srg_push_devices WHERE store_id=:s',s=sid).scalar()>=MAX_DEVICES:
                    return {'error':'This shop has reached its device limit.'},409
                if previous and previous.id!=ident:
                    run(c,'DELETE FROM srg_push_devices WHERE device_id=:d',d=dev)
                if existing:
                    run(c,'''UPDATE srg_push_devices SET device_id=:d,endpoint=:e,p256dh=:p,auth=:a,
                        shopfloor=:f,cashier=:c,offline=:o,updated=:t WHERE id=:i AND store_id=:s''',
                        d=dev,e=endpoint,p=public,a=auth,f=int(prefs['shopfloor']),c=int(prefs['cashier']),o=int(prefs['offline']),t=now,i=ident,s=sid)
                else:
                    run(c,'''INSERT INTO srg_push_devices(id,store_id,device_id,endpoint,p256dh,auth,shopfloor,cashier,offline,updated)
                        VALUES(:i,:s,:d,:e,:p,:a,:f,:c,:o,:t)''',i=ident,s=sid,d=dev,e=endpoint,p=public,a=auth,f=int(prefs['shopfloor']),c=int(prefs['cashier']),o=int(prefs['offline']),t=now)
        except IntegrityError:
            return {'error':'Subscription changed. Refresh and try again.'},409
        return set_cookie(jsonify(ok=True),cookie,hosted)

    @app.post('/push/disable')
    def push_disable():
        with db.begin() as c:
            d=current_device(c,g.store_id,device_cookie(request))
            if d:run(c,'DELETE FROM srg_push_devices WHERE id=:i AND store_id=:s',i=d.id,s=g.store_id)
        return {'ok':True}

    @app.post('/push/preferences')
    def push_preferences():
        obj=request.get_json(silent=True)
        if not isinstance(obj,dict) or any(type(obj.get(f)) is not bool for f in FLAGS):abort(400)
        with db.begin() as c:
            d=current_device(c,g.store_id,device_cookie(request))
            if not d:abort(404)
            run(c,'UPDATE srg_push_devices SET shopfloor=:f,cashier=:c,offline=:o,updated=:t WHERE id=:i AND store_id=:s',
                f=int(obj['shopfloor']),c=int(obj['cashier']),o=int(obj['offline']),t=time.time(),i=d.id,s=g.store_id)
        return {'ok':True}

    @app.post('/push/test')
    def push_test():
        if not config:return {'error':'Mobile push is not configured on this server.'},503
        now=time.time()
        with db.begin() as c:
            d=current_device(c,g.store_id,device_cookie(request))
            if not d:return {'error':'Enable notifications on this device first.'},409
            if c.dialect.name=='postgresql':run(c,'SELECT id FROM srg_push_devices WHERE id=:i FOR UPDATE',i=d.id)
            if one(c,"SELECT id FROM srg_push_jobs WHERE device_id=:d AND category='test' AND created>:t",d=d.id,t=now-20):
                return {'error':'Please wait 20 seconds before sending another test.'},429
            job=enqueue_device(c,d,'test',payload('test'),now)
        return {'queued':True,'id':job},202


def send_web_push(config, row):
    """Return delivery status: accepted, gone, retry or failed (no raw secrets in logs)."""
    if not valid_endpoint(row.endpoint):return 'failed','Unsupported provider'
    import requests
    from pywebpush import webpush, WebPushException
    class NoRedirectSession(requests.Session):
        def post(self,url,**kwargs):
            kwargs['allow_redirects']=False
            return super().post(url,**kwargs)
    try:
        with NoRedirectSession() as http:
            response=webpush(subscription_info={'endpoint':row.endpoint,'keys':{'p256dh':row.p256dh,'auth':row.auth}},
                data=row.payload,vapid_private_key=config['private'],vapid_claims={'sub':config['subject']},
                ttl=max(1,min(TTL,int(row.created+TTL-time.time()))),headers={'Urgency':'high'},timeout=8,requests_session=http)
        code=response.status_code
        if 200<=code<300:return 'accepted',f'Provider accepted ({code})'
    except WebPushException as e:
        code=e.response.status_code if e.response is not None else 0
    except (requests.RequestException, OSError):return 'retry','Network error'
    except Exception:return 'failed','Could not encode notification'
    if 200<=code<300:return 'accepted',f'Provider accepted ({code})'
    if code in (404,410):return 'gone',f'Subscription expired ({code})'
    if code==0 or code==429 or code>=500:return 'retry',f'Provider unavailable ({code})'
    return 'failed',f'Provider rejected ({code}); re-enable notifications or check VAPID settings'


def dispatch_once(db, config, sender=send_web_push, now=None):
    """Claim a durable delivery; reclaim expired leases after a server restart."""
    if not config:return False
    now=time.time() if now is None else now
    with db.begin() as c:
        run(c,"UPDATE srg_push_jobs SET status='expired',detail='Delivery window expired',updated=:n WHERE status IN ('queued','sending') AND created<=:x",n=now,x=now-TTL)
        stmt="SELECT id FROM srg_push_jobs WHERE status IN ('queued','sending') AND due<=:n AND created>:x ORDER BY created LIMIT 1"
        if c.dialect.name=='postgresql':stmt+=' FOR UPDATE SKIP LOCKED'
        candidate=one(c,stmt,n=now,x=now-TTL)
        if not candidate:return False
        result=run(c,"UPDATE srg_push_jobs SET status='sending',attempts=attempts+1,due=:lease,updated=:n WHERE id=:i AND status IN ('queued','sending') AND due<=:n",lease=now+90,n=now,i=candidate.id)
        if result.rowcount!=1:return True
        row=one(c,'''SELECT j.*,d.endpoint,d.p256dh,d.auth,d.shopfloor,d.cashier,d.offline,s.notify
            FROM srg_push_jobs j JOIN srg_push_devices d ON d.id=j.device_id AND d.store_id=j.store_id
            JOIN srg_store s ON s.id=j.store_id WHERE j.id=:i''',i=candidate.id)
        if not row:return True
        if row.category!='test' and (not row.notify or not row[row.category]):
            run(c,"UPDATE srg_push_jobs SET status='cancelled',detail='Notifications disabled',updated=:n WHERE id=:i",n=now,i=row.id)
            return True
    # Never keep a database transaction open during a network request.
    # A device could explicitly revoke during this short in-flight request.
    status,detail=sender(config,row)
    finished=time.time()
    with db.begin() as c:
        if status=='gone':
            # Expired push endpoints are never retried. Cascading removes their jobs.
            run(c,'DELETE FROM srg_push_devices WHERE id=:d AND store_id=:s',d=row.device_id,s=row.store_id)
        elif status=='retry' and row.attempts<3 and finished+30<row.created+TTL:
            run(c,"UPDATE srg_push_jobs SET status='queued',due=:due,updated=:u,detail=:d WHERE id=:i AND attempts=:a",due=finished+30*row.attempts,u=finished,d=detail,i=row.id,a=row.attempts)
        else:
            run(c,"UPDATE srg_push_jobs SET status=:v,updated=:u,detail=:d WHERE id=:i AND attempts=:a",v='accepted' if status=='accepted' else 'failed',u=finished,d=detail,i=row.id,a=row.attempts)
    LOG.info('Push %s: %s',row.category,status)
    return True


class CameraOfflineMonitor:
    """Only alert after a feed was seen during this server run; one alert per outage."""
    def __init__(self, db, frames, delay=60):
        self.db=db;self.frames=frames;self.delay=delay;self.reported={}

    def check(self, now=None):
        now=time.time() if now is None else now
        offline={}
        for (sid,camera),(stamp,_) in self.frames.copy().items():
            key=(sid,camera)
            if now-stamp<self.delay:
                self.reported.pop(key,None)
            elif self.reported.get(key)!=stamp:
                offline.setdefault(sid,[]).append((key,stamp))
        if not offline:return 0
        queued=0
        with self.db.begin() as c:
            for sid,items in offline.items():
                queued+=enqueue_offline(c,sid,len(items))
        for items in offline.values():
            for key,stamp in items:self.reported[key]=stamp
        return queued


def start_worker(db, config, frames):
    if not config:
        LOG.info('Web Push disabled until VAPID settings are provided.')
        return
    def deliver():
        last_cleanup=0
        while True:
            try:
                now=time.time()
                if now-last_cleanup>3600:
                    with db.begin() as c:
                        run(c,'DELETE FROM srg_push_jobs WHERE created<:x',x=now-7*86400)
                    last_cleanup=now
                if not dispatch_once(db,config):time.sleep(1.5)
            except Exception:
                LOG.warning('Push worker encountered an error; retrying.')
                time.sleep(5)
    def watch():
        monitor=CameraOfflineMonitor(db,frames)
        while True:
            try:monitor.check()
            except Exception:LOG.warning('Camera offline check failed; retrying.')
            time.sleep(5)
    threading.Thread(target=deliver,name='srg-push',daemon=True).start()
    threading.Thread(target=watch,name='srg-offline',daemon=True).start()
