"""Backend tests: separate stores, separate live tables, real push queue and scope."""
import json,time,os
from flask import Flask,g,request,abort
from sqlalchemy import create_engine,text
from video_tests import install,upgrade
from push_notifications import upgrade_push
from video_metrics import Metrics

db=create_engine('sqlite://')
with db.begin() as c:
    c.execute(text('CREATE TABLE srg_store(id integer PRIMARY KEY,notify integer)'))
    c.execute(text('INSERT INTO srg_store VALUES (1,1),(2,1)'))
    c.execute(text('CREATE TABLE srg_events(id text PRIMARY KEY)'))
    upgrade_push(c,False);upgrade(c,False);upgrade(c,False)
    for i in (1,2):
        c.execute(text("INSERT INTO srg_push_devices(id,store_id,device_id,endpoint,p256dh,auth,shopfloor,cashier,offline,updated) VALUES(:i,:s,:i,:i,'x','x',1,1,1,0)"),{'i':str(i),'s':i})
app=Flask(__name__)
@app.before_request
def guard():
    if request.endpoint=='video_test_worker':return
    if request.headers.get('X-Test-Store') not in ('1','2'):abort(401)
    g.store_id=int(request.headers['X-Test-Store'])
install(app,db,True)
a=app.test_client()
def user(path,d=None,s=1):
    return a.get(path,headers={'X-Test-Store':str(s)}) if d is None else a.post(path,json=d,headers={'X-Test-Store':str(s)})
assert a.post('/video-tests/create',json={}).status_code==401
d=user('/video-tests/create',{}).json
key=d['id'];ticket=d['ticket']
def worker(data,token=ticket,k=key):
    return a.post('/api/video-tests/'+k,json=data,headers={'Authorization':'Test '+token})
assert worker({'action':'begin','mode':'shop'},'x'*43).status_code==401
assert worker({'action':'begin','mode':'shop'}).status_code==200
assert worker({'action':'begin','mode':'shop'}).status_code==409
assert user('/video-tests/list',s=2).json=={'runs':[]}
assert user('/video-tests/cancel',{'id':key},s=2).status_code==200
event={'id':'a'*32,'kind':'Shop floor','title':'Possible theft detected','risk':'Urgent','details':'Review required','seconds':3.5}
assert worker({'action':'update','progress':4,'events':[event]}).json=={'added':1,'queued':1,'total':1}
assert worker({'action':'update','progress':5,'events':[event]}).json=={'added':0,'queued':0,'total':1}
assert worker({'action':'update','progress':5,'events':[dict(event,kind='Cashier')]}).status_code==400
with db.connect() as c:
    assert c.execute(text('SELECT count(*) FROM srg_events')).scalar()==0
    jobs=c.execute(text('SELECT * FROM srg_push_jobs')).mappings().all()
    assert len(jobs)==1 and jobs[0].store_id==1
    payload=json.loads(jobs[0].payload)
    assert payload['title'].startswith('TEST') and payload['url']=='/?view=video-tests'
assert worker({'action':'completed','summary':{'frames':80}}).status_code==200
assert worker({'action':'update','events':[event]}).status_code==401
assert user('/video-tests/list').json['runs'][0]['phase']=='completed'
assert len(user('/video-tests/list').json['runs'][0]['events'])==1
d=user('/video-tests/create',{}).json
assert user('/video-tests/cancel',{'id':d['id']}).status_code==200
assert worker({'action':'begin','mode':'both'},d['ticket'],d['id']).status_code==401
m=Metrics({'entrance':[0,0,1,1],'queue':[0,0,1,1]},'down')
for t,y in enumerate((.2,.5,.8,.5,.2)):m.observe([(7,.5,y)],t*.25)
r=m.report()
assert r['entries']==1 and r['exits']==1 and r['avg_people']==1 and r['peak_people']==1
print('PASS: account isolation, scoped capability, event deduplication, TEST push queue, separate live data, cancellation, crossing count')
