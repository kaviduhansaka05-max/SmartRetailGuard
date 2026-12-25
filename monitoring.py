"""Local single-process live workers and recorded footage jobs."""
import json, logging, threading, time, uuid, re, os
from collections import deque
from pathlib import Path
from flask import request, abort, send_file
from werkzeug.utils import secure_filename
from vision import Pipeline

BASE=Path(__file__).resolve().parent
JOBS=BASE/'footage_jobs'
EVIDENCE=BASE/'private_evidence'
SETTINGS=BASE/'camera_analysis.json'
for folder in (JOBS,EVIDENCE):folder.mkdir(exist_ok=True)
lock=threading.RLock()
class FairInferenceLock:
    """Serialize inference fairly so one active camera cannot monopolize the GPU."""
    def __init__(self):
        self.condition=threading.Condition()
        self.waiters=deque()
        self.busy=False
    def __enter__(self):
        ticket=object()
        with self.condition:
            self.waiters.append(ticket)
            self.condition.wait_for(lambda:not self.busy and self.waiters[0] is ticket)
            self.waiters.popleft()
            self.busy=True
        return self
    def __exit__(self,*args):
        with self.condition:
            self.busy=False
            self.condition.notify_all()
inference=FairInferenceLock()
live={}
upload_slot=threading.Lock()
MAX=512*1024*1024
modes=('shop','cashier','both')
def read(p):
    return json.loads(p.read_text(encoding='utf8'))
def write(p,d):
    tmp=p.with_suffix('.part')
    tmp.write_text(json.dumps(d,default=str,ensure_ascii=False),encoding='utf8')
    os.replace(tmp,p)
settings=read(SETTINGS) if SETTINGS.exists() else {}

def check_zones(mode,z):
    if mode not in ('cashier','both'):return {}
    try:
        for k in ('cashier','queue'):
            a,b,c,d=z[k]
            if not all(type(x) in (int,float) and 0<=x<=1 for x in (a,b,c,d)) or c-a<.015 or d-b<.015:raise ValueError
        return {k:z[k] for k in ('cashier','queue')}
    except (KeyError,TypeError,ValueError):abort(400)

def camera_info(i):
    with lock:
        m=settings.get(i,{'mode':'off','zones':{}})
        s=live.get(i,{})
        return dict(m,info=s.get('info','Choose analysis mode' if m['mode']=='off' else 'Waiting for frames'),warnings=s.get('warnings',[]),processed=s.get('count',0),last=s.get('last',0))

def jpeg(frame):
    import cv2
    ok,img=cv2.imencode('.jpg',frame)
    if not ok:raise RuntimeError('Could not encode snapshot')
    return img.tobytes()

def save_events(source,alerts,t,marked,stamp):
    records=[]
    for kind,title,rank,detail,snapshot in alerts:
        key=uuid.uuid4().hex
        path=EVIDENCE/(key+'.jpg')
        path.write_bytes(jpeg(snapshot))
        msg=f'{detail} · {t:.2f}s from start · Human review required'
        publish(key,source,kind,title,rank,msg,stamp)
        records.append(dict(id=key,source=source,kind=kind,title=title,risk=rank,details=msg,seconds=t,observed=stamp))
    return records

def preview(i,raw):
    with lock:
        state=live.get(i,{})
        stamp,marked=state.get('preview',(0,None))
        if marked is not None and time.time()-stamp<.65 and not state.get('failed'):
            return marked
    return raw

def receive(i,stamp,raw):
    with lock:
        config=settings.get(i,{'mode':'off','zones':{}})
        if config['mode']=='off':return
        s=live.get(i)
        if not s or (s.get('failed') and stamp-s['failed']>30):
            s=live[i]=dict(info='Loading detector',count=0,wake=threading.Event())
            threading.Thread(target=watch,args=(i,s,config),daemon=True).start()
        s['latest']=(stamp,raw)
        s['wake'].set()

def watch(i,s,config):
    try:
        import cv2,numpy as np
        pipe=None;prev=0;index=-1;last_run=0
        while True:
            if not s['wake'].wait(16):
                with lock:
                    if live.get(i) is not s:return
                    if s['wake'].is_set():continue
                    live.pop(i);return
            # Limit each camera's requests, with no accumulating frame queue.
            delay=.25-(time.monotonic()-last_run)
            if delay>0:time.sleep(delay)
            with inference:
                # Read the freshest frame after waiting for the shared GPU.
                with lock:
                    if live.get(i) is not s:return
                    s['wake'].clear()
                    stamp,raw=s['latest']
                if time.time()-stamp>3:continue
                frame=cv2.imdecode(np.frombuffer(raw,np.uint8),cv2.IMREAD_COLOR)
                if frame is None:continue
                if pipe is None or pipe.shape!=frame.shape[:2] or stamp-prev>15:
                    s['info']='Loading detector'
                    pipe=Pipeline(config['mode'],config['zones'],frame,8)
                    origin=stamp;index=-1
                    # Model initialization can take seconds. Do not analyse
                    # that stale first frame; use the newest pending frame.
                    if time.time()-stamp>3:
                        prev=stamp;continue
                t=stamp-origin
                index=max(index+1,round(t*8))
                prev=stamp
                marked,events=pipe.step(frame,t,index)
                last_run=time.monotonic()
            encoded=jpeg(marked)
            with lock:
                if live.get(i) is not s:return
                s.update(info='Analysing',count=s['count']+1,last=stamp,warnings=pipe.warnings.copy(),preview=(stamp,encoded))
            save_events(i,events,t,marked,stamp)
    except Exception:
        logging.exception('Camera analysis failed for %s',i)
        s.update(info='Analysis failed. Check server log. Retrying in 30 s.',failed=time.time())

def analyse(job,spec):
    cap=writer=None
    try:
        import cv2,math
        cap=cv2.VideoCapture(str(job/spec['file']))
        fps=cap.get(cv2.CAP_PROP_FPS)
        if not math.isfinite(fps) or not 1<=fps<=240:fps=25.
        total=int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        n=0;events=[];last=0
        while True:
            ok,frame=cap.read()
            if not ok:break
            if not n:
                with inference:pipe=Pipeline(spec['mode'],spec['zones'],frame,fps)
                h,w=frame.shape[:2]
                writer=cv2.VideoWriter(str(job/'analysis.mp4'),cv2.VideoWriter_fourcc(*'mp4v'),fps,(w,h))
                if not writer.isOpened():raise RuntimeError('MP4 writer failed')
            with inference:marked,alerts=pipe.step(frame,n/fps,n)
            writer.write(marked)
            events.extend(save_events('Upload: '+spec['name'],alerts,n/fps,marked,time.time()))
            n+=1
            if time.monotonic()-last>1:
                last=time.monotonic()
                write(job/'state.json',dict(phase='running',progress=dict(message=f'{n} frames analysed · {len(events)} alerts. '+ ' '.join(pipe.warnings),percent=round(100*n/total) if total else None)))
            time.sleep(.001)
        if not n:raise RuntimeError('No frames decoded')
        writer.release()
        warnings=pipe.warnings.copy()
        if total>n+1:warnings.append('Video ended early. Only decoded frames were analysed.')
        (job/'marked.jpg').write_bytes(jpeg(marked))
        write(job/'report.json',dict(source=spec['name'],mode=spec['mode'],frames=n,events=events,warnings=warnings))
        write(job/'state.json',dict(phase='completed',events=len(events),added=len(events),annotated=True,warnings=warnings))
    except Exception:
        logging.exception('Upload analysis failed for %s',job.name)
        write(job/'state.json',dict(phase='failed',message='Analysis stopped. Check the website terminal for missing models, video or database errors.'))
    finally:
        if cap is not None:cap.release()
        if writer is not None:writer.release()
        upload_slot.release()

def directory(id):
    if not re.fullmatch('[a-f0-9]{32}',id):abort(404)
    job=JOBS/id
    if not (job/'input.json').is_file():abort(404)
    return job

def install(app,callback,frames):
    global publish
    publish=callback
    @app.post('/analysis/<i>')
    def set_camera(i):
        d=request.json;mode=d.get('mode')
        if i not in frames or mode not in (*modes,'off'):abort(400)
        z=check_zones(mode,d.get('zones'))
        with lock:
            settings[i]=dict(mode=mode,zones=z)
            write(SETTINGS,settings)
            old=live.pop(i,None)
            if old:old['wake'].set()
            stamp,raw=frames[i]
            if time.time()-stamp<15:receive(i,stamp,raw)
        return {'ok':True}
    @app.get('/evidence/<id>')
    def evidence(id):
        if not re.fullmatch('[0-9a-f]{32}',id):abort(404)
        p=EVIDENCE/(id+'.jpg')
        if not p.exists():abort(404)
        return send_file(p)
    @app.post('/footage/upload')
    def footage_upload():
        import cv2
        mode=request.form.get('mode');clip=request.files.get('footage')
        if mode not in modes or not clip or not clip.filename:abort(400)
        suffix=Path(clip.filename).suffix.lower()
        if suffix not in ('.mp4','.avi','.mov','.mkv','.m4v','.webm','.wmv','.mpeg','.mpg'):abort(400)
        job=JOBS/uuid.uuid4().hex;job.mkdir()
        file=job/('video'+suffix);clip.save(file)
        if file.stat().st_size>MAX:file.unlink();abort(413)
        cap=cv2.VideoCapture(str(file))
        try:ok,frame=cap.read()
        finally:cap.release()
        if not ok:
            file.unlink();job.rmdir()
            return {'error':'Cannot decode the video. Try an H.264 MP4.'},400
        (job/'preview.jpg').write_bytes(jpeg(frame))
        write(job/'input.json',dict(file=file.name,mode=mode,name=secure_filename(clip.filename) or file.name))
        write(job/'state.json',dict(phase='ready'))
        return {'id':job.name}
    @app.get('/footage/job/<id>')
    def job_info(id):
        job=directory(id);d=read(job/'state.json')
        if d['phase']=='running' and d.get('instance')!=instance and job.name not in current:
            return dict(phase='failed',message='Analysis interrupted. Add the footage again.')
        return d
    instance=uuid.uuid4().hex
    current=set()
    @app.post('/footage/job/<id>/run')
    def run_job(id):
        job=directory(id);spec=read(job/'input.json')
        spec['zones']=check_zones(spec['mode'],request.json.get('zones'))
        if not upload_slot.acquire(False):return {'error':'A recording is already being analysed. Please wait.'},409
        if read(job/'state.json')['phase']!='ready':
            upload_slot.release();abort(409)
        current.clear();current.add(id)
        write(job/'state.json',dict(phase='running',instance=instance))
        threading.Thread(target=analyse,args=(job,spec),daemon=True).start()
        return {'ok':True}
    @app.get('/footage/job/<id>/asset/<kind>')
    def job_asset(id,kind):
        job=directory(id)
        name={'input':read(job/'input.json')['file'],'preview':'preview.jpg','marked':'marked.jpg','report':'report.json','annotated':'analysis.mp4'}.get(kind)
        if not name or not (job/name).is_file():abort(404)
        return send_file(job/name,as_attachment=kind in ('report','annotated'))
