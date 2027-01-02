"""Hardware-independent analytics and raw-frame bridge validation."""
import sys,time,threading,unittest
from pathlib import Path
from datetime import datetime
from types import SimpleNamespace
from http.server import ThreadingHTTPServer
from PIL import Image
import ai_live
ROOT=Path(__file__).resolve().parent
sys.path[:0]=[str(ROOT/'Universal_Connector'),str(ROOT/'Universal_Connector'/'native_adaptive')]
from edge_bridge import EdgeBridge
from live_worker import request,grab,HttpError
from batch_inference import BatchScheduler

class TestEdge(unittest.TestCase):
    def test_analytics_partial_and_peak(self):
        t=int(time.time()//5)*5+1; now=t+1
        cfg={k:dict(name=k,role='floor',zones=[]) for k in ('a','b')}
        def packet(people):return dict(role='floor',observed_seconds=1,entered=0,exited=0,zones=[],people_now=people,sample_stamp=t,coverage='reduced',capabilities={})
        a=ai_live.summarize([('a',t,packet(2))],cfg,now,1,{'a','b'})
        self.assertEqual(a['people_visible'],2);self.assertEqual(a['measured_cameras'],1);self.assertIsNone(a['peak_occupancy'])
        b=ai_live.summarize([('a',t,packet(2)),('b',t,packet(3))],cfg,now,1,{'a','b'})
        self.assertEqual(b['people_visible'],5);self.assertEqual(b['crowded_camera']['name'],'b')
        self.assertEqual(b['peak_occupancy']['people'],5)
        self.assertTrue(b['peak_occupancy']['time'].endswith('+05:30'))
        c=ai_live.summarize([('a',t,packet(2))],cfg,now+60,1,{'a','b'})
        self.assertIsNone(c['people_visible'])
        d=ai_live.summarize([('a',t,packet(2)),('b',t,packet(3))],cfg,now,1,{'a'})
        self.assertEqual(d['people_visible'],2)
    def test_bridge_auth_freshness_and_rgb(self):
        stop=threading.Event();stamp=time.monotonic()
        source=SimpleNamespace(buffer=SimpleNamespace(read=lambda:(Image.new('RGB',(32,24),(255,0,0)),stamp)))
        bridge=EdgeBridge({'cam':source},'localhost','device',lambda _:None,stop)
        sr=ThreadingHTTPServer(('127.0.0.1',0),bridge.handler())
        thread=threading.Thread(target=sr.serve_forever,daemon=True);thread.start()
        try:
            with self.assertRaises(HttpError) as e:request('127.0.0.1:'+str(sr.server_port),'wrong','/frame/cam')
            self.assertEqual(e.exception.status,401)
            frame,got=grab(sr.server_port,bridge.key,'cam',0)
            self.assertEqual(frame.shape,(24,32,3));self.assertEqual(frame[0,0].tolist(),[0,0,255])
            self.assertIsNone(grab(sr.server_port,bridge.key,'cam',got))
            stop.set()
            with self.assertRaises(HttpError):grab(sr.server_port,bridge.key,'cam',0)
        finally:sr.shutdown();sr.server_close();thread.join()
    def test_one_shared_wave(self):
        def run(jobs):
            for j in jobs:j.result=j.packet*2;scheduler.complete(j)
        scheduler=BatchScheduler(run,4,.02);results=[]
        threads=[threading.Thread(target=lambda i=i:results.append(scheduler.submit(None,3,i))) for i in range(5)]
        for t in threads:t.start()
        for t in threads:t.join()
        scheduler.close();self.assertEqual(sorted(results),[0,2,4,6,8])
if __name__=='__main__':unittest.main()
