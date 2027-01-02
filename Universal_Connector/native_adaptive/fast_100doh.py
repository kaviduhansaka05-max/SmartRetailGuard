"""Exact candidate-only padded ROI inference for the supplied 100DOH model.

Only the auxiliary head on proposals already rejected by the original classifier
is omitted. The original unpadded ROI head, classifier, box regression and NMS
all run at the original settings. Runtime output parity checks fail closed.
"""
import inspect,importlib,types,time
import numpy as np

def equal_detections(a,b):
    if not isinstance(a,(tuple,list)) or not isinstance(b,(tuple,list)) or len(a)!=2 or len(b)!=2:return False
    for aa,bb in zip(a,b):
        if aa is None or bb is None:
            if aa is not None or bb is not None:return False
            continue
        aa,bb=np.asarray(aa),np.asarray(bb)
        if aa.shape!=bb.shape or aa.ndim!=2 or aa.shape[1]!=10:return False
        if not np.isfinite(aa).all() or not np.isfinite(bb).all():return False
        # Classifier boxes/scores and categorical contact/side labels must match.
        if not np.allclose(aa[:,:4],bb[:,:4],rtol=0,atol=.01):return False
        if not np.allclose(aa[:,4],bb[:,4],rtol=0,atol=.0001):return False
        if not np.array_equal(aa[:,[5,9]],bb[:,[5,9]]):return False
        if not np.allclose(aa[:,6:9],bb[:,6:9],rtol=1e-4,atol=.0001):return False
    return True

def candidate_mask(scores,obj_threshold,hand_threshold):
    return (scores[:,1]>obj_threshold)|(scores[:,2]>hand_threshold)

def eligible_source(original):
    try:
        source=inspect.getsource(original)
    except (OSError,TypeError):return False
    # Only adapt this known implementation structure, never an arbitrary model.
    return all(x in source for x in (
        'self.RCNN_base(im_data)','self.RCNN_rpn(base_feat, im_info, gt_boxes, num_boxes)',
        'self.enlarge_bbox(im_info, rois, 0.3)','self._head_to_tail(pooled_feat_padded)',
        'self.extension_layer(pooled_feat, pooled_feat_padded, None, box_info)',
        'cls_prob = F.softmax(cls_score, 1)'))

def eligible_detect(detect):
    try:source=inspect.getsource(detect)
    except (OSError,TypeError):return False
    return all(x in source for x in ('scores[:,j]>self.thresh_hand','scores[:,j]>self.thresh_obj',
        'cls_dets = cls_dets[keep.view(-1).long()]','return hand_dets, obj_dets'))

class CandidateOnlyDetector:
    def __init__(self,detector):
        self.detector=detector;self.net=detector.fasterRCNN
        self.original=self.net.forward;self.reason=None
        self.enabled=eligible_source(self.original) and eligible_detect(detector.detect) and not self.net.training
        self.calls=0;self.checks=0;self.fallbacks=0;self.last_candidate=0;self.last_total=0
        self.last_checked=False;self.last_fast=False;self.by_kind={}
        self.fast_check_ms=[];self.stock_check_ms=[]
        if not self.enabled:self.reason='Unsupported 100DOH forward implementation; original selected'
        if self.enabled:
            try:
                module=importlib.import_module(self.original.__func__.__module__)
                self.cfg=module.cfg;self.roi_align=module.roi_align;self.roi_pool=module.roi_pool
                self.net.forward=types.MethodType(lambda net,*args:self.forward(*args),self.net)
            except Exception as exc:
                self.disable('Initialization: '+str(exc))
    def disable(self,reason):
        self.enabled=False;self.reason=reason
        self.net.forward=self.original
        print('100DOH acceleration disabled:',reason,flush=True)
    def forward(self,im_data,im_info,gt_boxes,num_boxes,box_info):
        import torch
        from torch.nn import functional as F
        net=self.net
        if net.training or im_data.size(0)!=1:
            raise RuntimeError('Candidate-only inference requires one evaluation image')
        im_info=im_info.data;gt_boxes=gt_boxes.data;num_boxes=num_boxes.data;box_info=box_info.data
        feat=net.RCNN_base(im_data)
        rois,rpn_cls,rpn_box=net.RCNN_rpn(feat,im_info,gt_boxes,num_boxes)
        flat=rois.view(-1,5)
        pool={'align':self.roi_align,'pool':self.roi_pool}.get(self.cfg.POOLING_MODE)
        if pool is None:raise RuntimeError('Unknown pooling mode')
        # Identical unpadded classification and regression path.
        features=net._head_to_tail(pool(feat,flat,net.roi_output_size,net.roi_scale))
        bbox_pred=net.RCNN_bbox_pred(features)
        scores=F.softmax(net.RCNN_cls_score(features),1)
        if scores.ndim!=2 or scores.shape[1]!=3:raise RuntimeError('Unexpected classifier shape')
        keep=candidate_mask(scores,self.detector.thresh_obj,self.detector.thresh_hand)
        ids=torch.nonzero(keep).flatten()
        n=flat.shape[0];self.last_total=n;self.last_candidate=ids.numel()
        # The stock detector only consumes extension outputs for proposals
        # whose class score exceeds the corresponding threshold.
        contact=features.new_zeros((1,n,5));offset=features.new_zeros((1,n,3));side=features.new_zeros((1,n,1))
        if ids.numel():
            padded=net.enlarge_bbox(im_info,rois,.3).view(-1,5)[ids]
            padded_feat=net._head_to_tail(pool(feat,padded,net.roi_output_size,net.roi_scale))
            ext=net.extension_layer(features[ids],padded_feat,None,box_info)
            contact[:,ids,:]=ext[0][0];offset[:,ids,:]=ext[1][0];side[:,ids,:]=ext[2][0]
        return rois,scores.view(1,rois.size(1),-1),bbox_pred.view(1,rois.size(1),-1),0,0,0,0,None,[(contact,0),(offset,0),(side,0)]
    def detect(self,img,kind='full'):
        self.calls+=1;self.last_checked=False;self.last_fast=False;self.last_candidate=0;self.last_total=0
        if not self.enabled:return self.detector.detect(img.copy(),viz=False)
        count=self.by_kind.get(kind,0)+1;self.by_kind[kind]=count
        # First three full frames and first three rescue crops, plus periodic audit.
        check=count<=3 or count%60==0
        patched=self.net.forward
        try:
            t=time.perf_counter()
            fast=self.detector.detect(img.copy(),viz=False)
            fast_ms=(time.perf_counter()-t)*1000
            self.last_fast=True
            if not check:return fast
            self.checks+=1;self.last_checked=True
            self.net.forward=self.original
            t=time.perf_counter()
            reference=self.detector.detect(img.copy(),viz=False)
            self.fast_check_ms.append(fast_ms);self.stock_check_ms.append((time.perf_counter()-t)*1000)
            if not equal_detections(fast,reference):
                self.fallbacks+=1;self.last_fast=False
                self.disable('Output parity check failed; using original 100DOH')
            else:self.net.forward=patched
            # Checked samples always feed the original result to the rule engine.
            return reference
        except Exception as exc:
            self.fallbacks+=1;self.last_fast=False
            self.disable('Optimized inference failure: '+str(exc))
            return self.detector.detect(img.copy(),viz=False)
