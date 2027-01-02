"""Bounded local-only diagnostics. No images stored unless the owner opts in."""
import base64
import html
import json
import os
from pathlib import Path
import threading
import time
from collections import Counter

def esc(value):return html.escape(str(value),quote=True)
def integer(value):
    try:return max(0,int(value))
    except (ValueError,TypeError,OverflowError):return 0

class Window:
    """Measurements over actual analyzed samples, not fabricated detections."""
    def __init__(self):
        self.maximum=Counter();self.events=Counter();self.queued=0;self.samples=0;self.reasons=Counter()
        self.width=0;self.height=0
    def sample(self,image,metrics,events,queued):
        self.samples+=1
        self.height,self.width=image.shape[:2]
        con=metrics.get('concealment') or {};beh=metrics.get('behaviour') or {}
        vals={'people':metrics.get('visible_detections',0),'tracked':beh.get('tracked',0),'score':beh.get('max_score',0),
              'hands':con.get('hands',0),'objects':con.get('objects',0),'candidates':con.get('candidates',0),
              'wrists':con.get('people_with_wrist',0),'near_pocket':len(con.get('near_pocket_now') or [])}
        for k,v in vals.items():self.maximum[k]=max(self.maximum[k],integer(v))
        for module,event in events:
            key=event.get('event_type') or event.get('type') or event.get('title') or module
            self.events[str(key)[:80]]+=1
        self.queued+=queued
        for row in (con.get('track_diagnostics') or [])[-8:]:
            if row.get('last_reason'):self.reasons[str(row['last_reason'])[:80]]+=1
    def summary(self):
        return {'resolution':f'{self.width}x{self.height}','samples':self.samples,
                'maxima':dict(self.maximum),'events':dict(self.events),'queued':self.queued,'reasons':dict(self.reasons.most_common(4))}

class LocalView:
    """One atomically updated HTML file. Images are latest analyzed frame only."""
    def __init__(self, directory, enabled):
        self.path=Path(directory)/'live_ai_diagnostics.html';self.enabled=bool(enabled)
        self.lock=threading.Lock();self.rows={};self.last_write=0.;self.last_image={}
        self.dirty=False;self.session=time.strftime('%Y-%m-%d %H:%M:%S')
        if self.enabled:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            self.render(force=True)
        else:
            # Do not leave a previous opt-in preview visible during a normal session.
            try:self.path.unlink(missing_ok=True)
            except OSError:pass
    def status(self,cid,name,role,status):
        if not self.enabled:return
        with self.lock:
            row=self.rows.setdefault(cid,{})
            row.update(name=name,role=role,status=status)
            if status!='Analyzing':row.pop('image',None)
            self.dirty=True
    def sample(self,cid,name,role,marked,metrics,last_summary):
        if not self.enabled:return
        now=time.monotonic()
        with self.lock:
            if now-self.last_image.get(cid,0)<1.5:return
            self.last_image[cid]=now
        image=None
        try:
            import cv2
            if marked is not None:
                h,w=marked.shape[:2];factor=min(1.,640/max(h,w))
                if factor<1:marked=cv2.resize(marked,(max(1,round(w*factor)),max(1,round(h*factor))),interpolation=cv2.INTER_AREA)
                ok,buf=cv2.imencode('.jpg',marked,[cv2.IMWRITE_JPEG_QUALITY,72])
                if ok:image=base64.b64encode(buf).decode('ascii')
        except Exception:pass
        con=metrics.get('concealment') or {};beh=metrics.get('behaviour') or {}
        with self.lock:
            row=self.rows.setdefault(cid,{})
            row.update(name=name,role=role,status='Analyzing',stamp=time.time(),image=image,
                       current={'people':integer(metrics.get('visible_detections',0)),'tracked':integer(beh.get('tracked',0)),
                                'score':integer(beh.get('max_score',0)),'hands':integer(con.get('hands',0)),
                                'objects':integer(con.get('objects',0)),'candidates':integer(con.get('candidates',0)),
                                'wrists':integer(con.get('people_with_wrist',0))},
                       summary=last_summary)
            self.dirty=True
    def delivery(self,cid,status):
        if not self.enabled:return
        with self.lock:
            self.rows.setdefault(cid,{})['delivery']=status
            self.dirty=True
    def render(self,force=False):
        if not self.enabled:return
        with self.lock:
            if not force and time.monotonic()-self.last_write<(1 if self.dirty else 3):return
            rows=[dict(row) for row in self.rows.values()]
            self.last_write=time.monotonic();self.dirty=False
        cards=[]
        for row in rows:
            stamp=row.get('stamp',0);age=time.time()-stamp if stamp else None
            fresh=age is not None and age<6 and row.get('status')=='Analyzing'
            picture=row.get('image') if fresh else None
            media=('<img alt="Annotated AI sample" src="data:image/jpeg;base64,'+picture+'">') if picture else '<div class="empty">No recent analyzed sample</div>'
            pairs=''.join('<span>'+esc(k.replace('_',' '))+' <b>'+esc(v)+'</b></span>' for k,v in row.get('current',{}).items())
            last=row.get('summary') or {}
            state=row.get('status','Waiting')
            if state=='Analyzing' and not fresh:state='Stale / waiting for analysis'
            cards.append('<article><h2>'+esc(row.get('name','Camera'))+'</h2><p>'+esc(row.get('role',''))+' · '+esc(state)+'</p>'+media+
                         '<p>'+esc(last.get('resolution','Resolution pending'))+' · '+esc(last.get('fps','—'))+' AI FPS · '+esc(last.get('delay','—'))+' s delay</p><div class="metric">'+pairs+'</div>'+
                         '<p>Last upload: '+esc(row.get('delivery','No alert generated in this session'))+'</p>'+
                         '<details><summary>Latest sample window</summary><pre>'+esc(json.dumps(last,indent=2))+'</pre></details></article>')
        page='''<!doctype html><html lang="en"><meta charset="utf-8"><meta http-equiv="refresh" content="3"><meta name="viewport" content="width=device-width,initial-scale=1"><title>SmartRetailGuard — local AI diagnostics</title><style>
body{margin:0;padding:24px;background:#edf2f8;color:#152b42;font:15px system-ui,sans-serif}h1{font-size:25px}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(310px,1fr));gap:16px}article{background:white;border:1px solid #d5e0eb;border-radius:12px;padding:16px;min-width:0}h2{margin:0;font-size:18px}p{color:#475569}img,.empty{width:100%;aspect-ratio:16/9;object-fit:contain;background:#122a42;border-radius:6px}.empty{display:grid;place-items:center;color:white}.metric{display:flex;flex-wrap:wrap;gap:8px}.metric span{background:#edf2f7;padding:5px 9px;border-radius:6px}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px}small{color:#475569}
</style><h1>SmartRetailGuard · Local AI diagnostics</h1>'''
        page+='<p>Session '+esc(self.session)+' · Latest sampled AI frames, not live video. Review indicators are not proof of theft. No diagnostic images are uploaded.</p><main>'+(''.join(cards) or '<p>Waiting for camera configurations…</p>')+'</main></html>'
        temp=self.path.with_suffix('.tmp')
        try:
            temp.write_text(page,encoding='utf-8');os.replace(temp,self.path)
        except OSError:
            with self.lock:self.dirty=True
    def close(self):
        if self.enabled:
            with self.lock:
                self.rows.clear()
                self.dirty=True
                self.session+=' (ended)'
            self.render(force=True)
