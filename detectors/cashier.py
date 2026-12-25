"""SmartRetailGuard web inference module adapted from the supplied detector."""
from __future__ import annotations

import csv
import json
import math
import os
import queue
import sys
import threading
import traceback
from collections import defaultdict, deque
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

APP = 'SmartRetailGuard | Cashier Review'
COLORS = {'cashier': '#4daaf4', 'queue': '#4cd9a4'}
ZONES = [('cashier', '1. CASHIER + WORK AREA'), ('queue', '2. CUSTOMER CHECKOUT / QUEUE')]
EVENTS = [
    ('COUNTER_TO_HIP_REVIEW', 'Possible counter-to-hip movement'),
    ('DRAWER_OPEN_NO_CUSTOMER', 'Drawer open; no customer visible'),
    ('CASH_NO_VISIBLE_HANDOVER', 'Cash visible; customer not detected'),
]
EVENT_LABELS = dict(EVENTS)
SKELETON = [(5,6),(5,7),(7,9),(6,8),(8,10),(5,11),(6,12),(11,12)]

# Current Roboflow dataset class IDs: 0=closed, 1=open. Match by NAME, never guessed IDs.
DRAWER_OPEN_NAMES = {'cash-register-open', 'drawer_open', 'open_drawer', 'drawer-open', 'drawer_opened', 'opendrawer'}
DRAWER_CLOSED_NAMES = {'cash-register-close', 'cash-register-closed', 'drawer_closed', 'drawer_close', 'closed_drawer', 'closeddrawer'}
CASH_NAMES = {'cash', 'banknote', 'banknotes', 'money'}
# Exploratory CCTV setting: low threshold retains faint predictions (e.g. 0.12).
# Temporal evidence and the cashier/queue conditions are mandatory before an event.
DRAWER_INFER_CONF = 0.05
DRAWER_INFER_IMGSZ = 1280



def project_root():
    p = Path(__file__).resolve()
    return p.parents[2] if p.parent.name.lower() == 'detection' and p.parent.parent.name.lower() == 'src' else p.parent


def in_rect(point, rect, pad=0):
    return point is not None and rect[0]-pad <= point[0] <= rect[2]+pad and rect[1]-pad <= point[1] <= rect[3]+pad


def centre(rect):
    return ((float(rect[0])+float(rect[2]))*.5, (float(rect[1])+float(rect[3]))*.5)


def intersection(a,b):
    return max(0.,min(a[2],b[2])-max(a[0],b[0]))*max(0.,min(a[3],b[3])-max(a[1],b[1]))


def ratio_inside(person_box, zone):
    area = max(1., (person_box[2]-person_box[0])*(person_box[3]-person_box[1]))
    return intersection(person_box, zone)/area


def dist(a,b):
    if a is None or b is None:
        return 1e9
    return math.hypot(a[0]-b[0], a[1]-b[1])


def hex_bgr(c):
    return (int(c[5:7],16),int(c[3:5],16),int(c[1:3],16))


def parse_persons(result):
    """Align tracked pose boxes, IDs and keypoints by returned row index."""
    out=[]
    boxes=getattr(result,'boxes',None)
    if boxes is None:
        return out
    b=boxes.xyxy.cpu().numpy()
    ids=boxes.id.int().cpu().tolist() if getattr(boxes,'id',None) is not None else [None]*len(b)
    kp=getattr(result,'keypoints',None)
    xy=kp.xy.cpu().numpy() if kp is not None else None
    cf=kp.conf.cpu().numpy() if kp is not None and kp.conf is not None else None
    for i,rect in enumerate(b):
        def joint(k):
            if xy is None or i>=len(xy) or k>=len(xy[i]):
                return None
            v=xy[i][k]
            conf=float(cf[i][k]) if cf is not None else 1.
            return (float(v[0]),float(v[1])) if conf>=.18 and v[0]>0 and v[1]>0 else None
        out.append({'box':tuple(map(float,rect)),
                    'id':ids[i] if i<len(ids) else None,
                    'joints':{j:joint(j) for j in (5,6,7,8,9,10,11,12)},
                    'row':i})
    return out


def normalize_hand_dets(data):
    """Normalize common 100DOH return shapes; never interpret hand contact as cash."""
    if data is None:
        return []
    if isinstance(data,dict):
        for key in ('hand_dets','hands','hand_boxes','hand_detections'):
            if key in data:
                data=data[key]
                break
        else:
            return []
    if isinstance(data,tuple):
        data=data[0] if data else []  # common (hand_dets, object_dets)
    if hasattr(data,'detach'):
        data=data.detach().cpu().numpy()
    if hasattr(data,'tolist'):
        data=data.tolist()
    if not isinstance(data,(list,tuple)):
        return []
    answer=[]
    for r in data:
        if isinstance(r,dict):
            box=r.get('box',r.get('bbox'))
            confidence=float(r.get('score',r.get('confidence',1)))
            contact=r.get('contact',None)
        elif isinstance(r,(tuple,list)) and len(r)>=4:
            box=r[:4]
            confidence=float(r[4]) if len(r)>=5 else 1.
            contact=r[5] if len(r)>=6 else None
        else:
            continue
        if box is None or len(box)!=4 or confidence<.30:
            continue
        if not all(math.isfinite(float(x)) for x in box):
            continue
        answer.append({'box':tuple(map(float,box)), 'score':confidence, 'contact':contact})
    return answer


class Optional100DOH:
    """Use the existing handobdet package when its compatible inference entrypoint exists.

    The user's full v11 source and checkpoints are NOT bundled in this file.
    If the wrapper returns an unknown shape, its status is explicit: not connected.
    """
    def __init__(self,shared=None):
        self.model=None
        self.method=None
        self.status='UNAVAILABLE: 100DOH handobdet installation/checkpoint not found'
        try:
            from handobdet import HandObjectDetector
            self.model=shared if shared is not None else HandObjectDetector(input_format='BGR',tresh_obj=.30,thresh_hands=.30)
            for name in ('detect','predict','__call__'):
                if callable(getattr(self.model,name,None)):
                    self.method=getattr(self.model,name)
                    break
            if self.method:
                self.status='READY: 100DOH hand-object detector'
            else:
                self.status='UNAVAILABLE: 100DOH wrapper has no supported inference method'
        except Exception as exc:
            self.status=f'UNAVAILABLE: 100DOH {type(exc).__name__}: {exc}'[:180]
            self.model=None

    def predict(self,frame):
        if self.method is None:
            return []
        try:
            raw=self.method(frame.copy(),viz=False) if getattr(self.method,'__name__','')=='detect' else self.method(frame)
            result=normalize_hand_dets(raw)
            return result
        except Exception as exc:
            self.status=f'UNAVAILABLE: 100DOH inference failed: {type(exc).__name__}: {exc}'[:180]
            self.method=None
            return []


class DrawerTemporal:
    """Smooth noisy, low-confidence YOLO drawer detections over video time.

    OPEN is an evidence-backed *candidate*, never an assertion of ground truth.
    Missing observations are UNKNOWN; they are NOT treated as CLOSED.
    """
    def __init__(self, fps):
        self.fps = max(1.0, float(fps))
        self.window_frames = max(6, round(1.15 * self.fps))
        self.open_grace_frames = max(2, round(.55 * self.fps))
        self.history = deque(maxlen=self.window_frames)
        self.state = 'UNKNOWN'
        self.last_open_positive = -10**9
        self.last_closed_positive = -10**9
        self.diag = {}

    def update(self, frame, objects, cashier_zone):
        best_open = 0.0
        best_closed = 0.0
        for label, box, confidence in objects:
            name = str(label).strip().lower()
            if name not in DRAWER_OPEN_NAMES and name not in DRAWER_CLOSED_NAMES:
                continue
            box_area = max(1., (box[2]-box[0])*(box[3]-box[1]))
            if intersection(box, cashier_zone) / box_area < .12:
                continue
            score = float(confidence)
            if name in DRAWER_OPEN_NAMES:
                best_open = max(best_open, score)
            else:
                best_closed = max(best_closed, score)

        # Competing predictions in one frame are not treated as two positive votes.
        open_vote = best_open if best_open >= .06 and best_open > best_closed * 1.15 else 0.0
        closed_vote = best_closed if best_closed >= .06 and best_closed > best_open * 1.15 else 0.0
        if open_vote:
            self.last_open_positive = frame
        if closed_vote:
            self.last_closed_positive = frame
        self.history.append((frame, open_vote, closed_vote))
        hits_open = sum(o > 0 for _,o,c in self.history)
        hits_closed = sum(c > 0 for _,o,c in self.history)
        score_open = sum(o for _,o,c in self.history)
        score_closed = sum(c for _,o,c in self.history)
        min_hits = max(3, math.ceil(.23 * len(self.history)))
        is_open = (hits_open >= min_hits and score_open >= .35 and
                   score_open > 1.4 * score_closed)
        is_closed = (hits_closed >= min_hits and score_closed >= .35 and
                     score_closed > 1.4 * score_open)
        if is_open:
            self.state = 'OPEN'
        elif is_closed:
            self.state = 'CLOSED'
        elif (self.state == 'OPEN' and frame - self.last_open_positive <= self.open_grace_frames
              and score_closed < score_open * 1.3):
            # Bridge short gaps when the open box disappears for a few frames.
            self.state = 'OPEN'
        else:
            self.state = 'UNKNOWN'

        self.diag = {'drawer_state':self.state,
                     'raw_open_conf':round(best_open,3),
                     'raw_closed_conf':round(best_closed,3),
                     'open_hits':hits_open, 'closed_hits':hits_closed,
                     'open_score':round(score_open,3),
                     'closed_score':round(score_closed,3),
                     'window_frames':len(self.history)}
        return self.diag.copy()


class CashierEngine:
    def __init__(self,zones,fps,model_classes=()):
        self.zones=zones
        self.fps=max(1.,fps)
        self.model_classes={str(s).lower().strip() for s in model_classes}
        self.has_drawer=bool(DRAWER_OPEN_NAMES & self.model_classes)
        self.has_cash=bool(CASH_NAMES & self.model_classes)
        self.active_id=None
        self.last_people=[]
        self.tracks=defaultdict(lambda:{'work':{},'work_n':defaultdict(int),'hip_n':defaultdict(int),'last':-1})
        self.drawer_no_customer_since=None
        self.drawer_episode_reported=False
        self.drawer_absent_since=None
        self.last_customer_frame=-10**9
        self.last_cashier_frame=-10**9
        self.drawer_tracker=DrawerTemporal(fps)
        self.cash_no_customer_since=None
        self.last_event={}
        self.events=[]
        self.stats=defaultdict(int)
        self.last_diag={}

    def choose_cashier(self,persons):
        zone=self.zones['cashier']
        valid=[]
        for p in persons:
            ratio=ratio_inside(p['box'],zone)
            j=p['joints']
            anchors=[j[k] for k in (5,6,11,12) if j[k] is not None]
            landmark_in=any(in_rect(a,zone,10) for a in anchors)
            if ratio>=.08 or landmark_in:
                score=ratio + (.18 if landmark_in else 0.)
                if p['id'] is not None and p['id']==self.active_id:
                    score+=.40
                valid.append((score,p))
        if not valid:
            return None
        valid.sort(key=lambda x:x[0],reverse=True)
        # If two workers overlap the marked region equally, don't accuse either.
        if len(valid)>1 and valid[0][0]-valid[1][0]<.07:
            return None
        return valid[0][1]

    def emit(self,kind,frame,description,cues):
        if frame-self.last_event.get(kind,-10**9)<round(5*self.fps):
            return None
        self.last_event[kind]=frame
        event={'event_id':len(self.events)+1,'frame':frame,
               'video_seconds':round(frame/self.fps,2),'event_type':kind,
               'label':EVENT_LABELS[kind], 'reason':description,
               'evidence':cues,'review_status':'REQUIRES_HUMAN_REVIEW'}
        self.events.append(event)
        return event

    def process(self,i,persons,hand_boxes=(),objects=()):
        """Frame level event engine; person positions and hand boxes are observations.
        objects is [(class_label, box, confidence)] from optional trained YOLO.
        """
        self.stats['frames']+=1
        cashier=self.choose_cashier(persons)
        if cashier is not None:
            self.stats['cashier_frames']+=1
        else:
            self.stats['cashier_missing_frames']+=1
        # Don't count the cashier as a customer even if selected areas overlap.
        customers=[]
        for p in persons:
            if cashier is not None and p is cashier:
                continue
            if ratio_inside(p['box'],self.zones['queue'])>=.12 or in_rect(centre(p['box']),self.zones['queue']):
                customers.append(p)
        customer_present=len(customers)>0
        if cashier is not None:
            self.last_cashier_frame=i
        if customer_present:
            self.last_customer_frame=i
        # Prevent a momentary missed customer box from generating a false alert.
        customer_recent=(i-self.last_customer_frame)<=round(.70*self.fps)
        cashier_recent=(i-self.last_cashier_frame)<=round(.35*self.fps)
        self.stats['frames_customer_visible']+=int(customer_present)
        now=[]
        if cashier is not None:
            cid=cashier['id']
            if cid is None:
                # No tracker ID -> do not invent a continuous employee trajectory.
                self.stats['cashier_without_id']+=1
            else:
                if cid!=self.active_id:
                    self.stats['cashier_track_changes']+=int(self.active_id is not None)
                    self.active_id=cid
                track=self.tracks[cid]
                j=cashier['joints']
                pts={'left':j[9],'right':j[10]}
                body_height=max(70.,cashier['box'][3]-cashier['box'][1])
                # 100DOH hand centres supplement missing/low-confidence YOLO wrists.
                combined=[]
                for hb in hand_boxes:
                    if intersection(hb['box'],cashier['box'])>0:
                        combined.append(centre(hb['box']))
                for side,wp in list(pts.items()):
                    if wp is None and combined:
                        elbow=j[7] if side=='left' else j[8]
                        if elbow is not None:
                            wp=min(combined,key=lambda h:dist(h,elbow))
                            if dist(wp,elbow)>body_height*.65:
                                wp=None
                        else:
                            wp=min(combined,key=lambda h:dist(h,centre(cashier['box'])))
                        pts[side]=wp
                # If YOLO pose cannot see wrists, we don't infer their trajectories.
                seen=sum(v is not None for v in pts.values())
                self.stats['wrist_points']+=seen
                self.stats['frames_with_hands']+=int(seen>0)
                self.stats['100doh_boxes_associated']+=len(combined)
                # Work side is whichever part of cashier rectangle faces the queue.
                cz=self.zones['cashier']; qz=self.zones['queue']
                qcx,qcy=centre(qz); ccx,ccy=centre(cz)
                dx,dy=qcx-ccx,qcy-ccy
                if abs(dx)>abs(dy):
                    mid=(cz[0]+cz[2])*.5
                    side_work=(cz[0],cz[1],mid,cz[3]) if dx<0 else (mid,cz[1],cz[2],cz[3])
                else:
                    mid=(cz[1]+cz[3])*.5
                    side_work=(cz[0],cz[1],cz[2],mid) if dy<0 else (cz[0],mid,cz[2],cz[3])
                for side,wp in pts.items():
                    if wp is None:
                        track['work_n'][side]=0
                        track['hip_n'][side]=0
                        continue
                    hips=[h for h in (j[11],j[12]) if h is not None]
                    hip_dist=min((dist(wp,h) for h in hips),default=1e9)
                    # Tolerant for overhead views but not every arm swing.
                    hip_radius=max(22.,min(65.,body_height*.22))
                    hip=bool(hips) and hip_dist<=hip_radius
                    near_counter=in_rect(wp,side_work,14)
                    # A work cue must be away from hip; don't count one fixed pose as a trajectory.
                    work=near_counter and not hip
                    track['work_n'][side]=track['work_n'][side]+1 if work else 0
                    track['hip_n'][side]=track['hip_n'][side]+1 if hip else 0
                    if track['work_n'][side]>=2:
                        self.stats['work_cue_frames']+=1
                        track['work'][side]=i
                    prev=track['work'].get(side)
                    # Last work must precede hip by at least 0.12s, and no more than 4s.
                    if (prev is not None and track['hip_n'][side]>=2 and
                            round(.12*self.fps)<=i-prev<=round(4*self.fps)):
                        self.stats['work_to_hip_sequences']+=1
                        ev=self.emit('COUNTER_TO_HIP_REVIEW',i,
                            'Same cashier hand moved from the estimated counter/work side toward the hip. '
                            'Cash or drawer contact was NOT established.',
                            ['tracked cashier ID','wrist/hand work-side observation','same-side wrist near hip',
                             'customer present' if customer_present else 'no customer detected'])
                        if ev:
                            now.append(ev)
                        track['work'].pop(side,None)
                track['last']=i
        else:
            self.active_id=None
        # Drawer observations use the original box coordinates (NOT the preview resize).
        drawer=self.drawer_tracker.update(i, objects, self.zones['cashier']) if self.has_drawer else {
            'drawer_state':'NOT CONFIGURED','raw_open_conf':0.,'raw_closed_conf':0.,
            'open_hits':0,'closed_hits':0,'window_frames':0}
        self.stats['drawer_open_raw_frames']+=int(drawer.get('raw_open_conf',0)>0)
        self.stats['drawer_closed_raw_frames']+=int(drawer.get('raw_closed_conf',0)>0)
        self.stats['drawer_temporal_open_frames']+=int(drawer['drawer_state']=='OPEN')
        self.stats['drawer_temporal_unknown_frames']+=int(drawer['drawer_state']=='UNKNOWN')

        # One notification per continuous opening episode; never infer an open
        # drawer solely because a closed drawer is not detected.
        if self.has_drawer:
            if drawer['drawer_state']=='OPEN':
                self.drawer_absent_since=None
                if cashier_recent and not customer_recent:
                    if self.drawer_no_customer_since is None:
                        self.drawer_no_customer_since=i
                    duration=i-self.drawer_no_customer_since
                    if (not self.drawer_episode_reported and
                        duration>=round(1.5*self.fps) and cashier is not None):
                        ev=self.emit('DRAWER_OPEN_NO_CUSTOMER',i,
                            'The open-drawer model produced repeated low-confidence cues, '
                            'temporally combined with a detected cashier and no detected customer. '
                            'A human must verify whether the drawer was really open.',
                            ['cashier currently detected','no customer detected in marked queue',
                             f'open-frame votes {drawer["open_hits"]}/{drawer["window_frames"]}',
                             f'open confidence sum {drawer.get("open_score",0):.2f}',
                             f'raw open conf {drawer["raw_open_conf"]:.2f}'])
                        if ev:
                            now.append(ev)
                            self.drawer_episode_reported=True
                else:
                    self.drawer_no_customer_since=None
            else:
                self.drawer_no_customer_since=None
                if self.drawer_absent_since is None:
                    self.drawer_absent_since=i
                # Unknown alone does not mean closed; reset event episode only
                # after a stable closed state or a long gap in evidence.
                if (drawer['drawer_state']=='CLOSED' or
                    i-self.drawer_absent_since>=round(2.0*self.fps)):
                    self.drawer_episode_reported=False

        cash_visible=any(
            str(label).strip().lower() in CASH_NAMES and confidence>=.35 and
            intersection(box,self.zones['cashier'])>0
            for label,box,confidence in objects
        )
        if self.has_cash:
            if cash_visible and not customer_recent:
                if self.cash_no_customer_since is None:
                    self.cash_no_customer_since=i
                if i-self.cash_no_customer_since>=round(.5*self.fps):
                    ev=self.emit('CASH_NO_VISIBLE_HANDOVER',i,
                        'Trained model detected a cash-like object at the cashier area while no customer was visible. '
                        'A missed or out-of-view handover remains possible.',
                        ['custom cash model','no customer visible'])
                    if ev: now.append(ev)
            else:
                self.cash_no_customer_since=None
        self.last_diag={'cashier_id':cashier['id'] if cashier else None,
                        'queue_count':len(customers),
                        'customer_recent':customer_recent,
                        'wrist_count':len([v for v in (cashier['joints'][9],cashier['joints'][10]) if v is not None]) if cashier else 0,
                        '100doh_count':len(hand_boxes), 'cash_visible':cash_visible,
                        **drawer}
        return now, cashier, customers


def detected_objects(model,result):
    if model is None or result is None or result.boxes is None:
        return []
    objs=[]
    for b in result.boxes:
        cls=int(b.cls.item())
        objs.append((str(model.names[cls]).lower(),tuple(map(float,b.xyxy[0].cpu().numpy())),float(b.conf.item())))
    return objs


def annotate(frame,zones,persons,cashier,customers,hands,engine,time_s,new_events,objects=()):
    img=frame.copy()
    for key,_ in ZONES:
        z=zones[key];color=hex_bgr(COLORS[key])
        cv2.rectangle(img,(int(z[0]),int(z[1])),(int(z[2]),int(z[3])),color,2)
        cv2.putText(img,key.upper(),(int(z[0]),max(21,int(z[1])-6)),cv2.FONT_HERSHEY_SIMPLEX,.58,color,2)
    for p in persons:
        color=(70,235,155) if p is cashier else ((100,200,255) if p in customers else (180,160,140))
        b=list(map(int,p['box']))
        cv2.rectangle(img,(b[0],b[1]),(b[2],b[3]),color,2)
        cv2.putText(img,('CASHIER ' if p is cashier else 'ID ')+str(p['id']),
                    (b[0],max(20,b[1]-6)),cv2.FONT_HERSHEY_SIMPLEX,.53,color,2)
        j=p['joints']
        for a,c in SKELETON:
            if j[a] is not None and j[c] is not None:
                cv2.line(img,tuple(map(int,j[a])),tuple(map(int,j[c])),color,2)
        if p is cashier:
            for k in (9,10):
                if j[k] is not None:
                    cv2.circle(img,tuple(map(int,j[k])),6,(15,225,255),-1)
    for box in hands:
        b=tuple(map(int,box['box']))
        cv2.rectangle(img,(b[0],b[1]),(b[2],b[3]),(190,90,255),2)
    for label, box, confidence in objects:
        name=str(label).strip().lower()
        if name not in DRAWER_OPEN_NAMES and name not in DRAWER_CLOSED_NAMES:
            continue
        if intersection(box,zones['cashier'])<=0:
            continue
        b=tuple(map(int,box))
        color=(50,190,255) if name in DRAWER_OPEN_NAMES else (210,210,70)
        cv2.rectangle(img,(b[0],b[1]),(b[2],b[3]),color,2)
        cv2.putText(img,f'{"OPEN" if name in DRAWER_OPEN_NAMES else "CLOSED"} {confidence:.2f}',
                    (b[0],max(48,b[1]-5)),cv2.FONT_HERSHEY_SIMPLEX,.55,color,2)
    top_label=f'{time_s:.1f}s | Cashier: {engine.last_diag.get("cashier_id")} | Queue: {len(customers)} | Drawer cue: {engine.last_diag.get("drawer_state", "UNKNOWN")}'
    cv2.rectangle(img,(0,0),(min(img.shape[1],1000),36),(17,27,44),-1)
    cv2.putText(img,top_label,(9,25),cv2.FONT_HERSHEY_SIMPLEX,.57,(255,255,255),2)
    if new_events:
        cv2.rectangle(img,(0,max(0,img.shape[0]-43)),(img.shape[1],img.shape[0]),(12,26,140),-1)
        cv2.putText(img,'CASHIER REVIEW CUE - NOT PROOF OF THEFT',
                    (9,img.shape[0]-15),cv2.FONT_HERSHEY_SIMPLEX,.63,(255,255,255),2)
    return img


