"""Role-aware extension of the existing, unmodified original model bank."""
from dynamic_models import LegacyModels, CameraLogic, tracked_result
from site_metrics import behavior_alerts
from cashier_adaptive import required
import numpy as np
import cv2

class SiteModels(LegacyModels):
    def new_camera(self,item): return SiteLogic(self,item)

class SiteLogic(CameraLogic):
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
                    
                    shelves=[z for z in st['zone'].zones if z['type'] in ('Shelf Zone','Gathering Zone')]
                    in_roi=any(m.zone.point_in_poly(pos[0]*w,pos[1]*h,z['points']) for z in shelves)
                    # Shelf context is required for the report's repeated bending cue.
                    if not in_roi:feat=dict(feat,bent=None)
                    # Keep original score weights with configured zone context.
                    raw_events=st['behaviour'].observe(pid,packet.source_time,feat,held,item,hip,position=pos,in_roi=in_roi,inside=.035<pos[0]<.965 and .03<pos[1]<.98)
                    for e in behavior_alerts(raw_events,st.setdefault('report_bands',{})):
                        events.append(('behaviour',e))
            self.metrics['behaviour']={'tracked':len(ids),'max_score':max((t.score() for t in st['behaviour'].tracks.values()),default=0)}
        self.metrics['visible_detections']=len(posed.boxes) if posed.boxes is not None else 0
        marked=frame.copy()
        for sid,_rid,box,_foot in stable:
            x1,y1,x2,y2=map(int,box)
            cv2.rectangle(marked,(x1,y1),(x2,y2),(0,220,110),2)
            cv2.putText(marked,f'Local ID {sid}',(x1,max(15,y1-5)),cv2.FONT_HERSHEY_SIMPLEX,.5,(0,220,110),1)
        for z in st['zone'].zones:
            pts=np.asarray(z['points'],dtype=np.int32)
            cv2.polylines(marked,[pts],True,(0,220,255),2)
            cv2.putText(marked,z['name'][:30],tuple(pts[0]),cv2.FONT_HERSHEY_SIMPLEX,.5,(0,220,255),1)
        return events,marked
    def cashier(self,st,idx,packet):
        m=self.m; frame=packet.image
        posed=m.predict('pose11',frame,960,.19)
        tracked=tracked_result(posed,st['tracker'],frame)
        persons=m.cash.parse_persons(tracked)
        # Never feed stale hand boxes from a previous frame into cashier rules.
        engine=st["engine"]
        run_hand,hand_reason=required(engine,persons,getattr(m,"study_profile","Reference")=="Native Adaptive")
        raw=m.hands(frame) if run_hand else None
        hand_boxes=m.cash.normalize_hand_dets(raw) if raw is not None else []
        obj=m.predict('drawer',frame,m.cash.DRAWER_INFER_IMGSZ,m.cash.DRAWER_INFER_CONF)
        objects=m.cash.detected_objects(m.model('drawer'),obj)
        events,cashier,customers=engine.process(idx,persons,hand_boxes,objects)
        marked=m.cash.annotate(frame,st['zones'],persons,cashier,customers,hand_boxes,engine,packet.source_time,events,objects)
        if not run_hand:
            # A skipped observation is not a negative detection. Show it explicitly.
            engine.last_diag['100doh_count']=None
            cv2.putText(marked,'Hand fallback not needed (pose wrists available)',(8, min(55,marked.shape[0]-2)),cv2.FONT_HERSHEY_SIMPLEX,.49,(0,225,255),1)
        self.metrics['cashier']={'hand_fallback_executed':run_hand,'hand_gate_reason':hand_reason,'has_drawer':engine.has_drawer,'has_cash':engine.has_cash,'same_frame_100doh':raw is not None,'stats':dict(engine.stats)}
        return [('cashier',e) for e in events],marked
