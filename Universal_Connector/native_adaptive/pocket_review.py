"""Separate early observations from V11 concealment decisions."""
from roi_tools import center, distance, iou

REGIONS=("left_side_pocket_region","right_side_pocket_region","waist_or_pocket_region")

def in_region(point,rect):
    return rect[0]<=point[0]<=rect[2] and rect[1]<=point[1]<=rect[3]

def observe(st,frame,rate,people,objects,annotations):
    # Tracks are local to the existing V11 engine; a reset also clears this state.
    records=st.setdefault("early_pocket_records",{})
    events=[];active=[]
    for a in annotations:
        p=people.get(a["person_id"],{});wrist=p.get("wrists",{}).get(a["hand"])
        if wrist is None or not a.get("hand_box_supported"):continue
        box=a["box"];point=center(box)
        hit=next((name for name in REGIONS if name in p.get("zones",{})
                  and in_region(point,p["zones"][name]) and in_region(wrist,p["zones"][name])),None)
        if not hit:continue
        # Use only actual current detections associated with this track.
        source=next((o.get("source","full_frame") for o in objects if iou(o["xyxy"],box)>.95),"unknown")
        key=(a["person_id"],a["item_id"],a["hand"])
        old=records.get(key)
        if old and old["last_frame"]==frame:continue
        same_episode=old is not None and 0<frame-old["last_frame"]<=max(1,round(rate*.5))
        hits=old["hits"]+1 if same_episode else 1
        sent=old["sent"] if same_episode else False
        rec=dict(last_frame=frame,hits=hits,sent=sent)
        payload={"person_id":a["person_id"],"item_candidate_id":a["item_id"],"hand":a["hand"],
                 "region":hit,"source":source,"object_confidence":float(a["confidence"]),
                 "consecutive_observations":hits,"frame":frame,
                 "interpretation":"Actual hand-associated object near an estimated pocket region; no evidence of insertion, disappearance, or theft is implied."}
        active.append(payload)
        if not same_episode:
            events.append(("observation",dict(payload,event_type="OBJECT_NEAR_ESTIMATED_POCKET")))
        if hits>=2 and not sent:
            rec["sent"]=True
            events.append(("concealment",dict(payload,event_type="EARLY_POCKET_REVIEW",
                       evidence_level="REPEATED_NEAR_POCKET",interpretation="Repeated observed hand-associated object within a pose-estimated pocket region. Review only; normal handling is possible.")))
        records[key]=rec
    for key,rec in list(records.items()):
        if frame-rec["last_frame"]>max(3,round(rate*2)):del records[key]
    return events,active
