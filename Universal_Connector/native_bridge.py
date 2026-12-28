"""Optional go2rtc DVR-IP backend, managed by this app; not a NetViewer decoder.
go2rtc is not bundled: obtain the official Windows executable separately once.
The API and RTSP listener are loopback-only, with a random RTSP password.
No camera credentials are written to disk or process arguments.
"""
import base64
import json
from pathlib import Path
import secrets
import socket
import subprocess
import time
import threading
from urllib.parse import urlencode
from urllib.request import Request, build_opener, ProxyHandler

class NativeBridge:
    def __init__(self, executable=None):
        self.executable=Path(executable or Path(__file__).with_name('go2rtc.exe'))
        self.process=None
        self.api=None
        self.rtsp=None
        self.secret=secrets.token_hex(20)
        self.lock=threading.RLock();self.closed=False
    @property
    def installed(self):return self.executable.is_file()
    def start(self):
        with self.lock:self._start()
    def _start(self):
        if self.closed:raise RuntimeError('DVR-IP engine closed.')
        if self.process and self.process.poll() is None:return
        if not self.installed:raise RuntimeError('Optional DVR-IP engine is not installed (see README).')
        # Keep the two ephemeral port reservations open until configuration is ready.
        with socket.socket() as a,socket.socket() as b:
            a.bind(('127.0.0.1',0));b.bind(('127.0.0.1',0))
            self.api=a.getsockname()[1];self.rtsp=b.getsockname()[1]
        config={'api':{'listen':f'127.0.0.1:{self.api}','username':'srg','password':self.secret,'local_auth':True,'allow_paths':['/api/streams']},'rtsp':{'listen':f'127.0.0.1:{self.rtsp}','username':'srg','password':self.secret},
                'webrtc':{'listen':''},'log':{'level':'error'},'streams':{}}
        self.process=subprocess.Popen([str(self.executable.resolve()),'-config',json.dumps(config)],
             cwd=str(self.executable.resolve().parent),stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
             creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        for _ in range(40):
            if self.process.poll() is not None:break
            try:
                self._request('GET','/api/streams');return
            except Exception:time.sleep(.15)
        self._terminate();raise RuntimeError('DVR-IP engine did not start.')
    def _request(self,method,path,params=None):
        if params:path+='?'+urlencode(params)
        opener=build_opener(ProxyHandler({}))
        with opener.open(Request(f'http://127.0.0.1:{self.api}'+path,method=method,headers={'Authorization':'Basic '+base64.b64encode(('srg:'+self.secret).encode()).decode()}),timeout=3) as r:
            return r.read(1000000)
    def register(self,source):
        with self.lock:
            self._start()
            ident='srg_'+secrets.token_hex(12)
            self._request('PUT','/api/streams',{'name':ident,'src':source})
            return f'rtsp://srg:{self.secret}@127.0.0.1:{self.rtsp}/{ident}'
    def close(self):
        with self.lock:
            self.closed=True;self._terminate()
    def _terminate(self):
        if self.process:
            try:
                if self.process.poll() is None:
                    self.process.terminate()
                    try:self.process.wait(timeout=3)
                    except subprocess.TimeoutExpired:self.process.kill();self.process.wait(timeout=3)
            finally:self.process=None
