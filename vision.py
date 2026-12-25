"""Per-source tracking. Uploaded videos and camera streams share this path."""
from pathlib import Path
import sys
from detectors import shop
from model_paths import ROOT,MODELS,HAND,weights,enable_hand

def risk(score):
    return 'Urgent' if score>=9 else 'High' if score>=7 else 'Review' if score>=5 else None

LABELS={
    'SAM5_REPEATED_BENDING':'Repeated bending or squatting',
    'SAM10_HOLDING_LOOKING_AWAY':'Holding an item while looking away',
    'SAM4_HEAD_SHOULDER_CHANGES':'Repeated head or shoulder turns',
    'SAM3_REPEATED_PATROLLING':'Repeated returns to the same area',
}
HEADINGS={'Review':'Suspicious behaviour detected','High':'High-risk behaviour detected','Urgent':'Urgent behaviour review'}
DIRECT='Possible theft detected'
DIRECT_REASON='An item may have gone out of view near a bag, pocket or clothing. Please check the footage before taking action.'
def direct_alert():
    return ('Shop floor',DIRECT,'Urgent',DIRECT_REASON)

def score_title(level,score):
    return f'{HEADINGS[level]} · {score}/9 points'

def shop_alerts(events,levels):
    # Each source has its own levels. Collect simultaneous activations before
    # generating one explanation per track, even when a score jumps two bands.
    result=[];updated={}
    for e in events:
        person=e['person_id']
        if e['type']=='POSSIBLE_CONCEALMENT_REVIEW':
            result.append(direct_alert())
        elif e['type']=='BEHAVIOUR_DETECTED':
            state=levels.setdefault(person,{'seen':{},'level':None})
            code=e['module']
            if code in LABELS:state['seen'][code]=shop.WEIGHTS[code]
            score=e.get('sbs_after_event',sum(state['seen'].values()))
            updated[person,score]=dict(state['seen'])
    for (person,score),seen in updated.items():
        state=levels[person];level=risk(score)
        if level and level!=state['level']:
            state['level']=level
            rows=[f'{LABELS[k]} (+{v})' for k,v in seen.items()]
            reason=' · '.join(rows) if sum(seen.values())==score else 'Review the recorded behaviour.'
            result.append(('Shop floor',score_title(level,score),level,reason))
    return result

def owner_view(row):
    """Present old records safely without modifying saved notes or evidence."""
    import re
    if row['kind']!='Shop floor':return row
    title=row['title'];detail=row['details'] or ''
    timing=re.search(r'(?:^| · )(\d+(?:\.\d+)?s(?: from start)?)(?: · |$)',detail)
    suffix=' · '+timing.group(1) if timing else ''
    if 'concealment' in title.lower() or '100doh' in title.lower():
        return dict(row,title=DIRECT,risk='Urgent',details=DIRECT_REASON+suffix)
    old=re.fullmatch(r'Behaviour score reached (\d+)/9',title)
    if old:
        score=int(old.group(1));level=risk(score) or 'Review'
        reason=next((f'Latest observation: {LABELS[k]} (+{shop.WEIGHTS[k]})' for k,v in shop.NAMES.items() if v in detail),'Review the recorded behaviour.')
        return dict(row,title=score_title(level,score),risk=level,details=reason+suffix)
    for k,v in shop.NAMES.items():
        if v==title:return dict(row,title=LABELS[k]+' (+'+str(shop.WEIGHTS[k])+')',details='Review the recorded behaviour.'+suffix)
    return row

def cashier_alerts(events):
    ranks={'COUNTER_TO_HIP_REVIEW':'Urgent','CASH_NO_VISIBLE_HANDOVER':'High','DRAWER_OPEN_NO_CUSTOMER':'Review'}
    return [('Cashier',e['label'],ranks.get(e['event_type'],'Review'),e['reason']) for e in events]

def draw_review(frame, target):
    """Draw only the observed box belonging to the alert's own tracker."""
    if target is None:
        return
    import cv2
    tracker,pid,box,*extra=target
    h,w=frame.shape[:2]
    x,y,r,b=map(int,box)
    x,r=max(0,x),min(w-1,r)
    y,b=max(0,y),min(h-1,b)
    if x>=r or y>=b:
        return
    red=(0,0,255)
    thickness=max(3,round(min(h,w)/180))
    cv2.rectangle(frame,(x,y),(r,b),red,thickness)
    label=(f'REVIEW | Person {pid} (item review)' if tracker=='Item' else f'REVIEW | {tracker} ID {pid}')+(f' | {extra[0]}/9' if extra else '')
    size=max(.43,min(.72,w/1200))
    (tw,th),baseline=cv2.getTextSize(label,0,size,2)
    left=max(0,min(x,w-tw-8))
    top=y-th-baseline-10 if y>=th+baseline+10 else min(y,max(0,h-th-baseline-10))
    cv2.rectangle(frame,(left,top),(min(w-1,left+tw+8),min(h-1,top+th+baseline+10)),red,-1)
    cv2.putText(frame,label,(left+4,top+th+4),0,size,(255,255,255),2)

def marked_alerts(normal, alerts, active=()):
    """Each saved incident gets its own red box; preview may show all alerts."""
    marked=normal.copy()
    evidence=[]
    for alert,target in alerts:
        snapshot=normal.copy()
        draw_review(snapshot,target)
        draw_review(marked,target)
        if target is None:
            alert=(*alert[:3],alert[3]+' · No associated person box available.')
        evidence.append((*alert,snapshot))
    for target in active:
        draw_review(marked,target)
    return marked,evidence

# Only share models used for stateless prediction. Tracking YOLO instances
# and all temporal engines remain private to their camera/source. The caller
# (monitoring.py) serializes calls through its fair inference lock.
_PREDICT_MODELS={}
_HAND_MODEL=None
def shared_predict_model(path):
    from ultralytics import YOLO
    key=str(path)
    if key not in _PREDICT_MODELS:_PREDICT_MODELS[key]=YOLO(key)
    return _PREDICT_MODELS[key]

def shared_hand_model():
    global _HAND_MODEL
    if _HAND_MODEL is None:
        from handobdet import HandObjectDetector
        _HAND_MODEL=HandObjectDetector(input_format='BGR',tresh_obj=.30,thresh_hands=.30)
    return _HAND_MODEL

class Pipeline:
    def __init__(self,mode,zones,frame,fps):
        from ultralytics import YOLO
        from detectors import cashier
        self.warnings=[];self.fps=fps;self.mode=mode;self.levels={};self.advanced=None
        self.shape=frame.shape[:2]
        self.review_until={}
        h,w=self.shape
        if mode in ('shop','both'):
            self.pose=YOLO(weights('yolo26n-pose.pt'))
            self.obj=shared_predict_model(weights('yolo26n.pt'))
            self.engine=shop.BehaviourEngine(window=30.,threshold=5)
            try:
                from detectors import possible_concealment_prototype as v
                v.base.verify_100doh()
                enable_hand()
                import torch
                self.device=0 if torch.cuda.is_available() else 'cpu'
                self.advpose=shared_predict_model(v.base.find_weights('yolo11n-pose.pt'))
                self.hands=shared_hand_model()
                self.people=YOLO(weights('yolov8n.pt'))
                self.conceal=v.ConcealmentReviewEngine(fps)
                self.advanced=v
            except Exception as exc:
                print('Advanced detector unavailable:',exc,flush=True)
                self.warnings.append('Detailed hand and item tracking is unavailable. Basic checks are active.')
        if mode in ('cashier','both'):
            self.cashpose=YOLO(weights('yolo11n-pose.pt'))
            self.zones={k:tuple(round(n*(w-1 if i%2==0 else h-1)) for i,n in enumerate(v)) for k,v in zones.items()}
            drawer=next((p for p in (MODELS/'drawer.pt',MODELS/'best.pt',ROOT/'runs/detect/models/cash_drawer_training/v1/weights/best.pt') if p.is_file()),None)
            self.drawer=shared_predict_model(str(drawer)) if drawer else None
            self.cash=cashier.CashierEngine(self.zones,fps,list(self.drawer.names.values()) if self.drawer else [])
            if not self.cash.has_drawer:self.warnings.append('Drawer detection unavailable.')
            if not self.cash.has_cash:self.warnings.append('Banknote detection unavailable.')
            self.hand=None
            try:
                from detectors import combined_outputs
                combined_outputs.verify_100doh()
                enable_hand()
                self.hand=cashier.Optional100DOH(shared_hand_model())
                if not self.hand.method:print(self.hand.status,flush=True)
            except Exception as exc:print('Cashier hand assistance unavailable:',exc,flush=True)
            if not self.hand or not self.hand.method:self.warnings.append('Cashier hand tracking uses pose wrists only.')
            self.boxes=[]

    def advanced_frame(self,frame,index):
        import torch
        v=self.advanced
        h,w=self.shape
        tr=self.people.track(source=frame,tracker='botsort.yaml',persist=True,classes=[0,24,26,28],conf=.25,imgsz=416,device=self.device,verbose=False)[0]
        ps=self.advpose.predict(source=frame,conf=.25,imgsz=416,device=self.device,verbose=False)[0]
        with torch.no_grad():
            hands,obs=v.base.detect_arrays(self.hands.detect(frame.copy(),viz=False),torch)
        hb,_=v.base.usable_boxes(hands,w,h,.30)
        ob,_=v.base.usable_boxes(obs,w,h,.30,v.MAX_OBJECT_AREA)
        people,_,_=v.unpack_yolo_predictions(tr,ps,w,h,.25)
        ob,_=v.base.reject_person_lookalikes(ob,[p['box'] for p in people.values()])
        _,events=self.conceal.update(index,people,v.match_hand_object_candidates(ob,people,hb))
        for history in (self.conceal.events,self.conceal.normal_vetoes,self.conceal.expired_diagnostics):
            if len(history)>500: del history[:-100]
        # The advanced tracker has its own IDs, independent of the pose tracker.
        return [(direct_alert(),('Item',e['person_id'],people[e['person_id']]['box'])
                 if e['person_id'] in people else None) for e in events],people

    def step(self,frame,t,index):
        import cv2,numpy as np
        from detectors import cashier
        h,w=self.shape
        out=frame.copy();alerts=[];visible={}
        if self.mode in ('cashier','both'):
            people=cashier.parse_persons(self.cashpose.track(frame,persist=True,tracker='botsort.yaml',conf=.19,imgsz=960,verbose=False)[0])
            if self.hand and self.hand.method and index%3==0:
                self.boxes=self.hand.predict(frame)
                if not self.hand.method:self.warnings.append('Hand detector stopped. Using wrists only.')
            pred=self.drawer.predict(frame,conf=cashier.DRAWER_INFER_CONF,imgsz=cashier.DRAWER_INFER_IMGSZ,verbose=False)[0] if self.drawer else None
            objs=cashier.detected_objects(self.drawer,pred)
            new,staff,queue=self.cash.process(index,people,self.boxes,objs)
            if staff is not None:
                visible['Cashier',staff['id']]=('Cashier',staff['id'],staff['box'])
            for event in new:
                # Cash-object alerts alone do not identify a particular person.
                target=('Cashier',staff['id'],staff['box']) if staff is not None and event['event_type'] in ('COUNTER_TO_HIP_REVIEW','DRAWER_OPEN_NO_CUSTOMER') else None
                alerts.extend((alert,target) for alert in cashier_alerts([event]))
            out=cashier.annotate(frame,self.zones,people,staff,queue,self.boxes,self.cash,t,new,objs)
            if len(self.cash.events)>500:self.cash.events[:]=self.cash.events[-100:]
        if self.mode in ('shop','both'):
            result=self.pose.track(frame,persist=True,tracker='bytetrack.yaml',conf=.25,imgsz=640,verbose=False)[0]
            objects=shop.get_objects(self.obj.predict(frame,conf=.25,imgsz=640,verbose=False)[0],self.obj.names)
            boxes=result.boxes
            if result.keypoints is not None and boxes is not None and boxes.id is not None:
                pts=result.keypoints.xy.cpu().numpy()
                conf=result.keypoints.conf
                confs=conf.cpu().numpy() if conf is not None else np.ones(pts.shape[:2])
                for pid,box,xy,cf in zip(boxes.id.int().cpu().tolist(),boxes.xyxy.cpu().numpy(),pts,confs):
                    pos=(float(box[0]+box[2])/2/w,min(1.,float(box[3])/h))
                    signals=shop.hand_object_signals(xy,cf,box,objects)
                    events=self.engine.observe(pid,t,shop.pose_features(xy,cf),*signals,position=pos,in_roi=True,inside=.035<pos[0]<.965 and .03<pos[1]<.98)
                    target=('Shop',pid,tuple(box),self.engine.tracks[pid].score())
                    visible['Shop',pid]=target
                    alerts.extend((alert,target) for alert in shop_alerts(events,self.levels))
                    x,y,r,b=map(int,box)
                    cv2.rectangle(out,(x,y),(r,b),(20,210,255),2)
                    cv2.putText(out,f'ID {pid}  {self.engine.tracks[pid].score()}/9 points',(x,max(20,y-6)),0,.55,(20,210,255),2)
            self.engine.events.clear()
            if index%60==0:
                for pid,p in list(self.engine.tracks.items()):
                    if t-p.last>60:
                        del self.engine.tracks[pid];self.levels.pop(pid,None)
            if self.advanced:
                try:
                    advanced_alerts,people=self.advanced_frame(frame,index)
                    alerts.extend(advanced_alerts)
                    for pid,person in people.items():
                        visible['Item',pid]=('Item',pid,person['box'])
                except Exception as exc:
                    print('Advanced processing failed:',exc,flush=True)
                    self.advanced=None;self.warnings.append('Detailed hand and item tracking stopped. Basic checks continue.')
        # Keep the review visible briefly in video and live preview, but never
        # carry a box into a frame where that track is no longer observed.
        for key,until in list(self.review_until.items()):
            if key not in visible or t>until:
                del self.review_until[key]
        for _,target in alerts:
            if target is not None:
                self.review_until[target[:2]]=t+3.
        new_keys={target[:2] for _,target in alerts if target is not None}
        active=[visible[key] for key in self.review_until if key in visible and key not in new_keys]
        return marked_alerts(out,alerts,active)
