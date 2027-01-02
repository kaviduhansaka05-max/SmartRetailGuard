"""One GPU model bank; independent per-camera trackers and original rule engines."""
from pathlib import Path
import importlib.util
import sys
import inspect
from types import SimpleNamespace
import math
import cv2
import numpy as np
import torch
from ultralytics import YOLO
from ultralytics.trackers.byte_tracker import BYTETracker
from ultralytics.trackers.bot_sort import BOTSORT
from ultralytics.trackers.basetrack import BaseTrack


def load_module(name, filename):
    spec = importlib.util.spec_from_file_location(name,filename)
    if spec is None or spec.loader is None: raise ImportError(str(filename))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def tracker(kind, rate):
    # Keep other camera ID allocations intact if Ultralytics resets its global counter on init.
    old = getattr(BaseTrack,'_count',0)
    args = SimpleNamespace(track_high_thresh=.25, track_low_thresh=.1,
        new_track_thresh=.25, track_buffer=30, match_thresh=.8, fuse_score=True,
        gmc_method='sparseOptFlow', proximity_thresh=.5, appearance_thresh=.8,
        with_reid=False, model='auto')
    cls = BYTETracker if kind=='byte' else BOTSORT
    kwargs = {'args':args}
    if 'frame_rate' in inspect.signature(cls).parameters:
        kwargs['frame_rate']=max(1,round(rate))
    else:
        args.track_buffer=max(3,round(rate))
    try: obj=cls(**kwargs)
    finally: BaseTrack._count=max(old,getattr(BaseTrack,'_count',0))
    return obj


def tracked_result(result, associator, image):
    result = result.cpu()
    if result.boxes is None: return result[:0]
    tracks = np.asarray(associator.update(result.boxes.numpy(),image))
    if not tracks.size: return result[:0]
    if tracks.ndim!=2 or tracks.shape[1]!=8:
        raise RuntimeError('Unexpected Ultralytics tracking result shape: '+str(tracks.shape))
    idx = tracks[:,-1].astype(int)
    if np.any(idx<0) or np.any(idx>=len(result.boxes)):
        raise RuntimeError('Tracker source index mismatch')
    subset=result[idx]
    subset.update(boxes=torch.as_tensor(tracks[:,:-1],dtype=torch.float32))
    return subset


def pixel_rect(r,w,h):
    return tuple(round(v*s) for v,s in zip(r,(w,h,w,h)))


def pixel_zones(zones,w,h):
    out=[]
    for z in zones:
        item=dict(z)
        item['points']=[[round(x*w),round(y*h)] for x,y in z['points']]
        if z.get('inside_point') is not None:
            x,y=z['inside_point']; item['inside_point']=[round(x*w),round(y*h)]
        out.append(item)
    return out

class LegacyModels:
    def __init__(self, root, rates, fp16=True):
        if not torch.cuda.is_available(): raise RuntimeError('CUDA not available; use working RTX 4050 environment')
        self.root=Path(root).resolve(); self.rates=rates; self.fp16=fp16
        self.device=0
        combined=self.root/'COMBINED OUTPUTS'
        sys.path.insert(0,str(combined))
        sys.path.insert(0,str(self.root/'third_party'/'hand_object_detector_pytorch'))
        self.beh=load_module('srg_v2_original_behaviour', self.root/'final working outputs'/'final output test1shoplift.py')
        self.cash=load_module('srg_v2_original_cashier',self.root/'src'/'detection'/'cashier_anomaly_detector.py')
        self.zone=load_module('srg_v2_original_zones',self.root/'src'/'zones'/'smartretailguard_zone_dashboard.py')
        self.con=load_module('srg_v2_original_concealment',combined/'possible_concealment_prototype.py')
        self.base=self.con.base
        # The original module guesses the root using a datasets directory; V2 deliberately has none.
        self.base.ROOT=self.root
        self.bank={}
        self.hand_model=None
        self.paths={
            'pose26': self.root/'yolo26n-pose.pt',
            'object26':self.root/'yolo26n.pt',
            'pose11':self.root/'yolo11n-pose.pt',
            'person8':self.root/'yolov8n.pt',
            'drawer':self.root/'models'/'cash_drawer_best.pt'}
        for p in self.paths.values():
            if not p.is_file(): raise FileNotFoundError(str(p))
    def model(self,key):
        if key not in self.bank:
            self.bank[key]=YOLO(str(self.paths[key]))
        return self.bank[key]
    def predict(self,key,img,size,conf,classes=None):
        return self.model(key).predict(img,imgsz=size,conf=conf,classes=classes,device=0,half=self.fp16,verbose=False)[0]
    def hands(self,img):
        if self.hand_model is None:
            from handobdet import HandObjectDetector
            import handobdet
            # Fail explicitly if the installed editable package resolves outside the copied project.
            if not Path(handobdet.__file__).resolve().is_relative_to(self.root):
                raise RuntimeError('handobdet did not resolve to the copied V2 dependency')
            self.hand_model=HandObjectDetector(input_format='BGR',tresh_obj=.30,thresh_hands=.30)
        return self.hand_model.detect(img.copy(),viz=False)
    def new_camera(self,item): return CameraLogic(self,item)

class CameraLogic:
    def __init__(self,modelbank,item):
        self.m=modelbank; self.item=item; self.state={}; self.metrics={}; self.preview=None; self.preview_meta=None
        self.entry_total=0; self.exit_total=0; self.resets={}
        self.last_hand_packet=None; self.last_hand_result=None
    def reset(self,task,packet):
        self.resets[task]=self.resets.get(task,0)+1
        h,w=packet.image.shape[:2]; rate=self.m.rates[task]
        st={'epoch':packet.epoch,'start':packet.source_time,'last':None,'size':(w,h),'index':-1}
        if task=='core':
            st.update(tracker=tracker('byte',rate),
                      behaviour=self.m.beh.BehaviourEngine(),
                      stable=self.m.zone.StablePersonTracker(rate,w,h),
                      zone=self.m.zone.PeopleZoneEngine(pixel_zones(self.item.get('zones',[]),w,h),rate,w,h))
        elif task=='concealment':
            st.update(tracker=tracker('bot',rate),engine=self.m.con.ConcealmentReviewEngine(rate,enable_context_veto=True,enable_precision_veto=True))
        else:
            zones={k:pixel_rect(v,w,h) for k,v in self.item['cashier_zones'].items()}
            names=self.m.model('drawer').names
            names=names.values() if isinstance(names,dict) else names
            st.update(tracker=tracker('bot',rate),engine=self.m.cash.CashierEngine(zones,rate,names),zones=zones)
        self.state[task]=st
        return st
    def prepare(self,task,packet):
        st=self.state.get(task); h,w=packet.image.shape[:2]
        # Do not turn prolonged missing coverage into disappearance evidence.
        gap=max(1.0,2.5/self.m.rates[task])
        if (st is None or st['epoch']!=packet.epoch or st['size']!=(w,h)
                or (st['last'] is not None and (packet.source_time<=st['last'] or packet.source_time-st['last']>gap))):
            st=self.reset(task,packet)
        idx=max(st['index']+1,round((packet.source_time-st['start'])*self.m.rates[task]))
        st['last']=packet.source_time; st['index']=idx
        return st,idx
    def process(self,task,packet):
        st,idx=self.prepare(task,packet)
        with torch.inference_mode():
            if task=='core': return self.core(st,idx,packet)
            if task=='concealment': return self.conceal(st,idx,packet)
            return self.cashier(st,idx,packet)
    def core(self,st,idx,packet):
        m=self.m; frame=packet.image; h,w=frame.shape[:2]
        posed=m.predict('pose26',frame,640,.25,classes=[0])
        tracked=tracked_result(posed,st['tracker'],frame)
        events=[]; boxes=tracked.boxes
        arr=boxes.xyxy.numpy() if boxes is not None else np.empty((0,4))
        ids=boxes.id.int().tolist() if boxes is not None and boxes.id is not None else []
        stable=st['stable'].update(frame,list(zip(ids,arr)),idx)
        people=[(sid,*foot) for sid,_rid,_box,foot in stable]
        if self.item.get('analytics',True):
            ze=st['zone']; new=ze.update(people,idx)
            self.entry_total+=sum(e.get('event')=='entry' for e in new)
            self.exit_total+=sum(e.get('event')=='exit' for e in new)
            for e in new: events.append(('analytics',e))
            snap=ze.snapshot(idx)
            has_gate=any(v is not None for v in ze.gates.values())
            snap['entered']=self.entry_total if has_gate else None
            snap['exited']=self.exit_total if has_gate else None
            snap['basis']='observed sampled frames; no whole-store deduplication'
            self.metrics['analytics']=snap
        if self.item.get('theft',True):
            objs=m.predict('object26',frame,640,.25)
            objects=m.beh.get_objects(objs,m.model('object26').names)
            kp=tracked.keypoints
            if kp is not None and len(ids):
                xy=kp.xy.numpy(); cf=kp.conf.numpy() if kp.conf is not None else np.ones(xy.shape[:2])
                for pid,bbox,key,c in zip(ids,arr,xy,cf):
                    feat=m.beh.pose_features(key,c)
                    held,item,hip=m.beh.hand_object_signals(key,c,bbox,objects)
                    pos=(float(bbox[0]+bbox[2])/2/w,min(1.,float(bbox[3])/h))
                    for e in st['behaviour'].observe(pid,packet.source_time,feat,held,item,hip,position=pos,in_roi=True,inside=.035<pos[0]<.965 and .03<pos[1]<.98):
                        events.append(('behaviour',e))
            self.metrics['behaviour']={'tracked':len(ids),'max_score':max((t.score() for t in st['behaviour'].tracks.values()),default=0)}
        self.metrics['visible_detections']=len(posed.boxes) if posed.boxes is not None else 0
        marked=frame.copy()
        for sid,_rid,box,_foot in stable:
            x1,y1,x2,y2=map(int,box)
            cv2.rectangle(marked,(x1,y1),(x2,y2),(0,220,110),2)
            cv2.putText(marked,f'Local ID {sid}',(x1,max(15,y1-5)),cv2.FONT_HERSHEY_SIMPLEX,.5,(0,220,110),1)
        return events,marked
    def conceal(self,st,idx,packet):
        m=self.m; frame=packet.image; h,w=frame.shape[:2]
        person=m.predict('person8',frame,416,.25,classes=[0,24,26,28])
        tracked=tracked_result(person,st['tracker'],frame)
        posed=m.predict('pose11',frame,416,.25)
        raw=m.hands(frame)
        self.last_hand_packet=(packet.epoch,packet.sequence)
        self.last_hand_result=raw
        hand_array,obj_array=m.base.detect_arrays(raw,torch)
        hands,_=m.base.usable_boxes(hand_array,w,h,.30)
        objects,_=m.base.usable_boxes(obj_array,w,h,.30,m.con.MAX_OBJECT_AREA)
        people,bags,_=m.con.unpack_yolo_predictions(tracked,posed,w,h,.25)
        objects,_=m.base.reject_person_lookalikes(objects,[p['box'] for p in people.values()])
        candidates=m.con.match_hand_object_candidates(objects,people,hands)
        _annotations,events=st['engine'].update(idx,people,candidates,scene_objects=objects)
        self.metrics['concealment']={'hands':len(hands),'objects':len(objects),'candidates':len(candidates),'basis':'original 100DOH + v11, sampled frames'}
        marked=frame.copy()
        m.base.draw_doh(marked,hands,'hand',(0,0,255)); m.base.draw_doh(marked,objects,'object candidate',(0,220,255))
        return [('concealment',e) for e in events],marked
    def cashier(self,st,idx,packet):
        m=self.m; frame=packet.image
        posed=m.predict('pose11',frame,960,.19)
        tracked=tracked_result(posed,st['tracker'],frame)
        persons=m.cash.parse_persons(tracked)
        # Never feed stale hand boxes from a previous frame into cashier rules.
        raw=self.last_hand_result if self.last_hand_packet==(packet.epoch,packet.sequence) else None
        hand_boxes=m.cash.normalize_hand_dets(raw) if raw is not None else []
        obj=m.predict('drawer',frame,m.cash.DRAWER_INFER_IMGSZ,m.cash.DRAWER_INFER_CONF)
        objects=m.cash.detected_objects(m.model('drawer'),obj)
        engine=st['engine']; events,cashier,customers=engine.process(idx,persons,hand_boxes,objects)
        marked=m.cash.annotate(frame,st['zones'],persons,cashier,customers,hand_boxes,engine,packet.source_time,events,objects)
        self.metrics['cashier']={'has_drawer':engine.has_drawer,'has_cash':engine.has_cash,'same_frame_100doh':raw is not None,'stats':dict(engine.stats)}
        return [('cashier',e) for e in events],marked
