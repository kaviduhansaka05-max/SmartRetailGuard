"""Version-specific local native transport. No screenshots, disk video or public listener."""
import base64
import hashlib
import hmac
import os
import secrets
import socket
import struct
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from discovery import local_ip
from onvif_media import LoginRejected

ROOT=Path(__file__).resolve().parent/'native'
EXE=ROOT/'SRGNativeWorker.exe'
SDK=Path(r'C:\Program Files (x86)\NetViewer 2.0')/'RSNet.dll'
HASH='96487be4d86236b63f9ad93913759ea6b9c47d4e170e9e7144fd1aad764e4b94'
_BUILD_LOCK=threading.Lock()
MAX_PACKET=8*1024*1024

@dataclass(frozen=True)
class NativeSource:
    host:str
    channel:int
    stream:int
    user:str=field(repr=False)
    password:str=field(repr=False)

def prepare():
    if os.name!='nt':raise RuntimeError('Native port 9000 requires Windows.')
    if not SDK.is_file():raise RuntimeError('Install the compatible NetViewer SDK on this PC first (the app itself need not run).')
    if hashlib.sha256(SDK.read_bytes()).hexdigest()!=HASH:raise RuntimeError('Installed native SDK version is not the tested version.')
    with _BUILD_LOCK:
        if EXE.is_file() and EXE.stat().st_mtime >= max((ROOT/'NativeWorker.cs').stat().st_mtime,(ROOT/'Build.ps1').stat().st_mtime):return
        r=subprocess.run(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',str(ROOT/'Build.ps1')],cwd=str(ROOT),stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=45,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if r.returncode or not EXE.is_file():raise RuntimeError('Native worker build failed. Run native\\Build.ps1 in PowerShell for compiler details.')

def exact(sock,n,stop,deadline):
    data=bytearray()
    while len(data)<n:
        if stop.is_set():raise InterruptedError()
        if time.monotonic()>deadline:raise TimeoutError('Native camera stopped sending video.')
        try:part=sock.recv(min(n-len(data),65536))
        except socket.timeout:continue
        if not part:raise EOFError('Native worker disconnected.')
        data.extend(part)
    return bytes(data)

def read_packet(sock,stop,deadline):
    length=struct.unpack('<I',exact(sock,4,stop,deadline))[0]
    if not 0<length<=MAX_PACKET:raise RuntimeError('Invalid native packet length.')
    return exact(sock,length,stop,deadline)

def annex_b(payload):
    """Only forward AVC Annex-B video data, never audio or unknown payloads."""
    if payload.startswith(b'\x00\x00\x00\x01'):offset=4
    elif payload.startswith(b'\x00\x00\x01'):offset=3
    else:return False
    return len(payload)>offset and not payload[offset]&0x80 and 1<=payload[offset]&31<=23

def worker_error(code):
    if code in (3,4):return LoginRejected('Native DVR login/device information not confirmed. Check credentials and permissions; reconnect manually.')
    return RuntimeError('Native worker stopped (code '+str(code)+').')

def decode_native(src,stop=None):
    import av
    stop=stop or threading.Event()
    prepare()
    local_ip(src.host)
    if not 1<=src.channel<=32 or src.stream not in (0,1):raise ValueError('Invalid native camera channel/stream.')
    process=None;conn=None
    secret=secrets.token_hex(32)
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0));listener.listen(1);listener.settimeout(.2)
        try:
            process=subprocess.Popen([str(EXE)],stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,cwd=str(ROOT),creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            assert process.stdin is not None
            inputs=[base64.b64encode(x.encode()).decode() for x in (src.host,src.user,src.password)]
            inputs += [str(src.channel),str(src.stream),str(listener.getsockname()[1]),secret]
            process.stdin.write(('\n'.join(inputs)+'\n').encode('ascii'));process.stdin.flush()
            until=time.monotonic()+10
            while not stop.is_set() and time.monotonic()<until:
                if process.poll() is not None:raise worker_error(process.returncode)
                try:conn,_=listener.accept();break
                except socket.timeout:continue
            if conn is None:raise TimeoutError('Native worker did not connect.')
            conn.settimeout(.25)
            if not hmac.compare_digest(exact(conn,64,stop,time.monotonic()+3),secret.encode()):raise RuntimeError('Native worker authentication failed.')
            listener.close()
            codec=av.CodecContext.create('h264','r');codec.thread_count=1
            received=0;avc_packets=0;deadline=time.monotonic()+32
            while not stop.is_set():
                try:payload=read_packet(conn,stop,deadline)
                except TimeoutError:
                    raise RuntimeError(f'Native video timeout: {received} packets, {avc_packets} AVC packets.') from None
                except EOFError:
                    try:code=process.wait(timeout=1)
                    except subprocess.TimeoutExpired:raise RuntimeError('Native worker disconnected.') from None
                    raise worker_error(code)
                received+=1
                if not annex_b(payload):continue
                avc_packets+=1
                try:
                    for packet in codec.parse(payload):
                        for frame in codec.decode(packet):
                            if frame.width>=16 and frame.height>=16:
                                deadline=time.monotonic()+8
                                yield frame
                except av.error.FFmpegError:
                    # Join an existing GOP; wait for a valid keyframe/SPS, bounded by deadline.
                    continue
        finally:
            if conn:conn.close()
            if process is not None:
                try:
                    if process.stdin:process.stdin.close()
                    process.wait(timeout=3)
                except (OSError,subprocess.TimeoutExpired):
                    process.kill()
                    try:process.wait(timeout=3)
                    except subprocess.TimeoutExpired:pass
