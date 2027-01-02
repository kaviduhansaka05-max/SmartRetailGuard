"""Dependency-free signaling regression tests; no real cameras or credentials."""
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from rtc_server import install

class Request:
    data={}
    def get_json(self, silent=True): return self.data

class App:
    def __init__(self):self.routes={}
    def post(self,path):
        def add(fn):self.routes[path]=fn;return fn
        return add

class Abort(Exception):pass
def abort(code):raise Abort(code)

OFFER='v=0\r\nm=video 9 UDP/TLS/RTP/SAVPF 96\r\na=recvonly\r\n'
ANSWER='v=0\r\nm=video 9 UDP/TLS/RTP/SAVPF 96\r\na=sendonly\r\n'
class SignalingTests(unittest.TestCase):
    def setUp(self):
        self.request=Request()
        self.g=SimpleNamespace(store_id=1)
        self.app=App();self.ids={'cam1','cam2'}
        self.clock=100.
        with patch.dict(sys.modules,{'flask':SimpleNamespace(request=self.request,g=self.g,abort=abort)}):
            self.available=install(self.app,True,lambda:self.ids)
        self.connector='a'*24
    def call(self,path,obj,store=1):
        self.g.store_id=store;self.request.data=obj
        with patch('rtc_server.time.monotonic',return_value=self.clock):
            return self.app.routes[path]()
    def poll(self,ready=None,store=1):
        body=dict(connector=self.connector,cameras=['cam1','cam2'])
        if ready is not None:body['ready']=ready
        return self.call('/api/rtc/poll',body,store)
    def offer(self,cam='cam1'):
        return self.call('/rtc/offer',dict(camera=cam,sdp=OFFER))['id']
    def test_stale_camera_retains_active_peer(self):
        self.poll();sid=self.offer()
        self.assertIn(sid,self.poll()['active'])
        self.call('/api/rtc/answer',dict(id=sid,connector=self.connector,sdp=ANSWER))
        self.clock+=4
        self.assertIn(sid,self.poll(['cam2'])['active'])
        state=self.call('/rtc/status',{})
        self.assertEqual(state['available'],['cam2'])
        self.assertEqual(state['connected'],['cam1','cam2'])
        self.assertEqual(self.call('/rtc/answer',dict(id=sid,lease=True)),dict(status='answered',sdp=None))
        self.assertEqual(self.call('/rtc/answer',dict(id=sid))['sdp'],ANSWER)
        self.assertIn(sid,self.poll([])['active'])
        self.assertEqual(self.call('/rtc/status',{})['connected'],['cam1','cam2'])
        self.assertEqual(self.call('/rtc/status',{})['available'],[])
        with self.assertRaises(Abort):self.offer()
        self.poll(['cam1']);self.assertEqual(self.call('/rtc/status',{})['available'],['cam1'])
    def test_heartbeats_expire_and_stop(self):
        self.poll();self.clock+=44;self.assertEqual(len(self.call('/rtc/status',{})['connected']),2)
        self.clock+=2;self.assertEqual(self.call('/rtc/status',{})['connected'],[])
        self.poll();sid=self.offer();self.poll()
        self.call('/api/rtc/stop',dict(connector=self.connector,cameras=['cam1','cam2']))
        self.assertEqual(self.call('/rtc/status',{})['connected'],[])
        self.assertEqual(self.call('/rtc/answer',dict(id=sid))['status'],'expired')
    def test_tenant_isolation(self):
        self.poll();sid=self.offer();self.poll()
        self.assertEqual(self.call('/rtc/status',{},2)['available'],[])
        self.assertEqual(self.call('/rtc/answer',dict(id=sid),2)['status'],'expired')
        self.assertEqual(self.poll(store=2)['active'],[])
        with self.assertRaises(Abort):
            self.call('/api/rtc/answer',dict(id=sid,connector=self.connector,sdp=ANSWER),2)
    def test_invalid_ready_and_registration(self):
        with self.assertRaises(Abort):self.poll(['other'])
        self.ids={'cam2'}
        self.poll()
        self.assertEqual(self.call('/rtc/status',{})['available'],['cam2'])
    def test_focus_profiles_change_without_new_offer(self):
        self.poll()
        sid=self.call('/rtc/offer',dict(camera='cam1',sdp=OFFER,profile='preview'))['id']
        r=self.poll()
        self.assertEqual(r['profiles'][sid],'preview')
        self.assertEqual(r['offers'][0]['profile'],'preview')
        self.call('/api/rtc/answer',dict(id=sid,connector=self.connector,sdp=ANSWER))
        self.call('/rtc/answer',dict(id=sid,lease=True,profile='focus'))
        self.assertEqual(self.poll()['profiles'][sid],'focus')
        self.assertEqual(self.poll()['offers'],[])
        with self.assertRaises(Abort):self.call('/rtc/answer',dict(id=sid,profile='invalid'))
    def test_session_timeout_and_legacy_poll(self):
        self.poll();sid=self.offer();self.poll()
        self.clock+=89
        self.assertEqual(self.call('/rtc/answer',dict(id=sid))['status'],'claimed')
        self.clock+=91
        self.assertEqual(self.call('/rtc/answer',dict(id=sid))['status'],'expired')
if __name__=='__main__':unittest.main(verbosity=2)
