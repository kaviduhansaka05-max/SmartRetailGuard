"""Dashboard adapter: retains the previously supplied rule engines."""
from pathlib import Path
import sys, time, os
os.environ["YOLO_AUTOINSTALL"]="false"
import cv2
import numpy as np
import torch
from dynamic_models import LegacyModels, load_module, tracked_result
from roi_tools import crop_box, uncovered_hands, merge_crop_objects
from pocket_review import observe
from person_evidence import attach_evidence
from site_models import SiteLogic
from batch_inference import prediction_key, prefetch_results
from fast_100doh import CandidateOnlyDetector
from native_fast import NativeFastDetector
from boxes_only_100doh import BoxesOnly,consumer_supports_boxes
from playback_runtime import overlay_changes
from shared_inference import SharedInferenceAudit

class LabModels(LegacyModels):
    def __init__(self, root, role, rate, hybrid=True, fp16=True):
        if not torch.cuda.is_available():
            raise RuntimeError("CUDA unavailable. Start with your existing RTX 4050 Python environment.")
        self.root=Path(root).resolve(); self.role=role
        # Imported original dependencies are process-global; do not silently reuse a different project.
        previous=sys.modules.get("combined_outputs")
        if previous is not None and Path(previous.__file__).resolve().parent != self.root/"COMBINED OUTPUTS":
            raise RuntimeError("AI source root changed. Restart Video Lab before selecting a different project.")
        self.rates={k:rate for k in ("core","concealment","cashier")}
        self.fp16=fp16; self.hybrid=hybrid
        self.device=0; self.bank={}; self.hand_model=None
        self.timings={}
        self._prefetched={}
        self._batch_stats={}
        self.hand_accel_enabled=False;self.accel=None;self.hand_stats={}
        self.study_profile="Reference";self.same_frame={}
        self.engine_yolo=None;self.engine_config=None;self.shared_audit=SharedInferenceAudit()
        combined=self.root/"COMBINED OUTPUTS"
        sys.path.insert(0,str(combined))
        sys.path.insert(0,str(self.root/"third_party"/"hand_object_detector_pytorch"))
        self.beh=load_module("srg_lab_beh", self.root/"final working outputs"/"final output test1shoplift.py")
        self.cash=load_module("srg_lab_cash",self.root/"src"/"detection"/"cashier_anomaly_detector.py")
        self.zone=load_module("srg_lab_zone",self.root/"src"/"zones"/"smartretailguard_zone_dashboard.py")
        self.con=load_module("srg_lab_con",combined/"possible_concealment_prototype.py")
        self.base=self.con.base
        self.base.ROOT=self.root
        self.base.HAND_OBJECT_SOURCE=self.root/"third_party"/"hand_object_detector_pytorch"/"handobdet"/"hand_object_detector.py"
        self.base.CHECKPOINT=self.base.HAND_OBJECT_SOURCE.parent/"models"/"res101_handobj_100K"/"pascal_voc"/"faster_rcnn_1_8_89999.pth"
        self.base.verify_100doh()
        def local(*names):
            for name in names:
                for p in (self.root/name,self.root/"models"/name):
                    if p.is_file(): return p
            raise FileNotFoundError("Missing local weights: "+", ".join(names)+" in "+str(self.root))
        self.paths={"pose26":local("yolo26n-pose.pt"),"pose11":local("yolo11n-pose.pt")}
        roles={role} if isinstance(role,str) else set(role)
        if "floor" in roles:
            self.paths["object26"]=local("yolo26n.pt")
            if not hybrid: self.paths["person8"]=local("yolov8n.pt")
        if "cashier" in roles:
            self.paths["drawer"]=local("cash_drawer_best.pt","runs/detect/models/cash_drawer_training/v1/weights/best.pt")
    def configure_acceleration(self,profile,batch_size):
        if profile not in ("Native Engine","Native Ultra","Native Adaptive"):return
        if not self.fp16:raise RuntimeError("Native Engine requires FP16 checked, to match the selected baseline")
        from engine_runtime import preflight,fingerprint
        from engine_yolo import EngineYOLO
        try:env=preflight()
        except Exception as exc:
            raise RuntimeError("Native Engine is not ready. Run Check-Engine.cmd; Native Fast remains available. "+str(exc)) from exc
        cache=Path(os.environ.get("SRG_ENGINE_CACHE",str(Path(__file__).resolve().parent/"engine_cache")))
        self.engine_config=dict(cache_root=cache/"100doh",checkpoint_hash=fingerprint(self.base.CHECKPOINT),environment=env)
        self.engine_yolo=EngineYOLO(self.paths,cache/"yolo",env,torch,batch_limit=max(4,batch_size))
        print("Native Engine preflight:",env,flush=True)
    def begin_session(self):
        self.timings={};self._prefetched={};self._batch_stats={};self.hand_stats={};self.same_frame={}
        self.shared_audit.reset()
        if self.engine_yolo is not None:self.engine_yolo.reset_session()
        if self.accel is not None and hasattr(self.accel,'reset_session'):self.accel.reset_session()
    def new_camera(self,item):
        return LabLogic(self,item)
    def prefetch(self,jobs):
        """Batch only exact matching requests; return CPU results scoped to each packet."""
        def infer(key,images):
            model,size,conf,classes=key
            def stock():
                t=time.perf_counter()
                with torch.inference_mode():
                    results=self.model(model).predict(images,imgsz=size,conf=conf,
                        classes=None if classes is None else list(classes),device=0,
                        half=self.fp16,verbose=False,rect=True)
                    results=[r.cpu() for r in results]
                    torch.cuda.synchronize()
                return results,(time.perf_counter()-t)*1000
            if self.engine_yolo is None:return stock()
            ids={id(packet.image):logic.item.get("id","default") for logic,packet in jobs}
            return self.engine_yolo.run(key,images,[ids.get(id(im),"unknown") for im in images],stock)
        def release():
            if torch.cuda.is_available():torch.cuda.empty_cache()
        return prefetch_results(jobs,self.hybrid,infer,
            getattr(self.cash,'DRAWER_INFER_IMGSZ',None),
            getattr(self.cash,'DRAWER_INFER_CONF',None),release,shared_floor=(lambda logic,packet: self.hybrid and not self.shared_audit.requires_reference((logic.item.get("id","default"),tuple(packet.image.shape)))) if self.study_profile in ("Native Ultra","Native Adaptive") else self.study_profile=='Lite B' and self.hybrid)
    def predict(self,key,img,size,conf,classes=None):
        request=prediction_key(key,size,conf,classes,self.hybrid)
        if request in self._prefetched:
            result,ms=self._prefetched.pop(request)
        else:
            if self.engine_yolo is not None:
                def stock():
                    start=time.perf_counter()
                    r=LegacyModels.predict(self,request[0],img,size,conf,classes).cpu()
                    torch.cuda.synchronize()
                    return [r],(time.perf_counter()-start)*1000
                results,ms=self.engine_yolo.run(request,[img],[self.audit_camera],stock)
                result=results[0]
            else:
                start=time.perf_counter()
                result=super().predict(request[0],img,size,conf,classes)
                torch.cuda.synchronize()
                ms=(time.perf_counter()-start)*1000
        name=request[0]
        self.timings[name]=self.timings.get(name,0)+ms
        if self.study_profile in ('Lite B','Native Ultra','Native Adaptive') and size==640 and name in ('pose26','object26'):
            self.same_frame[name]=(img,result)
        return result
    def shared_floor(self,frame):
        if self.study_profile not in ('Lite B','Native Ultra','Native Adaptive') or not self.hybrid:return None
        pose=self.same_frame.get('pose26');obj=self.same_frame.get('object26')
        if pose is None or obj is None or pose[0] is not frame or obj[0] is not frame:return None
        # Exact same captured image; use core's 640 px YOLO26 results. This is an
        # explicitly experimental model substitution, not parity with 416px pose11.
        person=obj[1]
        if person.boxes is not None:
            cls=person.boxes.cls
            mask=(cls==0)|(cls==24)|(cls==26)|(cls==28)
            person=person[mask.nonzero(as_tuple=False).flatten()]
        if self.study_profile in ("Native Ultra","Native Adaptive"):
            from engine_runtime import compare_yolo
            key=(self.audit_camera,tuple(frame.shape))
            def reference():
                return (self.predict('person8',frame,416,.25,classes=[0,24,26,28]),
                        self.predict('pose11',frame,416,.25))
            results,reused=self.shared_audit.choose(key,(person,pose[1]),reference,compare_yolo)
            if reused:self.hand_stats['shared_yolo_calls_saved']=self.hand_stats.get('shared_yolo_calls_saved',0)+2
            return results
        self.hand_stats['shared_yolo_calls_saved']=self.hand_stats.get('shared_yolo_calls_saved',0)+2
        return person,pose[1]
    def hands(self,img,is_roi=False):
        start=time.perf_counter()
        if self.hand_accel_enabled or self.study_profile in ('Lite A','Lite B','Native Fast','Native Engine','Native Ultra','Native Adaptive'):
            if self.hand_model is None:
                from handobdet import HandObjectDetector
                import handobdet
                if not Path(handobdet.__file__).resolve().is_relative_to(self.root):
                    raise RuntimeError('handobdet did not resolve to the copied project')
                self.hand_model=HandObjectDetector(input_format='BGR',tresh_obj=.30,thresh_hands=.30)
            if self.accel is None:
                if self.study_profile in ('Native Fast','Native Engine','Native Ultra','Native Adaptive'):
                    self.accel=NativeFastDetector(self.hand_model,engine_config=self.engine_config)
                elif self.study_profile in ('Lite A','Lite B'):
                    self.accel=BoxesOnly(self.hand_model,consumer_supports_boxes(self.base,self.con,self.cash))
                else:self.accel=CandidateOnlyDetector(self.hand_model)
            before=self.accel.fallbacks
            kind='roi' if is_roi else 'full'
            if self.study_profile in ('Native Fast','Native Engine','Native Ultra','Native Adaptive'):
                result=self.accel.detect(img,kind=kind,camera=self.audit_camera)
            else:result=self.accel.detect(img,kind=kind)
            for key,value in dict(hand_fast_calls=int(self.accel.last_fast),hand_parity_checks=int(self.accel.last_checked),
                    hand_accel_fallbacks=self.accel.fallbacks-before,hand_padded_candidates=self.accel.last_candidate,
                    hand_padded_total=self.accel.last_total,hand_accel_active=int(self.accel.enabled)).items():
                self.hand_stats[key]=self.hand_stats.get(key,0)+value
        else:result=super().hands(img)
        torch.cuda.synchronize()
        self.timings["100DOH"]=self.timings.get("100DOH",0)+(time.perf_counter()-start)*1000
        return result

class LabLogic(SiteLogic):
    def core(self,st,idx,packet):
        events,marked=super().core(st,idx,packet)
        self.metrics["zone_summary"]=st["zone"].zone_summaries()
        # Show the same inward direction used by the original doorway gate.
        for z in st["zone"].zones:
            if z["type"]=="Entrance Zone" and z.get("inside_point"):
                pts=np.asarray(z["points"],dtype=np.float32)
                center=tuple(np.mean(pts,axis=0).astype(int).tolist())
                target=tuple(map(int,z["inside_point"]))
                cv2.arrowedLine(marked,center,target,(60,240,130),2,tipLength=.25)
                cv2.putText(marked,"IN",target,cv2.FONT_HERSHEY_SIMPLEX,.5,(60,240,130),1)
        return events,marked
    def conceal(self,st,idx,packet):
        m=self.m; frame=packet.image; h,w=frame.shape[:2]
        reused=m.shared_floor(frame)
        if reused is None:
            person=m.predict('person8',frame,416,.25,classes=[0,24,26,28])
            posed=m.predict('pose11',frame,416,.25)
        else:person,posed=reused
        tracked=tracked_result(person,st['tracker'],frame)
        raw=m.hands(frame)
        self.last_hand_packet=(packet.epoch,packet.sequence)
        self.last_hand_result=raw
        hand_array,obj_array=m.base.detect_arrays(raw,torch)
        hands,_=m.base.usable_boxes(hand_array,w,h,.30)
        objects,size_removed=m.base.usable_boxes(obj_array,w,h,.30,m.con.MAX_OBJECT_AREA)
        people,bags,_=m.con.unpack_yolo_predictions(tracked,posed,w,h,.25)
        objects,overlap_removed=m.base.reject_person_lookalikes(objects,[p['box'] for p in people.values()])
        full_count=len(objects)
        eligible=uncovered_hands(hands,objects,people)
        roi_raw=roi_rejected=roi_accepted=roi_calls=0
        roi_rect=None
        if self.item.get('roi_rescue',False) and eligible:
            # One supplemental pass per sample, using ordered round-robin selection.
            # All people still receive the ordinary full-frame pass.
            cursor=st.get('roi_cursor',0)
            hand=eligible[cursor % len(eligible)];st['roi_cursor']=cursor+1
            x,y,x2,y2=crop_box(hand['xyxy'],w,h);roi_rect=(x,y,x2,y2)
            if x2-x>=32 and y2-y>=32:
                t=time.perf_counter()
                roi_result=m.hands(frame[y:y2,x:x2].copy(),is_roi=True)
                m.timings['roi_100DOH']=(time.perf_counter()-t)*1000
                roi_calls=1
                _,raw_objects=m.base.detect_arrays(roi_result,torch)
                roi_raw=len(raw_objects)
                additions,roi_rejected=merge_crop_objects(objects,raw_objects,hand,roi_rect,w,h,m.con.MAX_OBJECT_AREA)
                additions,n=m.base.reject_person_lookalikes(additions,[p['box'] for p in people.values()])
                roi_rejected+=n;roi_accepted=len(additions);objects.extend(additions)
        candidates=m.con.match_hand_object_candidates(objects,people,hands)
        annotations,events=st['engine'].update(idx,people,candidates,scene_objects=objects)
        early,near=observe(st,idx,m.rates['concealment'],people,objects,annotations)
        # Preserve engine diagnostics across normal runs; no rule changes.
        if self.item.get('live') and hasattr(st['engine'],'expired_diagnostics'):
            # Expired records are reporting history only, not evidence used by rules.
            del st['engine'].expired_diagnostics[:-64]
        diagnostics=st['engine'].diagnostics()
        self.metrics['concealment']={'hands':len(hands),'objects':len(objects),'candidates':len(candidates),
            'raw_full_objects':len(obj_array),'full_kept':full_count,'size_removed':size_removed,
            'person_overlap_removed':overlap_removed,'eligible_hands':len(eligible),'roi_calls':roi_calls,
            'roi_raw_objects':roi_raw,'roi_rejected':roi_rejected,'roi_accepted':roi_accepted,
            'people_with_wrist':sum(bool(p['wrists']) for p in people.values()),
            'near_pocket_now':near,'track_diagnostics':diagnostics,
            'basis':'original 100DOH + original V11 rules; optional one supplemental hand-region pass'}
        marked=frame.copy()
        if roi_rect:
            x,y,x2,y2=roi_rect
            cv2.rectangle(marked,(x,y),(x2-1,y2-1),(255,180,30),1)
            cv2.putText(marked,'ROI',(x,max(15,y-4)),cv2.FONT_HERSHEY_SIMPLEX,.5,(255,180,30),1)
        m.base.draw_doh(marked,hands,'hand',(0,0,255))
        m.base.draw_doh(marked,[v for v in objects if v.get('source')!='hand_roi'],'object candidate',(0,220,255))
        m.base.draw_doh(marked,[v for v in objects if v.get('source')=='hand_roi'],'ROI object',(255,200,70))
        if near:
            cv2.putText(marked,'Object near estimated pocket - review only',(10,max(20,h-18)),cv2.FONT_HERSHEY_SIMPLEX,.48,(0,220,255),2)
        if self.item.get('diagnostic_overlay'):
            # These are genuine model outputs from this exact sample.
            m.con.draw_zones(marked,people)
            for pid,person in people.items():
                for wrist in person.get('wrists',{}).values():
                    cv2.circle(marked,tuple(map(int,wrist)),4,(180,60,255),-1)
        tagged=[('concealment',e) for e in events]+early
        attach_evidence(st,idx,packet,people,annotations,tagged,m.rates['concealment'],cv2)
        return tagged,marked
    def cashier(self,st,idx,packet):
        events,marked=super().cashier(st,idx,packet)
        self.metrics["cashier"]["diagnostics"]=dict(st["engine"].last_diag)
        return events,marked
    def analyze(self,packet):
        self.m.timings={}
        self.m.audit_camera=self.item.get("id","default")
        self.m.hand_stats={}
        self.m.same_frame={}
        timings={}; events=[]; base=packet.image
        start=time.perf_counter()
        e,core=self.process("core",packet)
        timings["core_ms"]=(time.perf_counter()-start)*1000
        events+=e
        if self.item["role"]=="entrance":
            timings.update({k+"_ms":v for k,v in self.m.timings.items()})
            return events,core,timings
        task="concealment" if self.item["role"]=="floor" else "cashier"
        start=time.perf_counter()
        e,marked=self.process(task,packet)
        timings[task+"_ms"]=(time.perf_counter()-start)*1000
        events+=e
        if task=="concealment":
            # Both views refer to exactly the same immutable source frame.
            # Preserve actual model annotations; overlay 100DOH drawings on people/zone overlay.
            marked=overlay_changes(cv2,base,marked,core)
        timings.update({k+"_ms":v for k,v in self.m.timings.items()})
        timings.update(self.m.hand_stats)
        return events, marked, timings
