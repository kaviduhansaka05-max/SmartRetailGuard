"""WebRTC sender for direct, independently decoded camera frames."""
import asyncio
import http.client
import json
import secrets
import threading
import time
from fractions import Fraction

class LatestGrid:
    def __init__(self):
        self.lock = threading.Lock()
        self.frame = None
        self.stamp = 0
    def publish(self, frame):
        with self.lock:
            self.frame, self.stamp = frame, time.monotonic()
    def read(self):
        with self.lock:
            return self.frame, self.stamp

def relay(host, token, sources, stop, report):
    """Run on its own thread. Legacy JPEG sender and Tk never await WebRTC."""
    try:
        from aiortc import RTCPeerConnection, RTCConfiguration, RTCIceServer, RTCSessionDescription, VideoStreamTrack
        from aiortc.mediastreams import MediaStreamError
        from av import VideoFrame
    except ImportError:
        report('WebRTC dependencies missing; using JPEG fallback.')
        return
    connector = secrets.token_urlsafe(24)
    def post(path, data):
        c = (http.client.HTTPConnection if host == "127.0.0.1:8766" else http.client.HTTPSConnection)(host, timeout=8)
        try:
            c.request('POST', path, json.dumps(data), {'Content-Type':'application/json','Authorization':'Bearer '+token})
            r = c.getresponse()
            if r.status != 200:
                raise RuntimeError('HTTP '+str(r.status))
            return json.loads(r.read())
        finally:
            c.close()

    class CameraTrack(VideoStreamTrack):
        def __init__(self, source):
            super().__init__()
            self.source = source
            self.start = time.monotonic()
            self.next = self.start
            self.last_pts = -1
        async def recv(self):
            if stop.is_set() or self.readyState != 'live':
                raise MediaStreamError
            await asyncio.sleep(max(0,self.next-time.monotonic()))
            self.next = max(self.next+1/15, time.monotonic())
            im, stamp = self.source.read()
            if im is None or time.monotonic()-stamp > 2 or stop.is_set():
                raise MediaStreamError
            def convert():
                crop=im.copy()
                crop.thumbnail((1280,720))
                # Video encoders expect even dimensions.
                w,h=crop.size
                crop=crop.crop((0,0,w-w%2,h-h%2))
                return VideoFrame.from_image(crop)
            frame = await asyncio.to_thread(convert)
            self.last_pts = max(self.last_pts+1, int((time.monotonic()-self.start)*90000))
            frame.pts, frame.time_base = self.last_pts, Fraction(1,90000)
            return frame

    async def main():
        peers, jobs = {}, {}
        async def make(offer, ice):
            sid=offer['id']
            pc=RTCPeerConnection(RTCConfiguration(iceServers=[RTCIceServer(**x) for x in ice]))
            peers[sid]=pc
            try:
                await pc.setRemoteDescription(RTCSessionDescription(sdp=offer['sdp'],type='offer'))
                pc.addTrack(CameraTrack(sources[offer['camera']]))
                await pc.setLocalDescription(await pc.createAnswer())
                if stop.is_set():
                    return
                await asyncio.to_thread(post,'/api/rtc/answer',{'id':sid,'connector':connector,'sdp':pc.localDescription.sdp})
            except Exception as e:
                report('WebRTC negotiation failed: '+type(e).__name__+'; JPEG fallback available.')
                await pc.close()
                try: await asyncio.to_thread(post,'/api/rtc/answer',{'id':sid,'connector':connector,'failed':True})
                except Exception: pass
        failures=0
        try:
            while not stop.is_set():
                try:
                    ready=[i for i,s in sources.items() if time.monotonic()-s.read()[1]<3]
                    if not ready:
                        await asyncio.sleep(.5)
                        continue
                    result=await asyncio.to_thread(post,'/api/rtc/poll',{'connector':connector,'cameras':ready})
                    if failures or not peers:
                        report('WebRTC ready · open Live monitoring for video.')
                    failures=0
                    active=set(result['active'])
                    for sid, pc in list(peers.items()):
                        if sid not in active or pc.connectionState in ('failed','closed'):
                            task=jobs.pop(sid,None)
                            if task and not task.done(): task.cancel()
                            if task: await asyncio.gather(task,return_exceptions=True)
                            await pc.close()
                            peers.pop(sid,None)
                    for offer in result['offers']:
                        sid=offer['id']
                        if sid not in peers and sid not in jobs and offer['camera'] in sources:
                            jobs[sid]=asyncio.create_task(make(offer, result.get("iceServers", [])))
                except Exception as e:
                    failures+=1
                    if failures==1: report('WebRTC signaling unavailable; JPEG fallback remains active.')
                    if failures>=3:
                        for task in jobs.values():task.cancel()
                        await asyncio.gather(*jobs.values(),return_exceptions=True)
                        await asyncio.gather(*(p.close() for p in peers.values()),return_exceptions=True)
                        jobs.clear();peers.clear()
                await asyncio.sleep(.5 if failures==0 else 1)
        finally:
            for task in jobs.values():task.cancel()
            await asyncio.gather(*jobs.values(),return_exceptions=True)
            await asyncio.gather(*(p.close() for p in peers.values()),return_exceptions=True)
            try:await asyncio.to_thread(post,'/api/rtc/stop',{'connector':connector,'cameras':list(sources)})
            except Exception:pass
    try:asyncio.run(main())
    except Exception as e:report('WebRTC stopped: '+type(e).__name__+'; JPEG fallback remains active.')
