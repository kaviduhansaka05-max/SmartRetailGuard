"""Temporary-database tests. No production database, credentials or external push calls."""
import json, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import serialization
from sqlalchemy import text
from push_notifications import b64, hashstr
from test_tenant_isolation import create_old_db, copy_test_source

ROOT=Path(__file__).resolve().parent

def private_key():return b64(ec.generate_private_key(ec.SECP256R1()).private_numbers().private_value.to_bytes(32,'big'))

def subscription(url):
    pub=ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(serialization.Encoding.X962,serialization.PublicFormat.UncompressedPoint)
    return {'endpoint':url,'keys':{'p256dh':b64(pub),'auth':b64(os.urandom(16))}}


def exercise():
    import app as server
    import push_notifications as push
    import requests
    from requests import Response
    app=server.app;app.testing=True;db=server.db;config=server.push_config
    assert config and len(config['public'])==87
    A,A2,B,guest=app.test_client(),app.test_client(),app.test_client(),app.test_client()
    def post(c,path,d,token=None):
        h={'X-SRG':'1'} if not token else {'Authorization':'Bearer '+token}
        return c.post(path,json=d,headers=h,base_url='https://localhost')
    def get(c,path):return c.get(path,base_url='https://localhost')
    def login(c,email,pwd):return post(c,'/auth',{'email':email,'password':pwd})
    def state(c):return post(c,'/push/status',{}).json
    default={'shopfloor':True,'cashier':True,'offline':True}
    def subscribe(c,sub,prefs=default):return post(c,'/push/subscribe',{'subscription':sub,'preferences':prefs})
    def jobs():
        with db.connect() as c:return list(c.execute(text('SELECT * FROM srg_push_jobs ORDER BY created,id')).mappings())
    def all_devices():
        with db.connect() as c:return list(c.execute(text('SELECT * FROM srg_push_devices')).mappings())
    def assert_count(n):assert len(jobs())==n,[(j.category,j.status) for j in jobs()]
    assert get(guest,'/sw.js').status_code==200 and 'Service-Worker-Allowed' in get(guest,'/sw.js').headers
    assert get(guest,'/static/manifest.webmanifest').status_code==200
    assert post(guest,'/push/status',{}).status_code==401
    assert post(guest,'/push/test',{}).status_code==401
    assert login(A,'original@example.test','original-test-password').status_code==200
    assert login(A2,'original@example.test','original-test-password').status_code==200
    assert post(B,'/auth',dict(signup=True,store='Other store',email='other@example.test',password='other-test-password',confirm='other-test-password')).status_code==200
    assert A.post('/push/test',json={},base_url='https://localhost').status_code==403
    assert state(A)['configured'] and not state(A)['subscribed']
    a=subscription('https://fcm.googleapis.com/fcm/send/test-device-a-123456789')
    a2=subscription('https://updates.push.services.mozilla.com/wpush/v2/test-device-a2')
    b=subscription('https://web.push.apple.com/Q/test-device-b-123456789')
    for bad in ('https://127.0.0.1:443/internal','http://fcm.googleapis.com/fcm/send/a','https://fcm.googleapis.com.evil.example/path','https://fcm.googleapis.com@evil.example/path','https://fcm.googleapis.com:8443/fcm/send/a','https://fcm.googleapis.com\\@evil.example/path'):
        assert subscribe(A,subscription(bad)).status_code==400,bad
    broken=dict(a,keys={'p256dh':'abc','auth':'def'})
    assert subscribe(A,broken).status_code==400
    assert subscribe(A,a).status_code==200
    assert subscribe(A2,a2,dict(default,shopfloor=False)).status_code==200
    assert subscribe(B,b).status_code==200
    assert subscribe(B,a).status_code==409
    assert state(A)['endpoint_id']==hashstr(a['endpoint']) and state(B)['endpoint_id']==hashstr(b['endpoint'])
    assert 'endpoint' not in state(A) and 'private' not in state(A)
    assert_count(0) # Existing historical event is not pushed
    test=post(A,'/push/test',{});assert test.status_code==202
    assert post(A,'/push/test',{}).status_code==429
    assert_count(1);assert jobs()[0].device_id==hashstr(a['endpoint'])
    # Test real Web Push encoding and VAPID signing against a fake HTTP response.
    captured={}
    def fake_post(self,url,**kw):
        captured.update(url=url,**kw)
        r=Response();r.status_code=201;r._content=b'';r.reason='Created';return r
    with patch.object(requests.Session,'post',fake_post):
        assert push.dispatch_once(db,config)
    assert captured['url']==a['endpoint'] and captured['allow_redirects'] is False
    headers={k.lower():v for k,v in captured['headers'].items()}
    assert headers['content-encoding']=='aes128gcm' and headers['authorization'].startswith('vapid ')
    assert b'SmartRetailGuard' not in captured['data']
    assert state(A)['last_test']['status']=='accepted' and state(A2)['last_test'] is None and state(B)['last_test'] is None
    print('PASS: encrypted Web Push, VAPID, allowed provider, CSRF, per-device test')
    ta=post(A,'/manage',{'token':True}).json['token'];tb=post(B,'/manage',{'token':True}).json['token']
    event={'camera_id':'cam1','events':[{'behaviour':'SAM5 repeated bending','track_id':1},{'behaviour':'SAM10 item holding','track_id':2},{'label':'Drawer review','event_type':'CASH','track_id':3}]}
    assert post(guest,'/api/events',event,ta).json['added']==3
    assert post(guest,'/api/events',event,ta).json['added']==0
    assert_count(4) # test + A shopfloor + A and A2 cashier
    new=jobs()[1:];assert all(j.device_id!=hashstr(b['endpoint']) for j in new)
    assert sum(j.category=='shopfloor' for j in new)==1 and sum(j.category=='cashier' for j in new)==2
    assert post(guest,'/api/events',event,tb).json['added']==3
    assert_count(6)
    # A local publish_event callback is also wired to the durable queue.
    server.publish_event('a'*32,'cam1','Shop floor','Possible theft detected','Urgent','Review',time.time())
    assert_count(7)
    # Pause master notifications before dispatch: existing pending A jobs are cancelled.
    assert post(A,'/manage',{'store':'Original shop','notify':False}).status_code==200
    sent=[]
    def sender(cfg,row):sent.append((row.store_id,row.category));return 'accepted','Mock provider accepted'
    while push.dispatch_once(db,config,sender=sender):pass
    assert len(sent)==2 # only B's two queued real alerts
    assert all(j.status in ('accepted','cancelled') for j in jobs())
    assert post(A,'/manage',{'store':'Original shop','notify':True}).status_code==200
    # Offline notifications occur once, only for previously seen frames in this run.
    now=time.time();sid=next(d.store_id for d in all_devices() if d.id==hashstr(a['endpoint']))
    mon=push.CameraOfflineMonitor(db,{(sid,'cam1'):(now-70,b'')})
    assert mon.check(now)==2 and mon.check(now+5)==0
    mon.frames[sid,'cam1']=(now+5,b'');assert mon.check(now+6)==0
    assert mon.check(now+70)==2
    print('PASS: shop isolation, event deduplication, bulk grouping, local events, master preferences, camera outage once')
    # Queue retry persists; then a 410 invalidates the endpoint.
    n0=len(jobs());assert post(B,'/push/preferences',dict(default,offline=False)).status_code==200
    assert state(B)['preferences']['offline'] is False
    assert post(B,'/push/test',{}).status_code==202
    while push.dispatch_once(db,config,sender=lambda c,r:('retry','Provider unavailable') if r.category=='test' else ('accepted','Mock provider accepted')):pass
    jb=next(j for j in jobs() if j.device_id==hashstr(b['endpoint']) and j.category=='test')
    assert jb.status=='queued' and jb.attempts==1
    with db.begin() as c:c.execute(text('UPDATE srg_push_jobs SET due=:t WHERE id=:i'),{'t':time.time()-1,'i':jb.id})
    assert push.dispatch_once(db,config,sender=lambda c,r:('gone','Expired'))
    assert not state(B)['subscribed']
    # Logout only A, not A2; deleting subscription cascades queued jobs.
    assert post(A,'/auth',{'logout':True}).status_code==200
    assert post(A,'/push/status',{}).status_code==401 and state(A2)['subscribed']
    assert not any(d.id==hashstr(a['endpoint']) for d in all_devices())
    assert not any(j.device_id==hashstr(a['endpoint']) for j in jobs())
    assert post(A2,'/push/disable',{}).status_code==200 and not state(A2)['subscribed']
    # Signing into another shop on the same browser revokes that browser only.
    assert login(A,'original@example.test','original-test-password').status_code==200
    assert subscribe(A,a).status_code==200
    assert login(A,'other@example.test','other-test-password').status_code==200
    assert not state(A)['subscribed'] and not any(d.id==hashstr(a['endpoint']) for d in all_devices())
    print('PASS: retry, expired subscription, disable, logout, account-switch revocation')

if __name__=='__main__':
    if '--exercise' in sys.argv:exercise()
    else:
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);dest=root/'source';copy_test_source(dest)
            shutil.copy2(ROOT/'test_push_notifications.py',dest/'test_push_notifications.py')
            (dest/'static').mkdir()
            for f in ('sw.js','manifest.webmanifest'):shutil.copy2(ROOT/'static'/f,dest/'static'/f)
            url='sqlite:///'+str(root/'test.db');create_old_db(url)
            # Only this disposable test copy bypasses the production PostgreSQL requirement.
            p=dest/'app.py';s=p.read_text();target="if hosted and (not url.startswith('postgresql://') or len(os.getenv('SECRET_KEY',''))<32):"
            assert target in s;p.write_text(s.replace(target,"if hosted and len(os.getenv('SECRET_KEY',''))<32:"))
            env={**os.environ,'HOSTED':'1','DATABASE_URL':url,'SECRET_KEY':'temporary-fixture-only-1234567890123456789','VAPID_PRIVATE_KEY':private_key(),'VAPID_SUBJECT':'mailto:test@example.test','SMTP_HOST':''}
            subprocess.run([sys.executable,str(dest/'test_push_notifications.py'),'--exercise'],cwd=dest,env=env,check=True)
