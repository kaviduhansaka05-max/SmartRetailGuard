"""Pure Python timing summaries and honest clip-level evaluation."""
import csv, json, html, math, statistics, zipfile
from pathlib import Path

def safe(x):
    if isinstance(x,dict):return {str(k):safe(v) for k,v in x.items()}
    if isinstance(x,(list,tuple,set)):return [safe(v) for v in x]
    if hasattr(x,"item"):
        try:return safe(x.item())
        except (ValueError,TypeError):pass
    if hasattr(x,"tolist"):return safe(x.tolist())
    if isinstance(x,float) and not math.isfinite(x):return None
    if isinstance(x,(str,int,float,bool)) or x is None:return x
    return str(x)

def pct(values,p=.95):
    return round(sorted(values)[max(0,math.ceil(p*len(values))-1)],2) if values else None

def avg(values): return round(statistics.mean(values),2) if values else None

def positive_event(event,role):
    raw=event["raw"]
    if role=="floor":
        return event["module"]=="concealment" and raw.get("event_type")=="POSSIBLE_CONCEALMENT_REVIEW" and raw.get("evidence_level")=="MULTI_CUE_SEQUENCE"
    return event["module"]=="cashier" and raw.get("event_type") in ("COUNTER_TO_HIP_REVIEW","DRAWER_OPEN_NO_CUSTOMER","CASH_NO_VISIBLE_HANDOVER")

def evaluate(events,role,truth,truth_start,complete,has_cash=True):
    hits=[e for e in events if positive_event(e,role)]
    result={"truth":truth,"prediction":bool(hits),"outcome":None,"first_alert_source_s":hits[0]["source_s"] if hits else None,
            "first_alert_after_onset_s":None,"onset_to_local_alert_s":None,
            "definition":"Floor: strong multi-cue concealment review only. Cashier: one of the three original anomaly rules. Behaviour review is separate."}
    if truth=="unknown" or not complete:return result
    result["outcome"]=("TP" if hits else "FN") if truth=="positive" else ("FP" if hits else "TN")
    if truth=="positive" and truth_start is not None:
        after=next((e for e in hits if e["source_s"]>=truth_start),None)
        if after:
            result["first_alert_after_onset_s"]=round(after["source_s"]-truth_start,3)
            ready=after.get("local_alert_ready_elapsed_s",after.get("local_result_elapsed_s"))
            result["onset_to_local_alert_s"]=None if ready is None else round(ready-truth_start,3)
    return result

def summary(config,rows,events,counters,latest,seconds,status,notes):
    elapsed=max(0.001,seconds)
    fields={k for row in rows for k in row if k.endswith("_ms")}
    timings={k:{"mean":avg([r[k] for r in rows if r.get(k) is not None]),"p95":pct([r[k] for r in rows if r.get(k) is not None])} for k in sorted(fields)}
    return safe({"configuration":config,"status":status,"wall_seconds":round(seconds,3),
        "decoded_frames":counters["decoded"],"preview_display_frames":counters["displayed"],"sampled_frames":counters["sampled"],
        "processed_frames":len(rows),"dropped_analysis_samples":counters["dropped"],"pending_or_cancelled":max(0,counters["sampled"]-counters["dropped"]-len(rows)),
        "decode_fps":round(counters["decoded"]/max(.001,counters.get("decode_seconds",seconds)),2),
        "preview_display_fps":round(counters["displayed"]/max(.001,counters.get("decode_seconds",seconds)),2),
        "analysis_throughput_fps":round(len(rows)/elapsed,2),
        "sample_coverage_percent":round(100*len(rows)/max(1,counters["sampled"]),2),
        "max_detected_people":max([r.get("people",0) for r in rows]+[0]),
        "concealment_diagnostics":{"frames_with_hands":sum((r.get("hands") or 0)>0 for r in rows),"frames_with_items":sum((r.get("items") or 0)>0 for r in rows),"frames_with_matches":sum((r.get("candidates") or 0)>0 for r in rows),"roi_passes":sum(r.get("roi_calls") or 0 for r in rows),"roi_accepted_objects":sum(r.get("roi_accepted") or 0 for r in rows),"full_raw_objects":sum(r.get("raw_full_objects") or 0 for r in rows),"full_kept_objects":sum(r.get("full_kept") or 0 for r in rows)},
        "timings_ms":timings,
        "cashier_adaptive":{"full_hand_passes":sum(r.get("cashier_hand_fallback_executed") is True for r in rows),
             "skipped_hand_passes":sum(r.get("cashier_hand_fallback_executed") is False for r in rows),
             "mean_hand_inference_ms_per_cashier_sample":round(sum(r.get("100DOH_ms",0) or 0 for r in rows)/len(rows),2) if config["role"]=="cashier" and rows else None,
             "gate_reasons":{k:sum(r.get("cashier_hand_gate_reason")==k for r in rows) for k in sorted({r.get("cashier_hand_gate_reason") for r in rows if r.get("cashier_hand_gate_reason")})}},
        "shared_yolo_calls_saved":sum(r.get("shared_yolo_calls_saved",0) for r in rows),
        "hand_acceleration":{"fast_calls":sum(r.get("hand_fast_calls",0) for r in rows),
            "parity_checks":sum(r.get("hand_parity_checks",0) for r in rows),
            "fallbacks":sum(r.get("hand_accel_fallbacks",0) for r in rows),
            "padded_candidate_proposals":sum(r.get("hand_padded_candidates",0) for r in rows),
            "original_padded_proposals":sum(r.get("hand_padded_total",0) for r in rows)},
        "batch_diagnostics":{"batched_yolo_predictions":sum(r.get("yolo_batched_calls",0) for r in rows),
            "mean_yolo_batch_size":round(sum(r.get("yolo_batch_items_total",0) for r in rows)/max(1,sum(r.get("yolo_batched_calls",0) for r in rows)),2),
            "single_image_fallbacks":sum(r.get("yolo_batch_fallbacks",0) for r in rows),
            "largest_scheduler_wave":max([r.get("scheduler_wave_size",1) for r in rows]+[0])},"event_counts":{m:sum(e["module"]==m for e in events) for m in ("analytics","behaviour","concealment","cashier","observation")},
        "early_pocket_observations":sum(e["raw"].get("event_type")=="OBJECT_NEAR_ESTIMATED_POCKET" for e in events),
        "early_pocket_reviews":sum(e["raw"].get("event_type")=="EARLY_POCKET_REVIEW" for e in events),
        "latest_metrics":latest,"evaluation":evaluate(events,config["role"],config["truth"],config.get("truth_start_s"),status=="completed"),
        "notes":notes})

def write_report(folder,config,rows,events,counters,latest,seconds,status,notes):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    report=summary(config,rows,events,counters,latest,seconds,status,notes)
    for name,data in (("summary.json",report),("events.json",events)):
        (folder/name).write_text(json.dumps(safe(data),indent=2,allow_nan=False),encoding="utf-8")
    fields=sorted({k for r in rows for k in r}) or ["source_s"]
    with (folder/"frame_timings.csv").open("w",newline="",encoding="utf-8-sig") as f:
        w=csv.DictWriter(f,fields);w.writeheader();w.writerows(safe(rows))
    fields=["module","title","source_s","source_local_time","alert_local_time","frame","arrival_to_result_ms","local_result_elapsed_s","local_alert_ready_elapsed_s","capture_to_local_alert_ready_ms","snapshot","person_crop","person_crop_source_s","person_crop_frame","person_crop_bbox","person_crop_error","last_observed_person_crop","last_observed_person_crop_source_s","last_observed_person_crop_frame","last_observed_person_crop_bbox","last_observed_person_crop_error","raw"]
    with (folder/"events.csv").open("w",newline="",encoding="utf-8-sig") as f:
        w=csv.DictWriter(f,fields,extrasaction="ignore");w.writeheader()
        for e in events:w.writerow(dict(e,raw=json.dumps(safe(e["raw"]),ensure_ascii=False)))
    esc=lambda x:html.escape(str(x))
    simple={k:v for k,v in report.items() if not isinstance(v,(dict,list))}
    table=lambda items:"<table>"+ "".join(f"<tr><th>{esc(k.replace('_',' '))}</th><td>{esc(v)}</td></tr>" for k,v in items.items())+"</table>"
    sections=[("<h2>Run summary</h2>"+table(simple)),("<h2>Configuration</h2>"+table(config)),("<h2>Timing breakdown (milliseconds)</h2>"+table(report["timings_ms"])),("<h2>Concealment diagnostics</h2>"+table(report["concealment_diagnostics"])),("<h2>Clip-level evaluation</h2>"+table(report["evaluation"])),("<h2>Latest analytics and diagnostics</h2><pre>"+esc(json.dumps(report["latest_metrics"],indent=2))+"</pre>")]
    def event_html(e):
        blocks=[]
        for key,label in (("person_crop","Associated person at alert"),("last_observed_person_crop","Associated person at last observed item"),("snapshot","Full annotated frame")):
            path=e.get(key)
            if path:
                ts=e.get(key+"_source_s",e["source_s"])
                blocks.append("<figure style='margin:0;flex:1 1 220px'><figcaption>"+esc(label)+" · "+esc(ts)+"s</figcaption><a href='"+html.escape(path,quote=True)+"'><img src='"+html.escape(path,quote=True)+"' style='max-height:360px;width:auto;max-width:100%'></a></figure>")
        missing=e.get("person_crop_error")
        return "<article><b>"+esc(e["title"])+"</b> · "+esc(e["source_s"])+" s · "+esc(e["module"])+"<div style='display:flex;flex-wrap:wrap;gap:14px;margin-top:12px'>"+ "".join(blocks)+"</div>"+("<p>"+esc(missing)+"</p>" if missing else "")+"<pre>"+esc(json.dumps(safe(e["raw"]),indent=2))+"</pre></article>"
    sections.append("<h2>Events & evidence</h2>"+("".join(event_html(e) for e in events) or "<p>No events were emitted. This is not proof of absence.</p>"))
    sections.append("<h2>Limitations</h2><ul>"+"".join("<li>"+esc(n)+"</li>" for n in notes)+"</ul>")
    (folder/"report.html").write_text("<!doctype html><meta charset='utf-8'><title>SmartRetailGuard · Video Lab report</title><style>body{font:15px system-ui;background:#f1f5f9;color:#142137;max-width:1050px;margin:40px auto;padding:24px}h1,h2{color:#12365c}table,article,pre{background:white;border-radius:12px;padding:16px;width:100%;box-sizing:border-box}th,td{text-align:left;padding:10px;border-bottom:1px solid #e2e8f0;vertical-align:top}th{width:38%}pre{white-space:pre-wrap;overflow-wrap:anywhere}article{margin:8px 0}img{max-width:100%;height:auto}</style><h1>SmartRetailGuard · Video Lab</h1><p>Local replay evidence · AI flags require human verification.</p>"+"".join(sections),encoding="utf-8")
    return report

def export_zip(folder,destination):
    folder=Path(folder);destination=Path(destination)
    with zipfile.ZipFile(destination,"w",zipfile.ZIP_DEFLATED) as z:
        for p in sorted(folder.rglob("*")):
            if p.is_file() and p.resolve()!=destination.resolve(): z.write(p,p.relative_to(folder))
