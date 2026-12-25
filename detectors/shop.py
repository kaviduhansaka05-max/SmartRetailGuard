"""SmartRetailGuard web inference module adapted from the supplied detector."""
from __future__ import annotations

import csv
import html
import json
import math
import os
import queue
import subprocess
import sys
import threading
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

WEIGHTS = {
    'SAM5_REPEATED_BENDING': 3,
    'SAM10_HOLDING_LOOKING_AWAY': 2,
    'SAM4_HEAD_SHOULDER_CHANGES': 2,
    'SAM3_REPEATED_PATROLLING': 2,
}
NAMES = {
    'SAM5_REPEATED_BENDING': 'Repeated bending / squatting',
    'SAM10_HOLDING_LOOKING_AWAY': 'Product near hand + looking elsewhere',
    'SAM4_HEAD_SHOULDER_CHANGES': 'Repeated head / shoulder changes',
    'SAM3_REPEATED_PATROLLING': 'Repeated patrolling / looping',
}
RULES = {
    'SAM5_REPEATED_BENDING': '2 not-bent to bent transitions in a sliding 30s window; knee angle <=120 deg OR torso lean >38 deg.',
    'SAM10_HOLDING_LOOKING_AWAY': 'Object near wrist for >=0.6s, 2 head proxy changes while holding, and recently observed wrist-object proximity.',
    'SAM4_HEAD_SHOULDER_CHANGES': '3 left/right head proxy changes OR 3 shoulder-line tilt changes >=14 deg in a 30s window.',
    'SAM3_REPEATED_PATROLLING': '2 screen-coordinate leave-and-return cycles in a 30s window.',
}
PRODUCTS = {'bottle', 'cup', 'book', 'cell phone', 'apple', 'banana', 'orange',
            'sandwich', 'remote', 'toothbrush', 'scissors', 'product',
            'merchandise', 'item', 'package', 'box', 'carton', 'packet', 'snack'}
BAGS = {'backpack', 'handbag', 'suitcase', 'bag', 'shopping bag'}
EXTS = {'.mp4', '.avi', '.mov', '.mkv', '.m4v', '.wmv', '.mpeg', '.mpg', '.webm'}
EDGES = [(5,6),(5,7),(7,9),(6,8),(8,10),(5,11),(6,12),(11,12),
         (11,13),(13,15),(12,14),(14,16),(0,1),(0,2),(1,3),(2,4),(0,5),(0,6)]


def project_root():
    # LOCAL FYP/src/detection/filename.py; also works outside that tree.
    p = Path(__file__).resolve()
    return p.parents[2] if p.parent.name == 'detection' and p.parent.parent.name == 'src' else p.parent


def open_file(path):
    p = Path(path)
    if not p.exists():
        return False
    if sys.platform == 'win32':
        os.startfile(str(p))
    elif sys.platform == 'darwin':
        subprocess.Popen(['open', str(p)])
    else:
        subprocess.Popen(['xdg-open', str(p)])
    return True


def valid_joint(xy, conf, j, min_conf=.32):
    import numpy as np
    return (j < len(xy) and j < len(conf) and float(conf[j]) >= min_conf
            and np.isfinite(xy[j]).all() and xy[j][0] > 0 and xy[j][1] > 0)


def draw_skeleton(frame, xy, conf):
    import cv2
    ok = [i for i in range(min(17, len(xy))) if valid_joint(xy, conf, i)]
    for a, b in EDGES:
        if a in ok and b in ok:
            cv2.line(frame, tuple(map(int, xy[a][:2])), tuple(map(int, xy[b][:2])),
                     (60, 240, 110), 3, cv2.LINE_AA)
    for i in ok:
        x, y = map(int, xy[i][:2])
        cv2.circle(frame, (x,y), 4, (0,180,255), -1, cv2.LINE_AA)
        cv2.putText(frame, str(i), (x+5,y-4), cv2.FONT_HERSHEY_SIMPLEX, .30,
                    (255,255,255), 1, cv2.LINE_AA)
    return len(ok)


def angle_deg(a, center, b):
    import numpy as np
    u, v = a-center, b-center
    length = float(np.linalg.norm(u)*np.linalg.norm(v))
    if length < 1:
        return None
    return float(math.degrees(math.acos(float(np.clip(np.dot(u,v)/length,-1,1)))))


def pose_features(xy, cf):
    import numpy as np
    v = lambda i: valid_joint(xy, cf, i)
    head = shoulder = bent = lean = None
    knees = []
    if all(v(i) for i in (0,5,6)):
        mid = (xy[5]+xy[6])/2
        width = max(float(np.linalg.norm(xy[6]-xy[5])),1.)
        value = float((xy[0][0]-mid[0])/width)
        head = -1 if value < -.18 else (1 if value > .18 else 0)
    if all(v(i) for i in (5,6)):
        shoulder = math.degrees(math.atan2(float(xy[6][1]-xy[5][1]),
                                            float(xy[6][0]-xy[5][0])))
    for hip,knee,ankle in ((11,13,15),(12,14,16)):
        if all(v(i) for i in (hip,knee,ankle)):
            a=angle_deg(xy[hip],xy[knee],xy[ankle])
            if a is not None: knees.append(a)
    if all(v(i) for i in (5,6,11,12)):
        diff=(xy[5]+xy[6])/2 - (xy[11]+xy[12])/2
        lean=math.degrees(math.atan2(abs(float(diff[0])),max(abs(float(diff[1])),1.)))
    if knees or lean is not None:
        bent=bool((knees and min(knees)<=120) or (lean is not None and lean>38))
    return dict(bent=bent, head=head, shoulder=shoulder, wrists=v(9) or v(10),
                knee=min(knees) if knees else None, lean=lean)


def get_objects(result, names):
    found=[]
    for b in (result.boxes or []):
        label=str(names[int(b.cls.item())]).lower().strip()
        if label in PRODUCTS or label in BAGS:
            found.append((label,b.xyxy[0].cpu().numpy(),float(b.conf.item())))
    return found


def dist_point_to_rect(p, bb):
    x,y=map(float,p[:2]); a,b,c,d=map(float,bb)
    return math.hypot(max(a-x,0,x-c),max(b-y,0,y-d))


def hand_object_signals(xy,cf,person_box,objects):
    import numpy as np
    x1,y1,x2,y2=map(float,person_box)
    w,h=max(1,x2-x1),max(1,y2-y1)
    hands=[xy[j] for j in (9,10) if valid_joint(xy,cf,j)]
    matched=[]
    for label,bb,confidence in objects:
        if label not in PRODUCTS: continue
        cx,cy=float(bb[0]+bb[2])/2,float(bb[1]+bb[3])/2
        if (x1-.08*w <= cx <= x2+.08*w and y1-.08*h <= cy <= y2+.08*h
                and any(dist_point_to_rect(hand,bb)<max(18,.11*h) for hand in hands)):
            matched.append((label,confidence))
    item=max(matched,key=lambda x:x[1])[0] if matched else ''
    near_hip=False
    for hand in hands:
        if any(valid_joint(xy,cf,j) and np.linalg.norm(hand-xy[j])<max(20,.14*h)
               for j in (11,12)):
            near_hip=True
        for label,bb,_ in objects:
            if label in BAGS and x1-.2*w <= float(bb[0]+bb[2])/2 <= x2+.2*w:
                if dist_point_to_rect(hand,bb)<max(23,.14*h): near_hip=True
    return bool(item),item,near_hip

@dataclass
class Track:
    id: int
    started: float
    last: float
    samples: int=0
    pose_samples: int=0
    wrist_samples: int=0
    head_samples: int=0
    bend_samples: int=0
    roi_samples: int=0
    bend_prev: bool|None=None
    bend_times: deque=field(default_factory=deque)
    head_prev: int|None=None
    head_times: deque=field(default_factory=deque)
    hold_head_times: deque=field(default_factory=deque)
    shoulder_prev: float|None=None
    shoulder_times: deque=field(default_factory=deque)
    last_head_event: float=-999.
    last_shoulder_event: float=-999.
    hold_start: float|None=None
    last_held: float|None=None
    longest_hold: float=0.
    held_confirmed: bool=False
    hip_at: float|None=None
    loss_at: float|None=None
    conceal_active: bool=False
    conceal_times: list=field(default_factory=list)
    anchor: tuple|None=None
    anchor_at: float=0.
    previous_point: tuple|None=None
    left_anchor: bool=False
    travelled: float=0.
    return_times: deque=field(default_factory=deque)
    activated: dict=field(default_factory=dict)
    evidence: dict=field(default_factory=dict)
    sample_image: str|None=None
    review_sent: bool=False
    bends_count: int=0
    heads_count: int=0
    shoulders_count: int=0
    returns_count: int=0
    last_knee: float|None=None
    last_lean: float|None=None

    def score(self):
        return sum(WEIGHTS[k] for k in self.activated)


class BehaviourEngine:
    def __init__(self, window=30., threshold=5):
        self.window=window
        self.threshold=threshold
        self.tracks={}
        self.events=[]

    def observe(self, pid,t,feat,held=False,item='',near_hip=False,position=None,in_roi=False,inside=True):
        p=self.tracks.setdefault(pid,Track(pid,t,t))
        p.last=t;p.samples+=1
        bent,head,shoulder=feat['bent'],feat['head'],feat['shoulder']
        p.last_knee=feat['knee'];p.last_lean=feat['lean']
        if bent is not None or head is not None or shoulder is not None:
            p.pose_samples+=1
        if bent is not None:
            p.bend_samples+=1
            if bent and p.bend_prev is False:
                p.bend_times.append(t);p.bends_count+=1
            p.bend_prev=bent
        if feat['wrists']:p.wrist_samples+=1
        if held:
            if p.hold_start is None or (p.last_held is not None and t-p.last_held>.75):
                p.hold_start=t;p.held_confirmed=False;p.conceal_active=False
            p.last_held=t;p.loss_at=None
            duration=t-p.hold_start
            p.longest_hold=max(duration,p.longest_hold)
            if duration>=.55:p.held_confirmed=True
        elif p.last_held is not None and t-p.last_held>.75:
            p.hold_start=None
        recent_hold=p.last_held is not None and t-p.last_held<=.65
        if head is not None:
            p.head_samples+=1
            if head in (-1,1):
                if p.head_prev in (-1,1) and head!=p.head_prev and t-p.last_head_event>=.35:
                    p.head_times.append(t);p.heads_count+=1;p.last_head_event=t
                    if recent_hold:p.hold_head_times.append(t)
                p.head_prev=head
        if shoulder is not None:
            if (p.shoulder_prev is not None and abs(shoulder-p.shoulder_prev)>=14
                    and t-p.last_shoulder_event>=.4):
                p.shoulder_times.append(t);p.shoulders_count+=1;p.last_shoulder_event=t
            if p.shoulder_prev is None or abs(shoulder-p.shoulder_prev)>=14:
                p.shoulder_prev=shoulder
        if near_hip and recent_hold:p.hip_at=t
        if in_roi and position is not None:
            p.roi_samples+=1
            if p.anchor is None:
                p.anchor=position;p.anchor_at=t;p.previous_point=position
            else:
                move=math.dist(position,p.previous_point or position)
                if move>.32:
                    p.anchor=position;p.anchor_at=t;p.left_anchor=False;p.travelled=0.
                else:
                    p.travelled+=move
                    away=math.dist(position,p.anchor)
                    if away>=.14:p.left_anchor=True
                    if p.left_anchor and away<=.075 and p.travelled>=.28 and t-p.anchor_at>=2.5:
                        p.return_times.append(t);p.returns_count+=1
                        p.anchor_at=t;p.left_anchor=False;p.travelled=0.
                p.previous_point=position
        else:
            p.anchor=None;p.previous_point=None;p.left_anchor=False;p.travelled=0.
        for history in (p.bend_times,p.head_times,p.hold_head_times,p.shoulder_times,p.return_times):
            while history and history[0]<t-self.window:history.popleft()
        new=[]
        hip_recent=p.hip_at is not None and 0<=t-p.hip_at<=1.3
        if (not held and p.held_confirmed and p.last_held is not None
                and t-p.last_held<=1.5 and hip_recent and p.loss_at is None and inside):
            p.loss_at=t
        if held:p.loss_at=None
        if (not held and p.loss_at is not None and t-p.loss_at>=.7
                and hip_recent and inside and not p.conceal_active):
            p.conceal_active=True;p.held_confirmed=False;p.loss_at=None
            p.conceal_times.append(t)
            new.append(dict(time_s=round(t,2),person_id=pid,type='POSSIBLE_CONCEALMENT_REVIEW',
                            module='POSSIBLE_CONCEALMENT_REVIEW',penalty_points=0,
                            note='Object near wrist -> wrist near hip/bag -> object not detected. Occlusion is possible; not proof of theft.'))
        if not inside:p.loss_at=None
        conditions={
            'SAM5_REPEATED_BENDING':len(p.bend_times)>=2,
            'SAM10_HOLDING_LOOKING_AWAY':p.longest_hold>=.6 and len(p.hold_head_times)>=2 and recent_hold,
            'SAM4_HEAD_SHOULDER_CHANGES':len(p.head_times)>=3 or len(p.shoulder_times)>=3,
            'SAM3_REPEATED_PATROLLING':len(p.return_times)>=2,
        }
        for key,yes in conditions.items():
            if yes and key not in p.activated:
                p.activated[key]=round(t,2)
                new.append(dict(time_s=round(t,2),person_id=pid,type='BEHAVIOUR_DETECTED',
                                module=key,penalty_points=WEIGHTS[key],note=RULES[key]))
        if p.score()>=self.threshold and not p.review_sent:
            p.review_sent=True
            new.append(dict(time_s=round(t,2),person_id=pid,type='SBS_REVIEW_THRESHOLD_REACHED',
                            module=None,penalty_points=0,
                            note='Experimental score threshold reached; requires human review.'))
        for e in new:e['sbs_after_event']=p.score()
        self.events.extend(new)
        return new


def create_advanced_models(v11):
    """Load 100DOH and YOLO11 once per batch. Fresh person tracker per clip."""
    import torch
    from ultralytics import YOLO
    from handobdet import HandObjectDetector
    v11.base.verify_100doh()
    device = 0 if torch.cuda.is_available() else 'cpu'
    pose = YOLO(v11.base.find_weights('yolo11n-pose.pt'))
    hands = HandObjectDetector(input_format='BGR', tresh_obj=.30, thresh_hands=.30)
    return device, pose, hands


