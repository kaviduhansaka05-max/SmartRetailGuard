"""Bounded cross-camera YOLO prefetch. No model/size/threshold substitutions."""
from collections import defaultdict, deque
from dataclasses import dataclass, field
import threading
import time

def prediction_key(key, size, conf, classes, hybrid):
    if hybrid and key == 'person8':
        key = 'object26'
    return (key, size, conf, None if classes is None else tuple(classes))

def prediction_plan(item, hybrid, drawer_size=None, drawer_conf=None, shared_floor=False):
    def k(key,size,conf,classes=None):
        return prediction_key(key,size,conf,classes,hybrid)
    plan = [k('pose26',640,.25,[0])]
    if item.get('theft', True):
        plan.append(k('object26',640,.25))
    if item['role'] == 'floor' and not shared_floor:
        plan += [k('person8',416,.25,[0,24,26,28]), k('pose11',416,.25)]
    elif item['role'] == 'cashier':
        plan += [k('pose11',960,.19), k('drawer',drawer_size,drawer_conf)]
    return list(dict.fromkeys(plan))

def groups(jobs, hybrid, drawer_size=None, drawer_conf=None, shared_floor=False):
    """Identical source shape preserves the existing rectangular preprocessing."""
    out = defaultdict(list)
    for i, (logic, packet) in enumerate(jobs):
        image = packet.image
        skip=shared_floor(logic,packet) if callable(shared_floor) else shared_floor
        for key in prediction_plan(logic.item, hybrid, drawer_size, drawer_conf, skip):
            out[(key, image.shape, str(image.dtype))].append((i, image))
    return out

def prefetch_results(jobs, hybrid, infer, drawer_size=None, drawer_conf=None, on_failure=None, shared_floor=False):
    """Backend returns (results, elapsed_ms); fallback leaves the cache empty."""
    caches=[{} for _ in jobs]
    stats=[dict(yolo_batched_calls=0,yolo_batch_items_total=0,yolo_batch_fallbacks=0) for _ in jobs]
    for (key,shape,dtype),members in groups(jobs,hybrid,drawer_size,drawer_conf,shared_floor).items():
        if len(members)<2:continue
        try:
            results,elapsed_ms=infer(key,[im for _,im in members])
            if len(results)!=len(members):raise RuntimeError('Batch output count mismatch')
        except Exception:
            if on_failure is not None:on_failure()
            for i,_ in members:stats[i]['yolo_batch_fallbacks']+=1
            continue
        per_item=elapsed_ms/len(members)
        for (i,_),result in zip(members,results):
            caches[i][key]=(result,per_item)
            stats[i]['yolo_batched_calls']+=1
            stats[i]['yolo_batch_items_total']+=len(members)
    return caches,stats

@dataclass
class Job:
    logic: object
    rate: float
    packet: object
    result: object = None
    error: object = None
    done: bool = False

class BatchScheduler:
    """One persistent inference worker, FIFO waves, immediate per-job delivery."""
    def __init__(self, run, limit=4, wait_s=.025):
        self.run=run; self.limit=max(1,int(limit)); self.wait_s=max(0.,float(wait_s))
        self.condition=threading.Condition();self.pending=deque()
        self.worker=None;self.closed=False
    def submit(self,logic,rate,packet):
        job=Job(logic,rate,packet)
        with self.condition:
            if self.closed:raise RuntimeError("Inference scheduler closed")
            self.pending.append(job)
            if self.worker is None:
                self.worker=threading.Thread(target=self._work,daemon=True,name="SRG-GPU")
                self.worker.start()
            self.condition.notify_all()
            self.condition.wait_for(lambda:job.done)
            if job.error is not None:raise job.error
            return job.result
    def complete(self,job):
        with self.condition:
            job.done=True;self.condition.notify_all()
    def _work(self):
        while True:
            with self.condition:
                self.condition.wait_for(lambda:self.pending or self.closed)
                if not self.pending and self.closed:return
                deadline=time.monotonic()+self.wait_s
                while len(self.pending)<self.limit and not self.closed:
                    left=deadline-time.monotonic()
                    if left<=0:break
                    self.condition.wait(left)
                wave=[self.pending.popleft() for _ in range(min(len(self.pending),self.limit))]
            try:self.run(wave)
            except BaseException as exc:
                for job in wave:
                    if not job.done:job.error=exc
            finally:
                for job in wave:
                    if not job.done:self.complete(job)
    def close(self):
        with self.condition:
            self.closed=True;self.condition.notify_all()
        if self.worker and self.worker is not threading.current_thread():self.worker.join()
