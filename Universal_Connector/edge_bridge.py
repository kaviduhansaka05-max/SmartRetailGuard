"""Local-only, token-protected raw-frame bridge to a separate GPU Python process."""
import hmac
import json
import os
from pathlib import Path
import secrets
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE=Path(__file__).resolve().parent

class EdgeBridge:
    def __init__(self,sources,host,token,report,stop,debug=False):
        self.sources=dict(sources);self.host=host;self.token=token
        self.report=report;self.stop=stop;self.debug=bool(debug);self.proc=None;self.server=None
        self.key=secrets.token_urlsafe(32)
    def handler(self):
        bridge=self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_GET(self):
                if not hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+bridge.key):
                    self.send_error(401);return
                if bridge.stop.is_set():self.send_error(410);return
                if self.path=='/health':
                    self.send_response(204);self.end_headers();return
                if not self.path.startswith('/frame/'):self.send_error(404);return
                c=bridge.sources.get(self.path[7:])
                if c is None:self.send_error(404);return
                image,stamp=c.buffer.read()
                if image is None or time.monotonic()-stamp>2:
                    self.send_response(204);self.end_headers();return
                if image.mode!='RGB':image=image.convert('RGB')
                if image.width*image.height>9_000_000:self.send_error(413);return
                raw=image.tobytes()
                try:
                    self.send_response(200)
                    self.send_header('Content-Type','application/octet-stream')
                    self.send_header('Content-Length',str(len(raw)))
                    self.send_header('X-Width',str(image.width))
                    self.send_header('X-Height',str(image.height))
                    self.send_header('X-Capture-Monotonic',str(stamp))
                    self.end_headers();self.wfile.write(raw)
                except (BrokenPipeError,ConnectionResetError,OSError):pass
        return Handler
    def run(self):
        home=Path.home()
        py=Path(os.environ.get('SRG_GPU_PYTHON',str(home/'Desktop'/'FYPP'/'LOCAL FYP'/'.venv'/'Scripts'/'python.exe')))
        root=Path(os.environ.get('SRG_AI_ROOT',str(home/'Downloads'/'SRG-Windows'/'SmartRetailGuardAI')))
        if not (root/'COMBINED OUTPUTS'/'possible_concealment_prototype.py').is_file():
            root=home/'Desktop'/'FYPP'/'LOCAL FYP'
        cache=Path(os.environ.get('SRG_ENGINE_CACHE',str(home/'Downloads'/'SmartRetailGuard_NativeEngine_Study'/'engine_cache')))
        if not py.is_file() or not (root/'COMBINED OUTPUTS'/'possible_concealment_prototype.py').is_file():
            self.report('AI not started: existing GPU Python or AI source not found. Raw sharing remains active. See integration README.');return
        try:
            self.server=ThreadingHTTPServer(('127.0.0.1',0),self.handler())
            self.server.daemon_threads=True
            threading.Thread(target=self.server.serve_forever,daemon=True).start()
            env=dict(os.environ,SRG_ENGINE_CACHE=str(cache),PYTHONUNBUFFERED='1',YOLO_AUTOINSTALL='false',SRG_AI_DEBUG='1' if self.debug else '0')
            logs=HERE/'diagnostics';logs.mkdir(exist_ok=True)
            log_path=logs/'native_adaptive_live.log'
            if log_path.exists() and log_path.stat().st_size>8_000_000:
                try:log_path.replace(logs/'native_adaptive_live.previous.log')
                except OSError:pass
            with log_path.open('ab') as log:
                log.write(('\n=== AI session '+time.strftime('%Y-%m-%d %H:%M:%S')+' | diagnostics v1 ===\n').encode());log.flush()
                self.proc=subprocess.Popen([str(py),'-u',str(HERE/'native_adaptive'/'live_worker.py')],
                   stdin=subprocess.PIPE,stdout=log,stderr=subprocess.STDOUT,cwd=str(HERE/'native_adaptive'),
                   env=env,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                payload=dict(port=self.server.server_port,key=self.key,host=self.host,token=self.token,root=str(root),ids=list(self.sources))
                self.proc.stdin.write((json.dumps(payload)+'\n').encode());self.proc.stdin.close()
                self.token=''
                self.report('Native Adaptive starting in background. Live video is independent. See diagnostics/native_adaptive_live.log.')
                while not self.stop.wait(.5):
                    if self.proc.poll() is not None:
                        self.report('AI worker exited. Check diagnostics/native_adaptive_live.log. Raw sharing remains active.');break
        except Exception as exc:
            self.report('AI startup failed ('+type(exc).__name__+'). Raw sharing remains active.')
        finally:
            if self.server:self.server.shutdown();self.server.server_close()
            if self.proc and self.proc.poll() is None:
                try:self.proc.wait(timeout=5)
                except subprocess.TimeoutExpired:self.proc.terminate();self.proc.wait(timeout=5)
            try:
                (HERE/'diagnostics'/'live_ai_diagnostics.html').unlink(missing_ok=True)
                (HERE/'diagnostics'/'live_ai_diagnostics.tmp').unlink(missing_ok=True)
            except OSError:pass
            self.token=''
    def start(self):
        threading.Thread(target=self.run,name='SRG-edge-supervisor',daemon=True).start()
