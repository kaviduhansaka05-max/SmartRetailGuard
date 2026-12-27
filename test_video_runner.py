"""Local runner contract test with fake model/video; no GPU or provider needed."""
import sys,types,tempfile
from pathlib import Path
from unittest.mock import patch
import video_test_runner as r
calls=[]
class Capture:
    def __init__(self,*args):self.n=0
    def get(self,k):return 25 if k==1 else 3
    def read(self):
        self.n+=1
        return (self.n<=3,object())
    def release(self):pass
class Pipe:
    warnings=[]
    def __init__(self,*a):pass
    def step(self,frame,t,n):
        return frame,[('Shop floor','Possible theft detected','Urgent','Review required',frame)] if n==1 else []
def send(origin,key,ticket,data):
    calls.append(data)
    if data['action']=='update':return {'total':sum(len(d.get('events',[])) for d in calls),'queued':len(data.get('events',[]))}
    return {'ok':True}
key='a'*32
tmp=tempfile.TemporaryDirectory()
r.state[key]={}
r.lock.acquire()
with patch.dict(sys.modules,{'cv2':types.SimpleNamespace(VideoCapture=Capture,CAP_PROP_FPS=1,CAP_PROP_FRAME_COUNT=2),'vision':types.SimpleNamespace(Pipeline=Pipe)}), patch.object(r,'send',send):
    r.analyse(tmp,Path(tmp.name)/'test.mp4','https://example.test',key,'A'*43,'shop',{},'down',False)
assert r.state[key]['phase']=='completed'
assert calls[-1]['summary']['frames']==3
assert sum(len(d.get('events',[])) for d in calls)==1
assert not Path(tmp.name).exists()
client=r.app.test_client()
assert client.get('/',base_url='http://evil.example').status_code==403
assert client.post('/start',base_url=r.ORIGIN,headers={'Origin':'https://evil.example','X-SRG':'1'}).status_code==403
assert client.get('/',base_url=r.ORIGIN).status_code==200
print('PASS: local analysis loop sends only metadata, temporary video cleanup, loopback host and origin protection (mocked detector)')
