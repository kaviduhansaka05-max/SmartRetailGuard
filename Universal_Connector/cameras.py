"""Direct video source adapters. Credentials remain in RAM and are never logged."""
from dataclasses import dataclass,field
from urllib.parse import quote,urlsplit,urlunsplit
import hashlib
import time
import threading
import subprocess
import sys
from discovery import local_ip
from onvif_media import discover_profiles,group_profiles,LoginRejected
from rtc_connector import LatestGrid, FrameCadence, CAPTURE_FPS
from native_port9000 import NativeSource, decode_native, prepare as prepare_native

TEMPLATES = {
 'Hikvision / HiLook':lambda n,s:f'/Streaming/Channels/{n}{1 if s=="Main stream" else 2:02d}',
 'Dahua / compatible':lambda n,s:f'/cam/realmonitor?channel={n}&subtype={0 if s=="Main stream" else 1}',
 'RaySharp RTSP (where available)':lambda n,s:f'/rtsp/streaming?channel={n:02d}&subtype={0 if s=="Main stream" else 1}',
 'Generic IP camera':lambda n,s:f'/{"stream1" if s=="Main stream" else "stream2"}',
}
AUTO_TEMPLATES=['Hikvision / HiLook','Dahua / compatible','RaySharp RTSP (where available)','Generic IP camera']
MODES=['Automatic','ONVIF','Hikvision / HiLook','Dahua / compatible','RaySharp RTSP (where available)','Generic IP camera','DVR-IP / XMEye (optional engine)','Legacy NetViewer-compatible (9000)','Custom RTSP URL']

def authenticated_uri(host, port, path, user, password, scheme='rtsp'):
    host=local_ip(host)
    if not 1<=int(port)<=65535:raise ValueError('Invalid port')
    auth=quote(user,safe='')+':'+quote(password,safe='')+'@' if user else ''
    if not path.startswith('/'):path='/'+path
    return f'{scheme}://{auth}{host}:{int(port)}{path}'

def add_credentials(uri,host,user,password):
    p=urlsplit(uri)
    if p.scheme not in ('rtsp','rtsps') or p.hostname!=host or p.username or p.password:
        raise ValueError('Stream must be on the selected DVR. Enter credentials in the login fields.')
    auth=quote(user,safe='')+':'+quote(password,safe='')+'@' if user else ''
    return urlunsplit((p.scheme,auth+p.netloc,p.path,p.query,''))

def camera_id(host,key):
    # Stable for the same DVR IP and channel/profile source, per website tenant.
    return 'srg-'+host.replace('.','-')+'-'+hashlib.sha256(str(key).encode()).hexdigest()[:12]

@dataclass
class Camera:
    id:str
    name:str
    detail:str
    streams:dict=field(repr=False)
    quality:str='Sub stream'
    enabled:bool=True
    buffer:LatestGrid=field(default_factory=LatestGrid,repr=False)
    worker:object=field(default=None,repr=False)
    status:str='Waiting for video'
    sent:int=0
    relay_status:str=''
    def stop(self):
        if self.worker:self.worker.stop.set()
    def start(self):
        self.stop()
        self.buffer=LatestGrid()
        self.worker=Reader(self.streams[self.quality],self.buffer,self)
        self.worker.start()

def decode(uri):
    """PyAV/FFmpeg direct network decoder with finite I/O waits."""
    import av
    # Silence FFmpeg logs that may contain a URI with credentials.
    container=av.open(uri,mode='r',timeout=(5.0,5.0),options={'rtsp_transport':'tcp'})
    try:
        stream=container.streams.video[0]
        stream.thread_type='AUTO'
        for frame in container.decode(stream):
            if frame.width>=16 and frame.height>=16:yield frame
    finally:container.close()

def is_auth_error(e):
    # FFmpeg may use dedicated error classes or a textual 401/403.
    text=str(e).lower()
    return any(x in text for x in ('401','403','unauthorized','forbidden','authentication failed'))

# A dedicated process makes both av.open and container.close interruptible
# from the GUI's discovery worker, even when FFmpeg ignores I/O timeouts.
PROBE_DEADLINE = 9.0
_PROBE_SCRIPT = r"""
import sys
import av
av.logging.set_level(av.logging.PANIC)
uri = sys.stdin.buffer.read().decode('utf-8')
container = None
result = b'NO'
try:
    container = av.open(uri, mode='r', timeout=(4.0, 4.0),
                        options={'rtsp_transport':'tcp'})
    stream = container.streams.video[0]
    for frame in container.decode(stream):
        if frame.width >= 16 and frame.height >= 16:
            result = b'OK'
            break
except Exception as exc:
    if any(x in str(exc).lower() for x in
           ('401','403','unauthorized','forbidden','authentication failed')):
        result = b'AUTH'
finally:
    # Publish the verified result BEFORE FFmpeg's potentially blocked cleanup.
    sys.stdout.buffer.write(result)
    sys.stdout.buffer.flush()
    if container is not None:
        container.close()
"""

def _isolated_probe(uri, stop, *, timeout=PROBE_DEADLINE, script=_PROBE_SCRIPT):
    if stop.is_set():return False
    # URI is delivered through a private pipe, never the process command line,
    # logs or disk. Child output is restricted to fixed result codes.
    flags=getattr(subprocess,'CREATE_NO_WINDOW',0)
    proc=subprocess.Popen([sys.executable,'-I','-c',script],
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL,creationflags=flags)
    deadline=time.monotonic()+timeout
    payload=uri.encode('utf-8')
    output=b''
    try:
        while not stop.is_set():
            remaining=deadline-time.monotonic()
            if remaining<=0:break
            try:
                output,_=proc.communicate(input=payload,timeout=min(.2,remaining))
                break
            except subprocess.TimeoutExpired:
                payload=None
        # If FFmpeg stalls after yielding a frame, its already-flushed OK
        # remains valid; kill only this probe process and recover its output.
    finally:
        if proc.poll() is None:
            proc.kill()
        try:
            output,_=proc.communicate(timeout=2)
        except subprocess.TimeoutExpired:
            output=b''
            for pipe in (proc.stdin,proc.stdout):
                if pipe is not None:pipe.close()
    if stop.is_set():return False
    if output==b'AUTH':
        raise LoginRejected('Camera authentication rejected. Check credentials and live-view permission.')
    return output==b'OK'

def probe(uri,stop,decoder=decode):
    if stop.is_set():return False
    if decoder is decode:
        return _isolated_probe(uri,stop)
    # Injectable test decoder; production always uses process isolation.
    gen=decoder(uri)
    try:
        for _ in gen:
            return not stop.is_set()
        return False
    except Exception as e:
        if is_auth_error(e):raise LoginRejected('Camera authentication rejected. Check credentials and live-view permission.') from None
        return False
    finally:
        gen.close()

class Reader(threading.Thread):
    def __init__(self,uri,buffer,camera,decoder=decode):
        super().__init__(daemon=True)
        self.uri=uri;self.buffer=buffer;self.camera=camera;self.decoder=decoder;self.stop=threading.Event()
    def status(self,msg):
        if not self.stop.is_set():self.camera.status=msg
    def run(self):
        retry=1
        while not self.stop.is_set():
            gen=None
            try:
                self.status('Connecting')
                gen=decode_native(self.uri,self.stop) if isinstance(self.uri,NativeSource) else self.decoder(self.uri)
                cadence=FrameCadence(CAPTURE_FPS)
                for frame in gen:
                    if self.stop.is_set():break
                    now=time.monotonic()
                    if not cadence.accept(now):continue
                    img=frame.to_image().convert('RGB')
                    # Native quality is negotiated at the recorder; cap in-memory/relay frame size.
                    img.thumbnail((1920,1080));self.buffer.publish(img)
                    retry=1;self.status('Live')
                if not self.stop.is_set():self.status('Stream ended · reconnecting')
            except Exception as e:
                if isinstance(e,LoginRejected) or is_auth_error(e):
                    self.status('Authentication rejected · reconnect manually');return
                if isinstance(self.uri,NativeSource):
                    msg=str(e)
                    safe=msg if msg.startswith(('Native video timeout:','Native worker stopped (code ','Native worker did not connect.','Native worker disconnected.','Invalid native packet length.')) else 'Native video unavailable'
                    self.status(safe+' · retrying')
                else:self.status('Connection interrupted · reconnecting')
            finally:
                if gen is not None:gen.close()
            if self.stop.wait(retry):break
            retry=min(20,retry*2)

def get_cameras(host,port,mode,user,password,quality,limit,stop,report, *,
                onvif_url=None,custom_uri=None,bridge=None,probe_fn=probe,profile_fn=discover_profiles):
    host=local_ip(host);port=int(port)
    if not 1<=port<=65535:raise ValueError('Port must be between 1 and 65535.')
    if not 1<=limit<=256:raise ValueError('Channel scan range must be 1–256.')
    if not user.strip():raise ValueError('Enter your authorized DVR username.')
    out=[]
    def make(key,name,detail,streams,verify=True):
        if stop.is_set():return None
        chosen=quality if quality in streams else next(iter(streams))
        if verify:
            if not probe_fn(streams[chosen],stop):
                # Do not silently label the wrong quality. Try alternative once.
                other=next((k for k in streams if k!=chosen),None)
                if other is None or not probe_fn(streams[other],stop):return None
                chosen=other
        cam=Camera(camera_id(host,key),name,detail,streams,chosen)
        return cam
    if mode in ('Automatic','ONVIF') and (onvif_url or mode=='ONVIF' or port in (80,443,8080,8899,85)):
        endpoint=onvif_url or f'{"https" if port==443 else "http"}://{host}:{port}/onvif/device_service'
        report('Reading ONVIF video profiles…')
        try:
            profiles=profile_fn(endpoint,host,user,password,stop,report)
            for source,name,streams in group_profiles(profiles):
                if stop.is_set():break
                resolved={k:add_credentials(v,host,user,password) for k,v in streams.items()}
                # Profiles may belong to disabled cameras; only enable after a real frame.
                c=make(source,name,'ONVIF',resolved,verify=False)
                if c:out.append(c)
            if out or mode=='ONVIF':return out
        except LoginRejected:raise
        except Exception:
            if mode=='ONVIF':raise RuntimeError('No usable ONVIF Media 1 profiles. Check ONVIF is enabled, the port and camera permissions.') from None
    if stop.is_set():return out
    if mode=='Custom RTSP URL':
        if not custom_uri:raise ValueError('Provide an RTSP URL (no credentials in URL).')
        c=make('custom:'+urlsplit(custom_uri).path+'?'+urlsplit(custom_uri).query,'Custom camera','Custom RTSP', {quality:add_credentials(custom_uri,host,user,password)})
        return [c] if c else []
    if mode=='DVR-IP / XMEye (optional engine)' or (mode=='Automatic' and port==34567):
        if not bridge or not bridge.installed:raise RuntimeError('DVR-IP detected. Install optional go2rtc.exe once as described in README.')
        for n in range(1,limit+1):
            if stop.is_set():break
            report(f'Checking DVR-IP channel {n}/{limit}…')
            def native(q):
                url=authenticated_uri(host,port,f'/?channel={n-1}&subtype={0 if q=="Main stream" else 1}',user,password,'dvrip')
                return bridge.register(url)
            # Only test the selected stream first. Alternative stream starts on selection.
            streams={quality:native(quality)}
            c=make(n,f'Camera {n}','DVR-IP',streams)
            if c:
                other='Main stream' if quality=='Sub stream' else 'Sub stream'
                c.streams[other]=native(other);out.append(c)
        return out
    if mode=='Legacy NetViewer-compatible (9000)' or (mode=='Automatic' and port==9000):
        if port!=9000:raise ValueError('This legacy adapter is specific to port 9000.')
        if limit>32:raise ValueError('Legacy native channel count must be 1–32.')
        prepare_native()
        report('Starting configured native camera channels; each must display a real decoded frame.')
        return [Camera(camera_id(host,n),f'Camera {n}','Native RSNet / H.264',
                       {q:NativeSource(host,n,int(q=='Sub stream'),user,password) for q in ('Main stream','Sub stream')},quality)
                for n in range(1,limit+1) if not stop.is_set()]
    if mode=='Automatic' and port in (18004,8000,37777):
        raise RuntimeError(f'Native client port {port} is reachable, but its DVR protocol is not confirmed/supported by this build. Use a verified RTSP/ONVIF port or an approved native-to-RTSP bridge. No NetViewer screen capture is used.')
    if mode=='Automatic' and port in (80,443,8080,8899,85):
        return [] # no RTSP guesses on web service after ONVIF fails
    presets=AUTO_TEMPLATES if mode in ('Automatic','RTSP auto') else [mode]
    if any(p not in TEMPLATES for p in presets):raise ValueError('Choose a supported connection method.')
    def urls(preset,n):
        return {q:authenticated_uri(host,port,TEMPLATES[preset](n,q),user,password) for q in ('Main stream','Sub stream')}
    selected=None
    # Test the first few channels to identify path format. Never assume port is a protocol.
    for n in range(1,min(limit,3)+1):
        for preset in presets:
            if stop.is_set():return out
            report(f'Checking {preset} · channel {n}…')
            streams=urls(preset,n)
            c=make(n,f'Camera {n}',preset,streams)
            if c:
                selected=preset;out.append(c);break
        if selected:break
    if not selected:return out
    if selected=='Generic IP camera':return out # template doesn't address multiple channels
    for n in range(1,limit+1):
        if stop.is_set():break
        if any(c.id==camera_id(host,n) for c in out):continue
        report(f'Checking {selected} · channel {n}/{limit}…')
        c=make(n,f'Camera {n}',selected,urls(selected,n))
        if c:out.append(c)
    return out
