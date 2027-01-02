"""Same YOLO checkpoints with a cached TensorRT backend and sampled parity checks."""
import json, shutil, time
from pathlib import Path
from engine_runtime import cache_directory, fingerprint, compare_yolo

class EngineYOLO:
    def __init__(self,paths,root,env,torch,batch_limit=4):
        self.paths=paths;self.root=root;self.env=env;self.torch=torch;self.limit=batch_limit
        self.engines={};self.failures={};self.blocked={};self.counts={};self.checks=0;self.passes=0
        self.fast_calls=0;self.stock_calls=0;self.build_seconds=0.;self.pairs=[]
        self.hashes={};self.drawer_batch_fallback_images=0
        self.compile_seconds=0.;self.cache_load_seconds=0.;self.cache_hits=0;self.cache_misses=0
        self.initialized=set();self.first_prediction_seconds=0.
    def reset_session(self):
        self.blocked.clear();self.counts.clear();self.pairs.clear()
        self.checks=self.passes=self.fast_calls=self.stock_calls=self.drawer_batch_fallback_images=0
        self.build_seconds=self.compile_seconds=self.cache_load_seconds=0.
        self.cache_hits=self.cache_misses=0;self.first_prediction_seconds=0.
    def engine_batch(self,model):
        # Drawer is uniquely expensive at its original 1280 input size.
        return 1 if model=="drawer" else self.limit
    def engine(self,model,size):
        from ultralytics import YOLO
        key=(model,size)
        if key in self.failures:raise RuntimeError(self.failures[key])
        if key not in self.engines:
            t=time.perf_counter()
            try:
                if model not in self.hashes:self.hashes[model]=fingerprint(self.paths[model])
                meta=dict(version=1,environment=self.env,model=model,checkpoint=self.hashes[model],imgsz=size,batch=self.engine_batch(model),precision="fp16",dynamic=True)
                folder=cache_directory(self.root,meta)
                local=folder/"weights.pt";path=folder/"weights.engine"
                if not path.is_file():
                    self.cache_misses+=1;build_start=time.perf_counter()
                    print("Building YOLO TensorRT",model,size,"(first time only)",flush=True)
                    shutil.copyfile(self.paths[model],local)
                    with self.torch.inference_mode(False),self.torch.no_grad():
                        exporter=YOLO(str(local))
                        output=Path(exporter.export(format="engine",imgsz=size,batch=self.engine_batch(model),device=0,half=True,
                              dynamic=True,workspace=.5,simplify=False,verbose=False))
                        del exporter
                    if output.resolve()!=path.resolve() or not path.is_file():raise RuntimeError("Unexpected export location")
                    (folder/"metadata.json").write_text(json.dumps(meta,indent=2),encoding="utf-8")
                    self.torch.cuda.empty_cache()
                    self.compile_seconds+=time.perf_counter()-build_start
                else:self.cache_hits+=1
                load_start=time.perf_counter()
                self.engines[key]=YOLO(str(path),task="pose" if model.startswith("pose") else "detect")
                self.cache_load_seconds+=time.perf_counter()-load_start
            except Exception as exc:
                self.failures[key]=type(exc).__name__+": "+str(exc)
                print("YOLO engine fallback",key,self.failures[key],flush=True)
                raise
            finally:self.build_seconds+=time.perf_counter()-t
        return self.engines[key]
    def run(self,key,images,cameras,stock):
        model,size,conf,classes=key;config=(model,size)
        source_ids=tuple(sorted(map(str,cameras)))
        path=(key,source_ids,tuple(images[0].shape),len(images))
        # All stock outputs are on CPU, including batched calls.
        def original():
            self.stock_calls+=len(images)
            return stock()
        if model=="drawer" and len(images)>self.engine_batch(model):
            self.drawer_batch_fallback_images+=len(images)
            return original()
        if config in self.failures or path in self.blocked:return original()
        try:
            engine=self.engine(model,size)
            t=time.perf_counter()
            with self.torch.inference_mode():
                results=engine.predict(images if len(images)>1 else images[0],imgsz=size,conf=conf,
                     classes=None if classes is None else list(classes),device=0,half=True,verbose=False,rect=True)
                results=[r.cpu() for r in results]
            self.torch.cuda.synchronize()
            ms=(time.perf_counter()-t)*1000
            if config not in self.initialized:
                self.first_prediction_seconds+=ms/1000;self.initialized.add(config)
            if len(results)!=len(images):raise RuntimeError("Engine returned wrong batch size")
            self.fast_calls+=len(images)
        except Exception as exc:
            self.failures[config]=type(exc).__name__+": "+str(exc)
            self.engines.pop(config,None)
            print("YOLO TensorRT fallback",config,self.failures[config],flush=True)
            return original()
        n=self.counts.get(path,0)+1;self.counts[path]=n
        if n<=3 or n%60==0:
            reference,stock_ms=original()
            self.pairs.append((ms,stock_ms))
            self.checks+=len(images)
            for a,b in zip(reference,results):
                try:ok,reason=compare_yolo(a,b)
                except Exception as exc:ok,reason=False,str(exc)
                if ok:self.passes+=1
                else:
                    self.blocked[path]=reason
                    print("YOLO parity fallback",model,size,source_ids,reason,flush=True)
            # Measure actual work, including audits. Audited samples always use reference.
            return reference,ms+stock_ms
        return results,ms
    def status(self):
        return dict(active=len(self.engines)>0,engine_calls=self.fast_calls,stock_calls=self.stock_calls,
                    audited_images=self.checks,passed_images=self.passes,build_seconds=self.build_seconds,
                    compile_seconds=self.compile_seconds,engine_wrapper_load_seconds=self.cache_load_seconds,first_prediction_seconds=self.first_prediction_seconds,cache_hits=self.cache_hits,cache_misses=self.cache_misses,
                    drawer_engine_batch=1,drawer_batch_fallback_images=self.drawer_batch_fallback_images,
                    engine_failures=[dict(model=k[0],imgsz=k[1],reason=v) for k,v in list(self.failures.items())],
                    blocked_paths=[dict(request=str(k[0]),cameras=list(k[1]),shape=list(k[2]),batch=k[3],reason=v) for k,v in list(self.blocked.items())],
                    paired_calls=len(self.pairs),paired_engine_mean_ms=sum(v[0] for v in self.pairs)/len(self.pairs) if self.pairs else None,
                    paired_stock_mean_ms=sum(v[1] for v in self.pairs)/len(self.pairs) if self.pairs else None)
