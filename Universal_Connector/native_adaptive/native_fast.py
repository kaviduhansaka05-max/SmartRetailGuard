"""Combined original 100DOH acceleration with sampled runtime audits.

Model swaps are scoped to one call; the shared model bank serializes inference.
All stock weights are retained for fallback. No new weights or rule changes.
"""
import time
from native_precision import half_wrapper, fused_fp32_wrapper, compare, grade
from fast_100doh import CandidateOnlyDetector

class NativeFastDetector:
    def __init__(self, detector, torch_module=None, engine_config=None):
        if torch_module is None:
            import torch as torch_module
        self.torch=torch_module
        self.detector=detector
        self.net=detector.fasterRCNN
        self.base=self.net.RCNN_base
        self.top=self.net.RCNN_top
        self.original=self.net.forward
        self.fast_base=self.fast_top=self.patched=self.adapter=None
        self.enabled=False; self.reason=None
        self.calls=self.checks=self.passes=self.fallbacks=0
        self.last_candidate=self.last_total=0
        self.last_checked=self.last_fast=False
        self.by_source={};self.blocked_paths={};self.fast_check_ms=[];self.stock_check_ms=[]
        self.max_audited_offset=0.
        self.engine_blocks=[];self.engine_block_history=[];self.engine_init_error=None
        try:
            self.adapter=CandidateOnlyDetector(detector)
            if not self.adapter.enabled:
                raise RuntimeError(self.adapter.reason)
            self.patched=self.net.forward
            self.restore()
            self.fast_top=half_wrapper(self.torch,self.top,True)
            self.fast_base=fused_fp32_wrapper(self.torch,self.base)
            if engine_config:
                try:
                    from engine_runtime import make_trt_block
                    fast_top=make_trt_block(self.torch,self.top,self.fast_top,"top",**engine_config,fp16=True)
                    fast_base=make_trt_block(self.torch,self.base,self.fast_base,"base",**engine_config,fp16=False,
                                             max_pixels=int(self.adapter.cfg.TEST.MAX_SIZE))
                    self.fast_top,self.fast_base=fast_top,fast_base
                    self.engine_blocks=[fast_base,fast_top]
                except Exception as exc:
                    self.engine_init_error=type(exc).__name__+": "+str(exc)
                    print("TensorRT convolution unavailable; using Native Fast:",self.engine_init_error,flush=True)
            self.enabled=True
            print('100DOH Native Fast: fused FP32 base, FP16 ROI top, candidate-only auxiliaries.',flush=True)
        except Exception as exc:
            self.fallbacks+=1
            self.disable('Initialization: '+str(exc))
        finally:
            self.restore()

    def reset_session(self):
        self.calls=self.checks=self.passes=self.fallbacks=0
        self.by_source.clear();self.blocked_paths.clear()
        self.fast_check_ms.clear();self.stock_check_ms.clear()
        self.max_audited_offset=0.
        if self.enabled:self.reason=None
        for block in self.engine_blocks:
            block.calls=block.engine_calls=block.fallback_calls=0
            block.build_seconds=block.execution_ms_total=0.
        self.last_candidate=self.last_total=0
        self.last_checked=self.last_fast=False

    def restore(self):
        self.net.RCNN_base=self.base
        self.net.RCNN_top=self.top
        self.net.forward=self.original

    def disable(self,reason):
        self.restore()
        self.enabled=False;self.reason=reason
        # Release optimized copies after a permanent fallback.
        self.fast_base=self.fast_top=self.patched=None
        for block in self.engine_blocks:
            block.context=block.engine=block.runtime=None;block.ready=False;block.failed=reason
        self.engine_block_history=[v.status() for v in self.engine_blocks] or self.engine_block_history
        self.engine_blocks=[]
        print('100DOH Native Fast disabled:',reason,flush=True)

    def execute(self,img,fast=False):
        self.restore()
        try:
            if fast:
                self.net.RCNN_base=self.fast_base
                self.net.RCNN_top=self.fast_top
                self.net.forward=self.patched
            self.torch.cuda.synchronize()
            t=time.perf_counter()
            with self.torch.inference_mode():
                result=self.detector.detect(img.copy(),viz=False)
            self.torch.cuda.synchronize()
            return result,(time.perf_counter()-t)*1000
        finally:
            self.restore()

    def detect(self,img,kind='full',camera='default'):
        self.calls+=1
        self.last_checked=self.last_fast=False
        self.last_candidate=self.last_total=0
        key=(camera,kind)
        if not self.enabled or key in self.blocked_paths:
            return self.execute(img)[0]
        count=self.by_source.get(key,0)+1;self.by_source[key]=count
        audit=count<=3 or count%60==0
        try:
            result,fast_ms=self.execute(img,True)
            self.last_candidate=self.adapter.last_candidate
            self.last_total=self.adapter.last_total
            self.last_fast=True
        except Exception as exc:
            self.fallbacks+=1
            self.disable('Optimized inference failed: '+str(exc))
            return self.execute(img)[0]
        if not audit:
            return result
        self.last_checked=True;self.checks+=1
        # A stock error propagates instead of masquerading as a successful fallback.
        reference,stock_ms=self.execute(img)
        self.fast_check_ms.append(fast_ms);self.stock_check_ms.append(stock_ms)
        try:
            comparison=compare(reference,result)
            drift=comparison['hands']['max_hand_offset_diff'] or 0.
            self.max_audited_offset=max(self.max_audited_offset,drift)
            # Use the previous strict gate plus a conservative additional offset bound.
            if not grade(comparison) or drift>.005:
                raise RuntimeError('Detection agreement or hand-offset tolerance failed')
            self.passes+=1
        except Exception as exc:
            self.fallbacks+=1;self.last_fast=False
            reason='Camera '+str(camera)+' '+kind+' audit: '+str(exc)
            self.blocked_paths[key]=reason
            self.reason=reason
            print('100DOH stock fallback for this camera/path only:',reason,flush=True)
        # Audited samples always use the stock output.
        return reference

    def status(self):
        return dict(active=self.enabled,reason=self.reason,calls=self.calls,paired_checks=self.checks,
                    paired_passes=self.passes,fallbacks=self.fallbacks,
                    max_audited_hand_offset_difference=self.max_audited_offset,
                    stock_paths=[dict(camera=c,path=k,reason=r) for (c,k),r in list(self.blocked_paths.items())],
                    audit_policy='first 3 per camera and full/ROI path, then every 60 calls per path; includes warmup; mismatch falls back for that path only; execution failure disables globally',
                    offset_limit=.005,minimum_box_iou=.90,maximum_score_difference=.05,
                    trt_blocks=[v.status() for v in self.engine_blocks] or self.engine_block_history,trt_init_error=self.engine_init_error)
