"""Regression tests on temporary SQLite, with hosted routing enabled in an isolated module.
The production PostgreSQL requirement is NOT disabled by any runtime setting.
Run: python test_tenant_isolation.py
"""
import os, sys, tempfile, shutil, subprocess
from pathlib import Path
from sqlalchemy import create_engine, text, inspect
from tenant_schema import upgrade
from werkzeug.security import generate_password_hash

ROOT=Path(__file__).resolve().parent
OLD='''CREATE TABLE srg_store (id integer primary key,store text not null,email text not null,password_hash text not null,token_hash text not null,notify integer not null);
CREATE TABLE srg_cameras (id text primary key,name text not null,zone text not null);
CREATE TABLE srg_events (id text primary key,kind text not null,title text not null,details text not null,source text not null,risk text not null,created double precision not null,status text not null,notes text not null);'''

def create_old_db(url):
    engine=create_engine(url)
    with engine.begin() as c:
        for q in OLD.split(';'):
            if q.strip():c.execute(text(q))
        c.execute(text("insert into srg_store values(1,'Original shop','original@example.test',:p,'',1)"),{'p':generate_password_hash('original-test-password')})
        c.execute(text("insert into srg_cameras values('cam1','Original camera','Aisle')"))
        c.execute(text("insert into srg_events values('existing','Cashier','Existing event','','cam1','Review',1,'New','')"))
    engine.dispose()

def copy_test_source(dest):
    dest.mkdir()
    for name in ('app.py','ai_live.py','live_selection.py','tenant_schema.py','monitoring.py','vision.py','model_paths.py','rtc_server.py','push_notifications.py','video_tests.py','schema.sql','test_tenant_isolation.py'):
        shutil.copy2(ROOT/name,dest/name)
    (dest/'detectors').mkdir()
    for f in (ROOT/'detectors').glob('*.py'):shutil.copy2(f,dest/'detectors'/f.name)

def exercise():
    import app as server
    import base64, io
    from PIL import Image
    app=server.app
    app.testing=True
    A,B,guest=app.test_client(),app.test_client(),app.test_client()
    def post(c,path,d,token=None):
        h={'X-SRG':'1'} if not token else {'Authorization':'Bearer '+token}
        return c.post(path,json=d,headers=h,base_url='https://localhost')
    def get(c,path):return c.get(path,base_url='https://localhost')
    def state(c):return get(c,'/state').json
    def signup(c,email):return post(c,'/auth',dict(signup=True,store='New shop',email=email,password='new-test-password-123',confirm='new-test-password-123'))
    assert state(guest)['signup'] and 'cams' not in state(guest)
    assert get(guest,'/frame/cam1').status_code==401
    assert post(A,'/auth',dict(email='original@example.test',password='original-test-password')).status_code==200
    assert state(A)['store']=='Original shop' and state(A)['email_verified']
    assert state(A)['cams'][0]['name']=='Original camera' and state(A)['events'][0]['id']=='existing'
    assert signup(B,'new@example.test').status_code==200
    assert not state(B)['cams'] and not state(B)['events'] and not state(B)['email_verified']
    assert signup(guest,'new@example.test').status_code==409
    assert post(guest,'/auth',dict(signup=True,store='X',email='x@example.test',password='short',confirm='short')).status_code==400
    ta=post(A,'/manage',{'token':True}).json['token'];tb=post(B,'/manage',{'token':True}).json['token']
    assert ta!=tb
    assert post(guest,'/api/register',{'camera_id':'cam1'}).status_code==401
    assert post(guest,'/api/register',{'camera_id':'cam1','display_name':'New camera'},tb).status_code==200
    assert state(A)['cams'][0]['name']=='Original camera' and state(B)['cams'][0]['name']=='New camera'
    def img(color):
        b=io.BytesIO();Image.new('RGB',(48,48),color).save(b,'JPEG');return b.getvalue()
    a,b=img('red'),img('blue')
    def feed(token,raw):return post(guest,'/api/ingest-batch',{'frames':{'cam1':base64.b64encode(raw).decode()}},token)
    assert feed(ta,a).status_code==204 and feed(tb,b).status_code==204
    assert get(A,'/frame/cam1').data==a and get(B,'/frame/cam1').data==b
    assert base64.b64decode(post(B,'/preview-batch',{'known':{'cam1':''}}).json['frames']['cam1']['jpeg'])==b
    assert post(B,'/manage',{'status':'Resolved','id':'existing','notes':'Not your event'}).status_code==200
    assert state(A)['events'][0]['status']=='New'
    event={'camera_id':'cam1','events':[{'label':'Cash review'}]}
    assert post(guest,'/api/events',event,tb).json['added']==1
    assert post(guest,'/api/events',event,ta).json['added']==1
    assert len(state(A)['events'])==2 and len(state(B)['events'])==1
    offer='v=0\r\nm=video 9 UDP/TLS/RTP/SAVPF 96\r\na=recvonly\r\n'
    ca,cb='connector-one-test-id','connector-two-test-id'
    assert post(guest,'/api/rtc/poll',{'cameras':['cam1'],'connector':ca},ta).status_code==200
    assert post(A,'/rtc/status',{}).json['available']==['cam1']
    assert post(B,'/rtc/status',{}).json['available']==[]
    sid=post(A,'/rtc/offer',{'camera':'cam1','sdp':offer}).json['id']
    assert post(B,'/rtc/answer',{'id':sid}).json['status']=='expired'
    assert post(guest,'/api/rtc/poll', {'cameras':['cam1'],'connector':cb},tb).json['offers']==[]
    assert post(B,'/rtc/close',{'id':sid}).status_code==200
    assert post(A,'/rtc/answer',{'id':sid}).json['status']=='pending'
    assert post(guest,'/api/rtc/poll', {'cameras':['cam1'],'connector':ca},ta).json['offers'][0]['id']==sid
    assert post(guest,'/api/rtc/answer',{'id':sid,'connector':ca,'failed':True},tb).status_code==404
    assert post(guest,'/api/rtc/answer',{'id':sid,'connector':ca,'failed':True},ta).status_code==200
    assert get(A,'/evidence/'+'a'*32).status_code==404
    assert post(A,'/auth',{'logout':True}).status_code==200
    assert get(A,'/frame/cam1').status_code==401
    assert post(B,'/manage',{'token':True}).status_code==200
    assert feed(tb,b).status_code==401
    print('PASS: legacy data retained, public registration, duplicate login, token rotation, camera/frame/event and WebRTC isolation, logout, hosted evidence protection')

if __name__=='__main__':
    if '--exercise' in sys.argv:exercise()
    elif '--postgres' in sys.argv:
        import pgserver
        with tempfile.TemporaryDirectory() as tmp:
            server=pgserver.get_server(Path(tmp)/'pg',cleanup_mode='stop')
            try:
                url=server.get_uri('postgres');create_old_db(url)
                dest=Path(tmp)/'app';copy_test_source(dest)
                env={**os.environ,'HOSTED':'1','DATABASE_URL':url,'SECRET_KEY':'fixture-key-not-for-deployment'*2,'SMTP_HOST':''}
                subprocess.run([sys.executable,str(dest/'test_tenant_isolation.py'),'--exercise'],cwd=dest,env=env,check=True)
                engine=create_engine(url)
                with engine.begin() as c:upgrade(c,True);assert inspect(c).get_pk_constraint('srg_cameras')['constrained_columns']==['store_id','id']
                engine.dispose();print('PASS: PostgreSQL migration and repeated startup')
            finally:server.cleanup()
    else:
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/'app';copy_test_source(dest)
            path=Path(tmp)/'test.db';url='sqlite:///'+str(path);create_old_db(url)
            # Test only: permit the temp SQLite database in hosted mode.
            p=dest/'app.py';s=p.read_text();target="if hosted and (not url.startswith('postgresql://') or len(os.getenv('SECRET_KEY',''))<32):"
            assert target in s;p.write_text(s.replace(target,"if hosted and len(os.getenv('SECRET_KEY',''))<32:"))
            env={**os.environ,'HOSTED':'1','DATABASE_URL':'sqlite:///'+str(path),'SECRET_KEY':'fixture-key-not-for-deployment'*2,'SMTP_HOST':''}
            subprocess.run([sys.executable,str(dest/'test_tenant_isolation.py'),'--exercise'],cwd=dest,env=env,check=True)
            engine=create_engine('sqlite:///'+str(path))
            with engine.begin() as c:upgrade(c,False);assert inspect(c).get_pk_constraint('srg_cameras')['constrained_columns']==['store_id','id']
            engine.dispose()
            print('PASS: repeat migration is idempotent on SQLite')
