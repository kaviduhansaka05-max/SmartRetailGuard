"""Exercise the actual relay loop with simulated capture, ICE and signaling."""
import asyncio
import json
import sys
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image
import rtc_connector as rtc

class RelayTests(unittest.TestCase):
    def test_heartbeat_and_camera_switch_without_renegotiation(self):
        stop=threading.Event()
        answer=threading.Event()
        target_ack=threading.Event()
        next_poll=threading.Event()
        sent=[]
        configs=[]
        tracks=[]
        state={'polls':0,'revision':0}
        class Source:
            def __init__(self,colour):self.im=Image.new('RGB',(64,48),colour)
            def read(self):return self.im,time.monotonic()
        class Track:
            readyState='live'
        class Frame:
            @staticmethod
            def from_image(im):
                return SimpleNamespace(colour=im.getpixel((0,0)))
        class PC:
            connectionState='connected'
            def __init__(self,cfg):
                configs.append(cfg)
                self.localDescription=SimpleNamespace(sdp='answer')
            def on(self,*args):return lambda fn:fn
            async def setRemoteDescription(self,*args):pass
            def addTrack(self,track):
                tracks.append(track)
                async def produce():
                    while not stop.is_set() and self.connectionState=='connected':
                        try:
                            frame=await track.recv()
                            sent.append(frame.colour)
                        except Exception:break
                self.producer=asyncio.create_task(produce())
            async def createAnswer(self):return 'answer'
            async def setLocalDescription(self,*args):pass
            async def close(self):
                # Slow teardown must not stall the heartbeat.
                await asyncio.sleep(.16)
                self.connectionState='closed'
                if hasattr(self,'producer'):self.producer.cancel()
        class HTTP:
            def __init__(self,*a,**k):pass
            def request(self,method,path,body,headers):
                self.path=path;self.obj=json.loads(body)
            def getresponse(self):
                p=self.path
                if p.endswith('/poll'):
                    state['polls']+=1
                    selftest.assertEqual(set(self.obj['ready']),{'cam1','cam2'})
                    selftest.assertTrue(self.obj['switchCapable'])
                    if not answer.is_set():
                        offers=[dict(id='session',camera='cam1',sdp='offer',profile='focus',iceMode='direct')]
                        rev=0
                    else:
                        offers=[];rev=1
                    if self.obj['switchApplied'].get('session')==1:
                        target_ack.set()
                        active=[]
                    else:active=['session']
                    if target_ack.is_set() and state['polls']>state.get('ackpoll',state['polls']):
                        next_poll.set();stop.set()
                    if target_ack.is_set():state.setdefault('ackpoll',state['polls'])
                    data=dict(active=active,offers=offers,targets={'session':dict(camera='cam2' if rev else 'cam1',revision=rev)},profiles={'session':'focus'},iceServers=[{'urls':['stun:example']},{'urls':['turn:example'],'username':'temporary','credential':'temporary'}])
                elif p.endswith('/answer'):
                    answer.set();data={'ok':True}
                else:data={'ok':True}
                return SimpleNamespace(status=200,read=lambda:json.dumps(data).encode())
            def close(self):pass
        selftest=self
        fake=SimpleNamespace(RTCPeerConnection=PC,RTCConfiguration=lambda **k:k,RTCIceServer=lambda **k:k,RTCSessionDescription=lambda **k:k,VideoStreamTrack=Track)
        with patch.dict(sys.modules,{'aiortc':fake,'aiortc.mediastreams':SimpleNamespace(MediaStreamError=RuntimeError),'av':SimpleNamespace(VideoFrame=Frame)}),patch.object(rtc.http.client,'HTTPConnection',HTTP),patch.object(rtc,'SIGNAL_POLL_INTERVAL',.05),patch.object(rtc,'safe_log'):
            worker=threading.Thread(target=rtc.relay,args=('127.0.0.1:8766','fixture',{'cam1':Source('red'),'cam2':Source('blue')},stop,lambda *_:None),daemon=True)
            worker.start()
            try:
                self.assertTrue(target_ack.wait(4),'sender did not acknowledge switched frame')
                self.assertTrue(next_poll.wait(2),'heartbeat halted during peer cleanup')
            finally:stop.set();worker.join(4)
        self.assertFalse(worker.is_alive())
        self.assertEqual(len(configs),1)
        self.assertEqual(configs[0]['iceServers'],[{'urls':['stun:example']}])
        self.assertIn((255,0,0),sent)
        self.assertIn((0,0,255),sent)
        self.assertEqual(len(tracks),1)

if __name__=='__main__':unittest.main(verbosity=2)
