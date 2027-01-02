"""Precision and comparison helpers from the combined 100DOH benchmark."""
import copy
import numpy as np

def iou(a,b):
    overlap=max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
    aa=max(0,a[2]-a[0])*max(0,a[3]-a[1]);bb=max(0,b[2]-b[0])*max(0,b[3]-b[1])
    return float(overlap/(aa+bb-overlap)) if aa+bb>overlap else 0.

def rows(x):
    if x is None:return np.empty((0,10))
    a=np.asarray(x)
    if a.ndim!=2 or a.shape[1]!=10 or not np.isfinite(a).all():raise RuntimeError('Invalid original detector output')
    return a

def compare(a,b):
    result={}
    for index,name in enumerate(('hands','objects')):
        ref=rows(a[index]);pred=rows(b[index])
        pairs=sorted(((iou(x[:4],y[:4]),i,j) for i,x in enumerate(ref) for j,y in enumerate(pred)),reverse=True)
        r=set();p=set();ious=[];scores=[];states=0;offset=[]
        for score,i,j in pairs:
            if score<.5:break
            if i in r or j in p:continue
            r.add(i);p.add(j);ious.append(score);scores.append(abs(float(ref[i,4]-pred[j,4])))
            if index==0:
                states+=int(ref[i,5]!=pred[j,5] or ref[i,9]!=pred[j,9])
                offset.append(float(np.max(np.abs(ref[i,6:9]-pred[j,6:9]))))
        result[name]=dict(reference=len(ref),candidate=len(pred),matched=len(r),missed=len(ref)-len(r),
            extra=len(pred)-len(p),min_iou=min(ious) if ious else None,max_score_diff=max(scores) if scores else None,
            hand_state_or_side_changes=states,max_hand_offset_diff=max(offset) if offset else None)
    return result

def grade(comparison):
    # Strict screening gate, not bitwise equivalence or event accuracy.
    return all(v['missed']==v['extra']==v['hand_state_or_side_changes']==0 and
        (v['min_iou'] is None or v['min_iou']>=.90) and
        (v['max_score_diff'] is None or v['max_score_diff']<=.05)
        for v in comparison.values())

def half_wrapper(torch,source,channels_last):
    class Block(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.inner=copy.deepcopy(source).eval().half()
            if channels_last:self.inner.to(memory_format=torch.channels_last)
        def forward(self,x):
            fmt=torch.channels_last if channels_last else torch.contiguous_format
            y=self.inner(x.to(dtype=torch.float16,memory_format=fmt))
            # Keep RPN, ROI ops, classifier, regression, contact/side and NMS in FP32.
            return y.float().contiguous()
    return Block().eval()

def fused_fp32_wrapper(torch,source):
    """Fuse evaluation Conv+BN pairs, use channels-last, keep FP32 throughout."""
    model=copy.deepcopy(source).eval().float()
    nn=torch.nn
    def fuse_tree(block):
        for child in list(block.children()):
            fuse_tree(child)
        # The supplied ResNet uses adjacent pairs in Sequential and named
        # conv1/bn1, conv2/bn2, conv3/bn3 in its Bottleneck blocks.
        pairs=[]
        if isinstance(block,nn.Sequential):
            keys=list(block._modules)
            pairs.extend(zip(keys[:-1],keys[1:]))
        else:
            pairs.extend((f'conv{i}',f'bn{i}') for i in (1,2,3))
        for a,b in pairs:
            conv=getattr(block,a,None);bn=getattr(block,b,None)
            if isinstance(conv,nn.Conv2d) and isinstance(bn,nn.BatchNorm2d):
                setattr(block,a,nn.utils.fuse_conv_bn_eval(conv,bn))
                setattr(block,b,nn.Identity())
    fuse_tree(model)
    model.to(memory_format=torch.channels_last)
    class Block(nn.Module):
        def __init__(self):
            super().__init__();self.inner=model
        def forward(self,x):
            return self.inner(x.contiguous(memory_format=torch.channels_last)).contiguous()
    return Block().eval()

