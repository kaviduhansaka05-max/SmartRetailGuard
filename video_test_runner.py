"""Loopback-only video test runner. Footage never travels to Railway."""
import os,sys,subprocess,tempfile,threading,time,json,uuid,re,math,urllib.request,urllib.parse
from pathlib import Path
from model_paths import ROOT,AI,weights

# Select the existing model environment, not the lightweight connector venv.
if __name__=='__main__' and '--serve' not in sys.argv:
    exe=AI/'.venv/Scripts/python.exe'
    chosen=str(exe) if exe.is_file() else sys.executable
    raise SystemExit(subprocess.call([chosen,str(ROOT/'video_test_runner.py'),'--serve'],cwd=ROOT))
runtime=ROOT/'.web-runtime'/sys.implementation.cache_tag
if runtime.is_dir():sys.path.insert(0,str(runtime))
if __name__=='__main__':
    import importlib.util
    if any(importlib.util.find_spec(x) is None for x in ('flask','waitress')):
        # Keep the existing AI environment unchanged; reuse the web runtime convention.
        runtime.mkdir(parents=True,exist_ok=True)
        print('Installing local web interface packages into .web-runtime (internet needed).',flush=True)
        subprocess.check_call([sys.executable,'-m','pip','install','--target',str(runtime),'Flask>=3.1,<4','waitress>=3,<4'])
        sys.path.insert(0,str(runtime))
        importlib.invalidate_caches()
    missing=[x for x in ('cv2','ultralytics','torch','numpy') if importlib.util.find_spec(x) is None]
    if missing:
        raise SystemExit('Existing AI environment is missing: '+', '.join(missing)+'. Check local_ai.json or run the tester using the original detector Python environment.')
from flask import Flask,request,abort,send_from_directory
from video_metrics import Metrics
app=Flask(__name__,static_folder=None)
app.config['MAX_CONTENT_LENGTH']=513*1024*1024
lock=threading.Lock()
state={}
MAX=512*1024*1024
ORIGIN='http://127.0.0.1:8767'
MODES=('shop','cashier','both','analytics')
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kw):return None

def validate_remote(origin,key,ticket):
    try:u=urllib.parse.urlsplit(origin)
    except ValueError:raise ValueError('Invalid website address.')
    if u.scheme!='https' or not u.hostname or u.username or u.password or u.path or u.query or u.fragment or u.port not in (None,443):
        raise ValueError('Use the public HTTPS SmartRetailGuard website.')
    if not re.fullmatch('[a-f0-9]{32}',key) or not re.fullmatch('[A-Za-z0-9_-]{43}',ticket):raise ValueError('Open a fresh test from the hosted dashboard.')
def send(origin,key,ticket,data):
    r=urllib.request.Request(origin+'/api/video-tests/'+key,data=json.dumps(data,allow_nan=False).encode(),headers={'Authorization':'Test '+ticket,'Content-Type':'application/json'},method='POST')
    with urllib.request.build_opener(NoRedirect).open(r,timeout=20) as res:return json.loads(res.read(100000))

@app.before_request
def local_only():
    if request.host!='127.0.0.1:8767':abort(403)
    if request.method=='POST' and (request.headers.get('Origin')!=ORIGIN or request.headers.get('X-SRG')!='1'):abort(403)
@app.after_request
def headers(r):
    r.headers.update({'Cache-Control':'no-store','Referrer-Policy':'no-referrer','X-Frame-Options':'DENY','X-Content-Type-Options':'nosniff','Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; media-src 'self' blob:; img-src 'self' blob:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"})
    return r
@app.get('/')
def index():return send_from_directory(ROOT/'static','video-test-local.html')
@app.get('/local/<name>')
def js(name):
    if name not in ('video-test-local.js','style.css','video-tests.css'):abort(404)
    return send_from_directory(ROOT/'static',name)
@app.get('/status/<key>')
def status(key):
    if not re.fullmatch('[a-f0-9]{32}',key) or key not in state:abort(404)
    return dict(state[key])

def check_zones(mode,z,analytics):
    needed=set()
    if mode in ('cashier','both'):needed|={'cashier','queue'}
    if analytics:needed|={'entrance','shelf','queue'}
    if not isinstance(z,dict) or not needed<=set(z) or set(z)-{'cashier','queue','entrance','shelf'}:raise ValueError('Mark all required zones.')
    for name,box in z.items():
        if not isinstance(box,list) or len(box)!=4 or any(type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1 for v in box) or box[2]-box[0]<.015 or box[3]-box[1]<.015:raise ValueError('Invalid zone rectangle.')
    return z

@app.post('/start')
def start():
    if not lock.acquire(False):return {'error':'A test is already running on this computer.'},409
    tmp=None
    try:
        spec=json.loads(request.form.get('spec','{}'))
        origin,key,ticket=(spec[k] for k in ('origin','id','ticket'))
        validate_remote(origin,key,ticket)
        mode=spec['mode'];analytics=spec.get('analytics') is True or mode=='analytics'
        if mode not in MODES:raise ValueError('Select an analysis mode.')
        z=check_zones(mode,spec.get('zones',{}),analytics)
        direction=spec.get('direction','down')
        if direction not in ('down','up','right','left'):raise ValueError('Choose an entrance direction.')
        clip=request.files.get('video')
        if not clip or Path(clip.filename or '').suffix.lower() not in ('.mp4','.mov','.mkv','.avi','.webm','.m4v'):raise ValueError('Choose a supported video.')
        tmp=tempfile.TemporaryDirectory(prefix='srg-video-test-')
        path=Path(tmp.name)/('recording'+Path(clip.filename).suffix.lower());clip.save(path)
        if not 0<path.stat().st_size<=MAX:raise ValueError('Video must be under 512 MiB.')
        import cv2
        cap=cv2.VideoCapture(str(path))
        try:ok,_=cap.read()
        finally:cap.release()
        if not ok:raise ValueError('Cannot decode this footage. Try H.264 MP4.')
        send(origin,key,ticket,{'action':'begin','mode':mode})
        state.clear();state[key]={'phase':'running','progress':0,'message':'Loading existing AI models…'}
        threading.Thread(target=analyse,args=(tmp,path,origin,key,ticket,mode,z,direction,analytics),daemon=True).start()
        return {'ok':True}
    except Exception as e:
        if tmp:tmp.cleanup()
        lock.release()
        return {'error':str(e) if isinstance(e,ValueError) else 'Cannot start test. Check the local AI environment and open a fresh test from Railway.'},400

def analyse(tmp,path,origin,key,ticket,mode,z,direction,analytics):
    cap=None;warnings=[];n=0;pending=[];total_alerts=0;last=0;queued=0
    def update(progress):
        nonlocal pending,total_alerts,queued,last
        while pending or time.monotonic()-last>2:
            chunk=pending[:50]
            result=send(origin,key,ticket,{'action':'update','progress':progress,'events':chunk})
            total_alerts=result['total'];queued+=result['queued'];pending=pending[len(chunk):]
            last=time.monotonic()
        state[key].update(progress=progress,alerts=total_alerts,queued=queued,message=f'{n} frames analysed · {total_alerts} review cues')
    try:
        import cv2
        from vision import Pipeline
        cap=cv2.VideoCapture(str(path));fps=cap.get(cv2.CAP_PROP_FPS)
        if not math.isfinite(fps) or not 1<=fps<=240:fps=25.0;warnings.append('Unknown frame rate; assumed 25 FPS.')
        count=cap.get(cv2.CAP_PROP_FRAME_COUNT);count=int(count) if math.isfinite(count) and count>0 else 0
        pipe=None;metrics=None;tracker=None
        if analytics:
            from ultralytics import YOLO
            tracker=YOLO(weights('yolov8n.pt'))
            metrics=Metrics({k:v for k,v in z.items() if k in ('entrance','queue','shelf')},direction)
        while True:
            ok,frame=cap.read()
            if not ok:break
            if n/fps>=86400:raise ValueError('Video exceeds test duration limit.')
            if mode!='analytics':
                if pipe is None:pipe=Pipeline(mode,{k:z[k] for k in ('cashier','queue')} if mode in ('cashier','both') else {},frame,fps)
                _,alerts=pipe.step(frame,n/fps,n)
                for kind,title,risk,detail,_ in alerts:
                    pending.append({'id':uuid.uuid4().hex,'kind':kind,'title':str(title)[:160],'risk':str(risk)[:40],'details':str(detail or 'Review recorded activity.')[:1500],'seconds':round(n/fps,3)})
            if metrics:
                boxes=tracker.track(frame,persist=True,classes=[0],tracker='bytetrack.yaml',conf=.25,verbose=False,imgsz=640)[0].boxes
                people=[]
                if boxes is not None and boxes.id is not None:
                    h,w=frame.shape[:2]
                    people=[(int(pid),float(b[0]+b[2])/(2*w),min(1.,float(b[3])/h)) for pid,b in zip(boxes.id.cpu().tolist(),boxes.xyxy.cpu().tolist())]
                metrics.observe(people,n/fps)
            n+=1
            if pending or time.monotonic()-last>2:update(min(99,int(100*n/count)) if count else 0)
        if not n:raise ValueError('No frames decoded.')
        if count>n+1:warnings.append('Video ended before its reported frame count.')
        if pipe:warnings.extend(pipe.warnings)
        summary={'frames':n,'duration':round(n/fps,2),'warnings':warnings[:20]}
        if metrics:summary.update(metrics.report())
        send(origin,key,ticket,{'action':'completed','summary':summary})
        state[key].update(phase='completed',progress=100,message=f'{n} frames analysed · {total_alerts} review cues · {queued} device notifications queued',summary=summary)
    except Exception:
        import traceback
        traceback.print_exc()
        msg='Analysis stopped. Check the local terminal for model, decoding, cancellation or network errors.'
        state[key].update(phase='failed',message=msg)
        try:send(origin,key,ticket,{'action':'failed','summary':{'frames':n,'error':msg}})
        except Exception:pass
    finally:
        if cap:cap.release()
        tmp.cleanup();lock.release()

if __name__=='__main__':
    from waitress import serve
    print('SmartRetailGuard video tester ready at '+ORIGIN+' — keep this window open.',flush=True)
    serve(app,host='127.0.0.1',port=8767,threads=4)
