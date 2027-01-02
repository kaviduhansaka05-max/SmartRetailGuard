"""Source-frame crops tied exclusively to the concealment engine's current person ID."""
import math

def crop_person(image,box,pad=.08):
    if box is None or len(box)!=4:return None
    try:
        x,y,x2,y2=map(float,box)
        if not all(math.isfinite(v) for v in (x,y,x2,y2)) or x2<=x or y2<=y:return None
        h,w=image.shape[:2]
        if x2<=0 or y2<=0 or x>=w or y>=h:return None
        dx=(x2-x)*pad;dy=(y2-y)*pad
        rect=(max(0,math.floor(x-dx)),max(0,math.floor(y-dy)),min(w,math.ceil(x2+dx)),min(h,math.ceil(y2+dy)))
        a,b,c,d=rect
        if c-a<2 or d-b<2:return None
        return image[b:d,a:c].copy(),list(rect)
    except (TypeError,ValueError,AttributeError,OverflowError):return None

def packet_crop(packet,person,step):
    if not person:return None
    crop=crop_person(packet.image,person.get("box"))
    if crop is None:return None
    img,rect=crop
    return dict(image=img,bbox=rect,frame=packet.sequence,source_s=round(packet.source_time,4),rule_frame=step)

def attach_evidence(st,idx,packet,people,annotations,events,rate,cv2):
    """Remember only recent real matched-item observations; never use a different track."""
    cache=st.setdefault("person_crop_cache",{})
    for key,entry in list(cache.items()):
        if idx-entry["rule_frame"]>max(3,round(4*rate)):del cache[key]
    # One crop per current person even if multiple candidates belong to them.
    current={}
    def get(pid):
        if pid not in current:current[pid]=packet_crop(packet,people.get(pid),idx)
        return current[pid]
    for a in annotations:
        key=(a["person_id"],a["item_id"])
        entry=get(key[0])
        if entry is not None:
            # Limit cached pixels without changing the exact position/timestamp.
            image=entry["image"];h,w=image.shape[:2];scale=min(1,960/max(h,w))
            if scale<1:image=cv2.resize(image,(max(1,round(w*scale)),max(1,round(h*scale))),interpolation=cv2.INTER_AREA)
            cache[key]=dict(entry,image=image)
    while len(cache)>64:
        oldest=min(cache,key=lambda k:cache[k]["rule_frame"]);del cache[oldest]
    for module,event in events:
        if module!="concealment":continue
        pid=event.get("person_id");item=event.get("item_candidate_id")
        if pid is None:continue
        actual=get(pid)
        last=cache.get((pid,item))
        # A historical crop is only valid if it matches the last actual detection named by the rule.
        if last is not None and last["rule_frame"]!=event.get("last_observed_frame",idx):last=None
        event["_person_evidence"]={"alert":actual,"last_observed":last}
    return events

def save_crops(folder,stem,evidence,record,write_image):
    """Write crops separately; metadata excludes pixel arrays."""
    for key,field in (("alert","person_crop"),("last_observed","last_observed_person_crop")):
        item=evidence.get(key)
        if item is None:continue
        path=f"snapshots/{stem}_{field}.jpg"
        try:ok=write_image(str(folder/path),item["image"])
        except Exception:ok=False
        if ok:
            record[field]=path
            record[field+"_source_s"]=item["source_s"]
            record[field+"_frame"]=item["frame"]
            record[field+"_bbox"]=item["bbox"]
        else:record[field+"_error"]="Image write failed"
    record.setdefault("person_crop",None)
    record.setdefault("last_observed_person_crop",None)
    if evidence and not record["person_crop"]:
        record.setdefault("person_crop_error","No valid current associated person box or image write failed; no substitute person selected.")
