"""WebRTC sender for direct, independently decoded camera frames."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import http.client
import json
import secrets
import threading
import time
from fractions import Fraction

# Independent source and network budgets. Native DVR FPS may be lower.
CAPTURE_FPS = 30
WEBRTC_FPS = 25
WEBRTC_SIZE = (960, 540)
PREVIEW_FPS = 8
PREVIEW_SIZE = (480, 270)
def stream_budget(profile):
    return (PREVIEW_FPS,PREVIEW_SIZE) if profile=="preview" else (WEBRTC_FPS,WEBRTC_SIZE)
SIGNAL_POLL_INTERVAL = 1.0
SIGNAL_GRACE_SECONDS = 75

def safe_log(message):
    # No SDP, passwords, tokens, URLs, IP addresses or camera IDs.
    try:
        path=Path(__file__).resolve().parent/'diagnostics'/'live_transport.log'
        path.parent.mkdir(parents=True,exist_ok=True)
        if path.exists() and path.stat().st_size>1_000_000: path.replace(path.with_suffix('.previous.log'))
        with path.open('a',encoding='utf-8') as f: f.write(time.strftime('%Y-%m-%d %H:%M:%S')+' '+message+'\n')
    except OSError: pass


class FrameCadence:
    """Deadline-based sampling, without systematically halving near-target FPS."""
    def __init__(self, fps):
        self.interval = 1 / fps
        self.next = None
    def accept(self, now):
        if self.next is not None and now + .002 < self.next:
            return False
        self.next = now + self.interval if self.next is None else max(now, self.next + self.interval)
        return True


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
    """Run on its own thread, independently of AI and zone snapshots."""
    try:
        from aiortc import RTCPeerConnection, RTCConfiguration, RTCIceServer, RTCSessionDescription, VideoStreamTrack
        from aiortc.mediastreams import MediaStreamError
        from av import VideoFrame
    except ImportError:
        report('WebRTC dependencies missing. Run the connector dependency setup.');safe_log('dependencies missing')
        return
    connector = secrets.token_urlsafe(24)
    connections=threading.local()
    def post(path, data):
        # One reusable HTTPS connection per worker. Never share a connection
        # across simultaneous signaling requests.
        c=getattr(connections,'connection',None)
        if c is None:
            c=(http.client.HTTPConnection if host == "127.0.0.1:8766" else http.client.HTTPSConnection)(host, timeout=8)
            connections.connection=c
        try:
            c.request('POST', path, json.dumps(data), {'Content-Type':'application/json','Authorization':'Bearer '+token})
            r = c.getresponse()
            payload=r.read()
            if r.status != 200:
                raise RuntimeError('HTTP '+str(r.status))
            return json.loads(payload)
        except Exception:
            c.close();connections.connection=None
            raise

    class CameraTrack(VideoStreamTrack):
        def __init__(self, source, profile="focus"):
            super().__init__()
            self.source = source
            self.profile=profile
            self.start = time.monotonic()
            self.next = self.start
            self.last_pts = -1
            self.last_stamp = -1
            self.revision=0
            self.applied=0
        def switch(self,source,revision):
            if revision>self.revision:
                self.source=source
                self.revision=revision
                self.last_stamp=-1
        async def recv(self):
            if stop.is_set() or self.readyState != 'live':
                raise MediaStreamError
            await asyncio.sleep(max(0,self.next-time.monotonic()))
            # A source switch must not acknowledge a frame from the old camera.
            deadline = time.monotonic() + 15
            while not stop.is_set() and self.readyState == 'live':
                revision=self.revision
                im, stamp = self.source.read()
                if im is None or stamp==self.last_stamp or time.monotonic()-stamp>=4:
                    if time.monotonic()>=deadline:raise MediaStreamError
                    await asyncio.sleep(.01)
                    continue
                fps,size=stream_budget(self.profile)
                def convert():
                    crop=im
                    if crop.width>size[0] or crop.height>size[1]:
                        crop=im.copy()
                        crop.thumbnail(size)
                    w,h=crop.size
                    if w%2 or h%2:crop=crop.crop((0,0,w-w%2,h-h%2))
                    return VideoFrame.from_image(crop)
                frame=await asyncio.to_thread(convert)
                if self.revision!=revision:continue
                self.last_stamp=stamp
                self.next=max(self.next+1/fps,time.monotonic())
                self.last_pts=max(self.last_pts+1,int((time.monotonic()-self.start)*90000))
                frame.pts,frame.time_base=self.last_pts,Fraction(1,90000)
                self.applied=revision
                return frame
            raise MediaStreamError

    async def main():
        peers, jobs, tracks = {}, {}, {}
        cleaning=set()
        # Heartbeats cannot be queued behind encoding or concurrent ICE jobs.
        loop=asyncio.get_running_loop()
        heartbeat_pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='srg-heartbeat')
        answer_pool=ThreadPoolExecutor(max_workers=3,thread_name_prefix='srg-answer')
        async def signal(path, body, heartbeat=False):
            return await loop.run_in_executor(heartbeat_pool if heartbeat else answer_pool,post,path,body)
        async def make(offer, ice):
            sid=offer['id']
            pc=None
            try:
                # The browser's direct-first attempt must not wait on TURN at the sender.
                if offer.get('iceMode')=='direct':ice=[x for x in ice if 'username' not in x]
                pc=RTCPeerConnection(RTCConfiguration(iceServers=[RTCIceServer(**x) for x in ice]))
                peers[sid]=pc
                @pc.on('connectionstatechange')
                async def changed():
                    safe_log('peer state '+pc.connectionState+' | active peers '+str(len(peers)))
                await pc.setRemoteDescription(RTCSessionDescription(sdp=offer['sdp'],type='offer'))
                track=CameraTrack(sources[offer['camera']],offer.get('profile','focus'))
                tracks[sid]=track
                pc.addTrack(track)
                await asyncio.wait_for(pc.setLocalDescription(await pc.createAnswer()),timeout=32)
                if stop.is_set():
                    return
                await signal('/api/rtc/answer',{'id':sid,'connector':connector,'sdp':pc.localDescription.sdp})
            except Exception as e:
                report('WebRTC negotiation failed: '+type(e).__name__+'; reconnecting.')
                safe_log('negotiation failed '+type(e).__name__)
                if pc is not None:
                    try:await asyncio.wait_for(pc.close(),timeout=5)
                    except Exception:pass
                try: await signal('/api/rtc/answer',{'id':sid,'connector':connector,'failed':True})
                except Exception: pass
        def retire(sid):
            # Never await an ICE negotiation or ICE shutdown in the heartbeat loop.
            task=jobs.pop(sid,None)
            pc=peers.pop(sid,None)
            tracks.pop(sid,None)
            async def dispose():
                if task:
                    if not task.done():task.cancel()
                    await asyncio.gather(task,return_exceptions=True)
                if pc:
                    try:await asyncio.wait_for(pc.close(),timeout=5)
                    except Exception:pass
            if task or pc:
                cleanup=asyncio.create_task(dispose())
                cleaning.add(cleanup)
                cleanup.add_done_callback(cleaning.discard)
        failures=0
        failure_started=None
        last_log=0
        try:
            while not stop.is_set():
                try:
                    ready=[]
                    for i,source in sources.items():
                        frame,stamp=source.read()
                        if frame is not None and time.monotonic()-stamp<3:ready.append(i)
                    # Report all selected IDs even when capture is temporarily stale.
                    # The server uses ready separately for availability, not session leases.
                    result=await signal('/api/rtc/poll',{'connector':connector,'cameras':list(sources),'ready':ready,'switchCapable':True,'switchApplied':{sid:t.applied for sid,t in tracks.items()}},heartbeat=True)
                    now=time.monotonic()
                    if failures or now-last_log>=15:
                        msg=f'WebRTC heartbeat OK | {len(ready)}/{len(sources)} camera feeds fresh | {len(peers)} peers | TURN '+('configured' if any('username' in x for x in result.get('iceServers',[])) else 'not configured')
                        report(msg);safe_log(msg+' | fresh camera slots '+','.join(str(j+1) for j,i in enumerate(sources) if i in ready));last_log=now
                    failures=0
                    failure_started=None
                    active=set(result['active'])
                    for sid,profile in result.get('profiles',{}).items():
                        if sid in tracks and profile in ('focus','preview'):tracks[sid].profile=profile
                    for sid, target in result.get('targets',{}).items():
                        if sid in tracks and target['camera'] in sources:
                            tracks[sid].switch(sources[target['camera']],target['revision'])
                    for sid in set(peers)|set(jobs):
                        pc=peers.get(sid)
                        if sid not in active or (pc and pc.connectionState in ('failed','closed')):
                            retire(sid)
                        elif sid in jobs and jobs[sid].done():
                            jobs.pop(sid,None)
                    for offer in result['offers']:
                        sid=offer['id']
                        if sid not in peers and sid not in jobs and offer['camera'] in sources:
                            jobs[sid]=asyncio.create_task(make(offer, result.get("iceServers", [])))
                except Exception as e:
                    failures+=1
                    if failures==1 or failures%5==0:
                        # RuntimeError contains only our HTTP status, not user data.
                        detail=str(e) if isinstance(e,RuntimeError) and str(e).startswith('HTTP ') else type(e).__name__
                        safe_log('heartbeat failed: '+detail)
                    if isinstance(e,RuntimeError) and str(e) in ('HTTP 401','HTTP 403'):
                        report('Website rejected device token; reconnect with a valid token.')
                        stop.set();break
                    if failures==1:
                        failure_started=time.monotonic()
                        report('WebRTC signaling unavailable; retaining existing streams while reconnecting.')
                    if failures>=3 and time.monotonic()-failure_started>=SIGNAL_GRACE_SECONDS:
                        for sid in set(jobs)|set(peers):retire(sid)
                await asyncio.sleep(SIGNAL_POLL_INTERVAL if failures==0 else 1)
        finally:
            for sid in set(jobs)|set(peers):retire(sid)
            try:await signal('/api/rtc/stop',{'connector':connector,'cameras':list(sources)},heartbeat=True)
            except Exception:pass
            if cleaning:
                try:await asyncio.wait_for(asyncio.gather(*cleaning,return_exceptions=True),timeout=6)
                except asyncio.TimeoutError:pass
            heartbeat_pool.shutdown(wait=False,cancel_futures=True)
            answer_pool.shutdown(wait=False,cancel_futures=True)
    try:asyncio.run(main())
    except Exception as e:report('WebRTC interrupted: '+type(e).__name__+'; reconnecting automatically.');safe_log('relay stopped '+type(e).__name__)
