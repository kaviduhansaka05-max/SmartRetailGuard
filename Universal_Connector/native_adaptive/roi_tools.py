"""Geometry for a conservative, supplemental hand-region pass; never fabricates boxes."""
import math

def center(box):return ((box[0]+box[2])/2,(box[1]+box[3])/2)
def distance(point,box):
    x,y=point
    return math.hypot(max(box[0]-x,0,x-box[2]),max(box[1]-y,0,y-box[3]))
def iou(a,b):
    inter=max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
    union=(a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-inter
    return inter/union if union>0 else 0.
def crop_box(hand,w,h):
    x,y=center(hand)
    size=min(384,max(128,round(6*max(hand[2]-hand[0],hand[3]-hand[1]))))
    # Keep the crop as square as the source permits.
    cw,ch=min(w,size),min(h,size)
    x1=max(0,min(w-cw,round(x-cw/2)));y1=max(0,min(h-ch,round(y-ch/2)))
    return x1,y1,x1+cw,y1+ch

def uncovered_hands(hands,objects,people):
    candidates=[]
    for hand in hands:
        b=hand["xyxy"];c=center(b);limit=max(16,1.4*max(b[2]-b[0],b[3]-b[1]))
        # Require a current pose wrist, not an isolated unrelated hand prediction.
        if not any(distance(wrist,b)<=max(16,.16*max(1,p["box"][2]-p["box"][0])) for p in people.values() for wrist in p["wrists"].values()):continue
        if any(distance(c,obj["xyxy"])<=limit for obj in objects):continue
        if not any(iou(b,h["xyxy"])>.45 for h in candidates):candidates.append(hand)
    return sorted(candidates,key=lambda h:center(h["xyxy"]))

def merge_crop_objects(objects,rows,hand,crop,w,h,area_limit):
    """Only accept actual >=.30 crop predictions near the original hand."""
    x,y,x2,y2=crop;cw,ch=x2-x,y2-y
    box=hand["xyxy"];hc=center(box);limit=max(16,1.4*max(box[2]-box[0],box[3]-box[1]))
    accepted=[];rejects=0
    for row in rows:
        try:a,b,c,d,score=map(float,row[:5])
        except (TypeError,ValueError):rejects+=1;continue
        if not all(math.isfinite(v) for v in (a,b,c,d,score)) or score<.30 or c<=a or d<=b:rejects+=1;continue
        # Do not accept truncation against artificial crop edges.
        if (x>0 and a<=2) or (y>0 and b<=2) or (x2<w and c>=cw-2) or (y2<h and d>=ch-2):rejects+=1;continue
        mapped=(max(0,round(a+x)),max(0,round(b+y)),min(w-1,round(c+x)),min(h-1,round(d+y)))
        aa,bb,cc,dd=mapped;area=max(0,cc-aa)*max(0,dd-bb)/(w*h)
        if not area or area>area_limit or distance(hc,mapped)>limit:rejects+=1;continue
        if any(iou(mapped,v["xyxy"])>=.45 for v in objects+accepted):rejects+=1;continue
        accepted.append({"xyxy":mapped,"score":score,"area_ratio":area,"source":"hand_roi"})
    return accepted,rejects
