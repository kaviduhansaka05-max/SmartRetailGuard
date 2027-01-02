"""Independent preview producer and ordered AI consumer."""
from dataclasses import dataclass
from pathlib import Path
from datetime import datetime
import copy, queue, threading, time, traceback, json
from lab_report import safe, write_report
from person_evidence import save_crops
from playback_runtime import open_capture
from store_live import stamp

@dataclass
class Packet:
    image: object
    sequence: int
    source_time: float
    captured: float
    epoch: int=0

class Sampler:
    def __init__(self,rate): self.rate=rate; self.next=0.
    def admit(self,t):
        if t+1e-7<self.next:return False
        self.next=(int((t+1e-7)*self.rate)+1)/self.rate
        return True

NOTES=[
    "One video, one independent camera session. No DVR or Railway connection or end-to-end website latency is measured.",
    "Preview is decoded locally at the file's nominal frame rate; timestamps are derived from frame index/FPS (constant frame rate assumption).",
    "Analysis runs on sampled frames. Real-time mode holds at most two pending samples, discarding oldest under overload; gaps can reset temporal evidence.",
    "Optional hand ROI uses one additional original 100DOH call when a current hand/wrist lacks a nearby candidate. Full-frame rules, confidence and pose association are retained. Supplemental coverage is limited; no accuracy guarantee.",
    "Reference mode retains every selected sample, but may slow video playback and is not a real-time benchmark.",
    "Source-to-local-result time includes replay schedule lag, queueing and inference; it excludes network and notification delivery.",
    "PyTorch model timing includes per-call synchronization for accurate elapsed measurements; profiling overhead is included.",
    "Zone presence and dwell estimates apply only to observed sampled frames, not unique store-wide customers. Gap resets can restart zone totals.",
    "Early pocket observations and repeated pocket interaction reviews are separate from strong V11 concealment; neither alone proves insertion or theft.",
    "Person crops use the actual associated concealment track on the alert frame; optional separately timestamped last-observed item evidence is the last matching sampled frame, not proof of insertion. No substitute person is cropped.",
    "Detection flags are for human review. Product identity, intent, actual cash removal and theft are not proven.",
    "One clip gives only one clip-level TP/FP/FN/TN with user-provided ground truth, not a statistically meaningful accuracy score.",
    "Cashier cash-object rule is unavailable if the supplied drawer model lacks a cash class; counter-to-hip remains a movement cue."
]

class Replay:
    def __init__(self,config,item,folder,model_factory=None,start_gate=None,gate_cancel=None):
        self.config=config;self.item=item;self.folder=Path(folder)
        self.model_factory=model_factory;self.start_gate=start_gate;self.gate_cancel=gate_cancel
        self.lock=threading.Lock();self.stop_event=threading.Event();self.decode_done=threading.Event();self.preview_done=threading.Event();self.analysis_done=threading.Event()
        self.independent_preview=bool(start_gate and config["mode"] in ("reference","synced"))
        self.q=queue.Queue(maxsize=max(2,round(config["rate"]*2)) if config["mode"]=="reference" and not self.independent_preview else 2)
        self.config["max_pending_samples"]=self.q.maxsize
        self.rows=[];self.events=[];self.latest={};self.counters=dict(decoded=0,displayed=0,sampled=0,dropped=0)
        self.preview=None;self.result=None;self.status="loading";self.error=None
        self.started=None;self.ended=None;self.report=None;self.last_display=-1
        self.preview_lags=[];self.preview_timeline_lags=[];self.warmup_s=None;self.fps=None;self.worker=None
    def start(self):
        self.worker=threading.Thread(target=self._worker,daemon=True)
        self.worker.start()
    def stop(self):self.stop_event.set()
    def elapsed(self):
        return max(0.,(self.ended or time.perf_counter())-self.started) if self.started else 0.
    def snapshot(self):
        with self.lock:
            return (self.preview,self.result,self.status,self.error,dict(self.counters),
                    copy.deepcopy(self.latest),list(self.events[-30:]),len(self.rows))
    def note_display(self,packet):
        if packet is None:return
        with self.lock:
            if packet.sequence!=self.last_display:
                self.last_display=packet.sequence;self.counters["displayed"]+=1
                self.preview_lags.append((time.perf_counter()-packet.captured)*1000)
                if self.started:self.preview_timeline_lags.append((time.perf_counter()-self.started-packet.source_time)*1000)
    def _producer(self,preview_only=False):
        import cv2
        cap=None
        try:
            cap=open_capture(cv2,self.config["video"])
            if not cap.isOpened():raise RuntimeError("Cannot reopen video")
            fps=self.fps
            declared=float(cap.get(getattr(cv2,"CAP_PROP_FRAME_COUNT",7)))
            sample=Sampler(min(self.config["rate"],fps))
            i=0
            while not self.stop_event.is_set():
                source_t=i/fps
                if self.config["mode"]=="synced":
                    while not self.stop_event.is_set():
                        with self.lock:latest=self.result[0].source_time if self.result else None
                        if latest is not None and source_t<=latest+1/min(self.config["rate"],fps)+1e-6:break
                        # At EOF or on error there is no further AI output to wait for.
                        if self.decode_done.is_set() and self.q.empty() and self.analysis_done.is_set():break
                        self.stop_event.wait(.02)
                    if self.stop_event.is_set():break
                wait=self.started+source_t-time.perf_counter()
                if wait>0 and self.stop_event.wait(wait):break
                ok,frame=cap.read()
                if not ok:
                    if declared>0 and i+2<declared:
                        self.error=f"Video decode ended at {i} frames, before the declared {declared:.0f}. Run marked incomplete."
                    break
                packet=Packet(frame,i,source_t,time.perf_counter())
                with self.lock:
                    self.preview=packet;self.counters["decoded"]+=1
                if not preview_only and sample.admit(source_t):
                    with self.lock:self.counters["sampled"]+=1
                    if self.config["mode"]=="reference":
                        while not self.stop_event.is_set():
                            try:self.q.put(packet,timeout=.1);break
                            except queue.Full:continue
                    else:
                        while not self.stop_event.is_set():
                            try:self.q.put_nowait(packet);break
                            except queue.Full:
                                try:
                                    self.q.get_nowait()
                                    with self.lock:self.counters["dropped"]+=1
                                except queue.Empty:pass
                i+=1
        except Exception:
            self.error=traceback.format_exc();self.stop_event.set()
        finally:
            if cap:cap.release()
            with self.lock:self.counters["decode_seconds"]=self.elapsed()
            self.preview_done.set()
            if not preview_only:self.decode_done.set()
    def _analysis_producer(self):
        """A second file reader, independently paced and backpressured.
        No selected sample is overwritten. Raw preview never waits on this queue.
        """
        import cv2
        cap=None
        try:
            cap=open_capture(cv2,self.config["video"])
            if not cap.isOpened():raise RuntimeError("Cannot reopen analysis video")
            declared=float(cap.get(getattr(cv2,"CAP_PROP_FRAME_COUNT",7)))
            sampler=Sampler(min(self.config["rate"],self.fps))
            i=0
            while not self.stop_event.is_set():
                source_t=i/self.fps
                wait=self.started+source_t-time.perf_counter()
                if wait>0 and self.stop_event.wait(wait):break
                # Avoid BGR conversion for nonselected frames where supported.
                selected=sampler.admit(source_t)
                if hasattr(cap,'grab') and hasattr(cap,'retrieve'):
                    ok=cap.grab()
                    if ok and selected:ok,frame=cap.retrieve()
                else:ok,frame=cap.read()
                if not ok:
                    if declared>0 and i+2<declared:
                        self.error=f"Analysis decode ended at {i}/{declared:.0f} frames."
                        self.stop_event.set()
                    break
                if selected:
                    # File is the backlog; memory stays bounded at two samples.
                    packet=Packet(frame,i,source_t,time.perf_counter())
                    with self.lock:self.counters["sampled"]+=1
                    while not self.stop_event.is_set():
                        try:self.q.put(packet,timeout=.1);break
                        except queue.Full:continue
                i+=1
        except Exception:
            self.error=traceback.format_exc();self.stop_event.set()
        finally:
            if cap:cap.release()
            self.decode_done.set()
    def _worker(self):
        producer=None;analysis_producer=None;status="failed";start=time.perf_counter()
        try:
            import cv2
            from site_metrics import incident
            self.folder.mkdir(parents=True,exist_ok=True)
            (self.folder/"snapshots").mkdir(exist_ok=True)
            cap=open_capture(cv2,self.config["video"])
            try:
                self.fps=float(cap.get(cv2.CAP_PROP_FPS))
                ok,first=cap.read()
            finally:cap.release()
            if not ok or not (0<self.fps<250):raise RuntimeError("Unusable video or invalid nominal FPS")
            self.config["source_fps"]=self.fps
            rate=min(self.fps,self.config["rate"]);self.config["effective_sample_fps"]=rate
            factory=self.model_factory
            if factory is None:
                from lab_models import LabModels
                factory=LabModels
            bank=factory(self.config["root"],self.config["role"],rate,self.config["hybrid"],self.config["fp16"])
            # Load and initialize models before starting the playback clock.
            self.config["resident_model_reused"]=bool(getattr(bank,"reused",False))
            if not (self.independent_preview and (self.config["resident_model_reused"] or self.config.get("study_profile") in ("Native Ultra","Native Adaptive"))):
                bank.new_camera(self.item).analyze(Packet(first,0,0,time.perf_counter()))
            logic=bank.new_camera(self.item)
            primed=None
            if self.independent_preview:
                t=time.perf_counter()
                primed=logic.analyze(Packet(first,0,0,time.perf_counter()))
                self.config["first_sample_precomputed_ms"]=round((time.perf_counter()-t)*1000,2)
            self.warmup_s=time.perf_counter()-start
            self.config["warmup_seconds"]=round(self.warmup_s,3)
            self.config["model_paths"]={k:str(v) for k,v in getattr(bank,"paths",{}).items()}
            self.started=self.start_gate() if self.start_gate else time.perf_counter()
            if self.stop_event.is_set():status="stopped";return
            self.config.setdefault("session_start_epoch",time.time()+self.started-time.perf_counter())
            self.config["session_start_local"]=stamp(self.config["session_start_epoch"])
            self.status="running"
            producer=threading.Thread(target=self._producer,args=(self.independent_preview,),daemon=True);producer.start()
            if self.independent_preview:
                analysis_producer=threading.Thread(target=self._analysis_producer,daemon=True);analysis_producer.start()
            while not self.stop_event.is_set():
                try:p=self.q.get(timeout=.10)
                except queue.Empty:
                    if self.decode_done.is_set():break
                    continue
                begin=time.perf_counter()
                precomputed=primed is not None and p.sequence==0
                if precomputed:
                    events,marked,stages=primed;primed=None
                else:
                    events,marked,stages=logic.analyze(p)
                end=time.perf_counter()
                elapsed=end-self.started
                metrics=safe(logic.metrics)
                row=dict(frame=p.sequence,source_s=round(p.source_time,4),source_local_time=stamp(self.config["session_start_epoch"]+p.source_time),precomputed_before_playback=precomputed,
                    queue_wait_ms=round((begin-p.captured)*1000,2),
                    execution_ms=round((end-begin)*1000,2),
                    arrival_to_result_ms=round((end-p.captured)*1000,2),
                    timeline_to_result_ms=round((elapsed-p.source_time)*1000,2),
                    people=int(metrics.get("visible_detections",0)),
                    zone_counts=json.dumps({k:v.get("now") for k,v in metrics.get("analytics",{}).get("zones",{}).items()}),
                    entered=metrics.get("analytics",{}).get("entered"),exited=metrics.get("analytics",{}).get("exited"),
                    hands=metrics.get("concealment",{}).get("hands"),
                    items=metrics.get("concealment",{}).get("objects"),
                    queue_people=metrics.get("analytics",{}).get("queue_now"),
                    reset_count=sum(logic.resets.values()))
                for key in ("candidates","raw_full_objects","full_kept","size_removed","person_overlap_removed","eligible_hands","roi_calls","roi_raw_objects","roi_rejected","roi_accepted","people_with_wrist"):
                    row[key]=metrics.get("concealment",{}).get(key)
                if self.config["role"]=="cashier":
                    cashier=metrics.get("cashier",{})
                    # Count detected customers in queue using the cashier rule engine, excluding selected cashier.
                    diag=cashier.get("diagnostics",{})
                    if diag.get("queue_count") is not None:
                        row["queue_people"]=diag["queue_count"]
                    row["cashier_hand_fallback_executed"]=cashier.get("hand_fallback_executed")
                    row["cashier_hand_gate_reason"]=cashier.get("hand_gate_reason")
                row["near_pocket_count"]=len(metrics.get("concealment",{}).get("near_pocket_now",[]))
                row["v11_track_diagnostics"]=json.dumps(metrics.get("concealment",{}).get("track_diagnostics",[]),ensure_ascii=False)
                row["source_gap_ms"]=round((p.source_time-self.rows[-1]["source_s"])*1000,2) if self.rows else None
                row.update({k:round(v,2) for k,v in stages.items()})
                added=[]
                for module,e in events:
                    evidence=e.pop("_person_evidence",{});raw=safe(e);title=None
                    if module=="analytics":title=str(raw.get("event","Zone event"))+" · "+str(raw.get("zone",""))
                    else:
                        display=incident({"module":module,"event":raw})
                        title=display["title"] if display else None
                    if not title:continue
                    if self.start_gate:
                        typ=raw.get("event_type")
                        if typ=="POSSIBLE_CONCEALMENT_REVIEW":title="Possible item concealment — urgent review"
                        elif typ=="EARLY_POCKET_REVIEW":title="Possible pocket interaction — review"
                        elif typ in ("HAND_GUIDED_REVIEW","POCKET_INTERACTION_REVIEW"):title="Hand-object interaction — review"
                        elif typ=="COUNTER_TO_HIP_REVIEW":title="Urgent cashier review — counter-to-pocket movement"
                        elif typ=="DRAWER_OPEN_NO_CUSTOMER":title="Suspicious cashier activity — drawer open without customer"
                        elif typ=="CASH_NO_VISIBLE_HANDOVER":title="High-risk cashier activity — cash without visible handover"
                    record=dict(module=module,title=title,raw=raw,source_s=round(p.source_time,4),source_local_time=row["source_local_time"],frame=p.sequence,
                        arrival_to_result_ms=row["arrival_to_result_ms"],local_result_elapsed_s=round(elapsed,4),snapshot=None)
                    if module!="analytics":
                        stem="%06d_%06d"%(p.sequence,len(self.events)+len(added))
                        name=f"snapshots/{stem}.jpg"
                        if cv2.imwrite(str(self.folder/name),marked):record["snapshot"]=name
                        if module=="concealment":save_crops(self.folder,stem,evidence,record,cv2.imwrite)
                    record["alert_local_time"]=stamp(time.time())
                    record["local_alert_ready_elapsed_s"]=round(time.perf_counter()-self.started,4)
                    record["capture_to_local_alert_ready_ms"]=round((time.perf_counter()-p.captured)*1000,2)
                    added.append(record)
                row["evidence_and_publish_ms"]=round((time.perf_counter()-end)*1000,2)
                with self.lock:
                    self.events.extend(added);self.rows.append(row);self.latest=metrics
                    self.latest["task_resets"]=dict(logic.resets)
                    self.result=(p,marked,row)
            self.analysis_done.set()
            if self.independent_preview and not self.stop_event.is_set():
                # Ensure the final preview frames are displayed if analysis finishes first.
                while not self.preview_done.wait(.1) and not self.stop_event.is_set():pass
            status="failed" if self.error else ("stopped" if self.stop_event.is_set() else "completed")
            if status=="completed" and self.independent_preview and len(self.rows)!=self.counters["sampled"]:
                self.error="Ordered analysis coverage mismatch; run marked incomplete.";status="failed"
        except threading.BrokenBarrierError:
            status="stopped" if self.stop_event.is_set() else "failed"
            if status=="failed":self.error="Synchronized start cancelled; check the other camera's initialization error."
        except Exception:
            self.error=traceback.format_exc();status="failed"
        finally:
            if self.started is None and self.gate_cancel:self.gate_cancel()
            self.stop_event.set()
            if producer:producer.join()
            if analysis_producer:analysis_producer.join()
            self.ended=time.perf_counter()
            self.status="exporting"
            try:
                from lab_report import pct,avg
                self.config["preview_display_lag_ms"]={"mean":avg(self.preview_lags),"p95":pct(self.preview_lags)}
                self.config["preview_timeline_lag_ms"]={"mean":avg(self.preview_timeline_lags),"p95":pct(self.preview_timeline_lags)}
                notes=list(NOTES)
                if self.config.get("max_yolo_batch",1)>1:notes.append("YOLO timings for prefetched frames are allocated batch time per image; execution includes queueing/wave wait. Single-image fallbacks are counted. 100DOH uses the selected profile.")
                if self.start_gate:notes[0]="One camera in synchronized multi-video local replay; clips start together, not necessarily recorded together. No DVR/Railway latency measured."
                if self.independent_preview:
                    notes[2]="Ordered multi-camera analysis retains every selected sample using a separate file decoder; bounded queue, no overwriting."
                    notes[4]="Preview runs independently; AI may lag after playback ends. This is offline replay, not a guaranteed real-time inference benchmark."
                if self.config["mode"]=="synced":notes.append("Synced replay limits preview lead to one sampling interval. Playback may slow; this is not a real-time benchmark. Wall time and timeline lag remain reported.")
                if "first_sample_precomputed_ms" in self.config:notes.append("First actual sample was computed before the synchronized clock; warmup and first-sample computation are reported separately. Remaining samples run normally.")
                if self.config.get("study_profile") in ("Native Fast","Native Engine","Native Ultra","Native Adaptive"):notes.append("Native Fast retains all original classifier and regression proposals, FP32 fused backbone, FP16 ROI convolution and threshold-filtered auxiliary processing. Sampled runtime audits compare to stock and disable acceleration for the disagreeing camera/path; inference errors disable globally; not exact equivalence.")
                if self.config.get("study_profile") in ("Native Ultra","Native Adaptive"):notes.append("Experimental shared floor inference: compare original 416 predictions to shared 640 results on first three and every 60th frame; use reference on audits and block mismatched camera/shape paths. Not ground-truth accuracy.")
                if self.config.get("study_profile")=="Native Adaptive":notes.append("Cashier-only rule-aware fallback: skip full-frame 100DOH when both accepted cashier wrists are available, using the verified original rule implementation. Missing wrists or unknown rule versions run the original path. Skipped hand overlays are intentionally absent.")
                if self.config.get("study_profile") in ("Native Engine","Native Ultra","Native Adaptive"):notes.append("Experimental TensorRT engines retain model checkpoints and thresholds. Periodic reference comparisons and fallback are included; see session-level engine statistics. Engine build time is reported separately; sampled agreement is not event-level ground truth.")
                if self.error:notes.append(self.error)
                if self.config["role"]=="cashier" and self.latest.get("cashier",{}).get("has_cash") is False:
                    notes.append("Cash-object detection is unavailable for this checkpoint. No cash-specific accuracy claim can be made.")
                self.report=write_report(self.folder,self.config,self.rows,self.events,self.counters,self.latest,self.elapsed(),status,notes)
            except Exception:
                self.error=(self.error or "")+"\nReport write error:\n"+traceback.format_exc();status="failed"
            self.status=status
