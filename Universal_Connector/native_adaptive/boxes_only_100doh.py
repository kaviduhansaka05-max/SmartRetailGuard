"""The downstream SRG rules use ONLY boxes + confidence, not auxiliary outputs.

This experiment runs the stock backbone, proposal network, unpadded ROI head,
class predictions, regression, clipping and NMS. It emits actual Nx5 results.
No padded ROI/extension outputs or invented contact metadata.
"""
import importlib,inspect,time
import numpy as np
from fast_100doh import eligible_source,eligible_detect

def first_five(value):
    if value is None:return None
    v=np.asarray(value)
    if not v.size:return np.empty((0,5),dtype=np.float32)
    if v.ndim!=2 or v.shape[1]<5:raise ValueError('Invalid box array')
    return v[:,:5].copy()

def equal_boxes(a,b):
    for x,y in zip(a,b):
        x,y=first_five(x),first_five(y)
        if x is None or y is None:
            if x is not None or y is not None:return False
            continue
        if x.shape!=y.shape or not np.isfinite(x).all() or not np.isfinite(y).all():return False
        if not np.allclose(x[:,:4],y[:,:4],atol=.01,rtol=0):return False
        if not np.allclose(x[:,4],y[:,4],atol=.0001,rtol=0):return False
    return len(a)==len(b)==2

def consumer_supports_boxes(base,con,cash):
    try:
        usable=inspect.getsource(base.usable_boxes)
        match=inspect.getsource(con.match_hand_object_candidates)
        process=inspect.getsource(cash.CashierEngine.process)
        norm=inspect.getsource(cash.normalize_hand_dets)
    except (OSError,AttributeError,TypeError):return False
    return ('row[:5]' in usable and 'hand_box_supported' in match
        and 'hand["contact"]' not in match and 'hb["contact"]' not in process and "hb['contact']" not in process and "hb.get('contact'" not in process
        and 'r[:4]' in norm and 'else None' in norm)

class BoxesOnly:
    def __init__(self,detector,compatible):
        self.detector=detector;self.net=detector.fasterRCNN
        self.reason=None;self.checks=0;self.fallbacks=0
        self.by_kind={};self.fast_check_ms=[];self.stock_check_ms=[]
        self.last_checked=False;self.last_fast=False;self.last_total=0;self.last_candidate=0
        self.enabled=compatible and eligible_source(self.net.forward) and eligible_detect(detector.detect) and not self.net.training
        if not self.enabled:self.reason='Unsupported detector or downstream rule implementation'
        if self.enabled:
            try:
                self.mod=importlib.import_module(detector.detect.__func__.__module__)
                self.fwd=importlib.import_module(self.net.forward.__func__.__module__)
            except Exception as exc:self.disable(str(exc))
    def disable(self,reason):
        self.enabled=False;self.reason=reason
        print('Boxes-only disabled:',reason,flush=True)
    def infer(self,img):
        import torch
        from torch.nn import functional as F
        d=self.detector;n=self.net;m=self.mod;cfg=m.cfg
        if n.training:raise RuntimeError('Evaluation model required')
        if d.input_format=='RGB':img=img[:,:,::-1]
        cfg.CUDA=(d.device=='cuda')  # preserve stock detector semantics
        blob,scales=m._get_image_blob(img)
        if len(scales)!=1:raise RuntimeError('Expected one image scale')
        im_data=torch.from_numpy(blob).permute(0,3,1,2).contiguous().to(d.device)
        info=torch.tensor([[blob.shape[1],blob.shape[2],scales[0]]],dtype=torch.float32,device=d.device)
        gt=torch.zeros((1,1,5),dtype=torch.float32,device=d.device)
        num=torch.zeros(1,dtype=torch.long,device=d.device)
        with torch.inference_mode():
            feat=n.RCNN_base(im_data)
            rois,_,_=n.RCNN_rpn(feat,info,gt,num)
            pool={'align':self.fwd.roi_align,'pool':self.fwd.roi_pool}.get(cfg.POOLING_MODE)
            if pool is None:raise RuntimeError('Unsupported pooling mode')
            regular=n._head_to_tail(pool(feat,rois.view(-1,5),n.roi_output_size,n.roi_scale))
            scores=F.softmax(n.RCNN_cls_score(regular),1)
            if scores.shape[1]!=3 or list(d.pascal_classes)!=['__background__','targetobject','hand']:raise RuntimeError('Unexpected class layout')
            boxes=rois[:,:,1:5]
            if not cfg.TEST.BBOX_REG:raise RuntimeError('Unsupported no-regression configuration')
            deltas=n.RCNN_bbox_pred(regular).view(1,-1,4*len(d.pascal_classes))
            if cfg.TRAIN.BBOX_NORMALIZE_TARGETS_PRECOMPUTED:
                std=torch.tensor(cfg.TRAIN.BBOX_NORMALIZE_STDS,dtype=torch.float32,device=d.device)
                mean=torch.tensor(cfg.TRAIN.BBOX_NORMALIZE_MEANS,dtype=torch.float32,device=d.device)
                deltas=(deltas.view(-1,4)*std+mean).view(1,-1,4*len(d.pascal_classes))
            pred=m.clip_boxes(m.bbox_transform_inv(boxes,deltas,1),info,1)
            pred=(pred/scales[0]).reshape(-1,4*len(d.pascal_classes))
            results=[]
            for j,threshold in [(2,d.thresh_hand),(1,d.thresh_obj)]:
                inds=torch.nonzero(scores[:,j]>threshold).view(-1)
                if not inds.numel():results.append(None);continue
                cs=scores[:,j][inds];_,order=torch.sort(cs,0,True)
                cb=pred[inds][:,j*4:(j+1)*4]
                det=torch.cat((cb,cs.unsqueeze(1)),1)[order]
                keep=m.nms(cb[order,:],cs[order],cfg.TEST.NMS)
                results.append(det[keep.view(-1).long()].cpu().numpy())
            return tuple(results)
    def original(self,img):return self.detector.detect(img.copy(),viz=False)
    def detect(self,img,kind='full'):
        self.last_fast=False;self.last_checked=False
        if not self.enabled:return self.original(img)
        count=self.by_kind.get(kind,0)+1;self.by_kind[kind]=count
        try:
            t=time.perf_counter();fast=self.infer(img);a=(time.perf_counter()-t)*1000
            self.last_fast=True
            if count<=3 or count%60==0:
                self.last_checked=True;self.checks+=1
                t=time.perf_counter();stock=self.original(img);b=(time.perf_counter()-t)*1000
                self.fast_check_ms.append(a);self.stock_check_ms.append(b)
                if not equal_boxes(fast,stock):
                    self.fallbacks+=1;self.last_fast=False;self.disable('Bounding-box parity check failed')
                return stock
            return fast
        except Exception as exc:
            self.fallbacks+=1;self.last_fast=False;self.disable(str(exc))
            return self.original(img)
