"""Experimental local TensorRT 10 inference, preserving original weights.

No automatic package installation or uploads. Engine caches are tied to GPU,
runtime, checkpoint and export parameters. Only trusted local engine files.
"""
from pathlib import Path
import copy, hashlib, json, os, time
import numpy as np

os.environ["YOLO_AUTOINSTALL"]="false"

def preflight():
    import torch
    if not torch.cuda.is_available():raise RuntimeError("CUDA not available")
    import onnx
    import tensorrt as trt
    import ultralytics
    if int(trt.__version__.split('.')[0])!=10:raise RuntimeError("This experiment requires TensorRT 10.x")
    logger=trt.Logger(trt.Logger.ERROR)
    builder=trt.Builder(logger)
    if builder is None:raise RuntimeError("TensorRT builder could not initialize")
    return dict(torch=torch.__version__,cuda=torch.version.cuda,tensorrt=trt.__version__,
        onnx=onnx.__version__,ultralytics=ultralytics.__version__,gpu=torch.cuda.get_device_name(0),
        capability=list(torch.cuda.get_device_capability(0)),gpu_memory_mib=round(torch.cuda.get_device_properties(0).total_memory/2**20))

def fingerprint(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()

def cache_directory(root,metadata):
    cache_id=hashlib.sha256(json.dumps(metadata,sort_keys=True).encode()).hexdigest()[:24]
    folder=Path(root)/cache_id
    folder.mkdir(parents=True,exist_ok=True)
    return folder

def engine_input_bounds(shape,kind,max_pixels=1000):
    shape=tuple(map(int,shape))
    if len(shape)!=4:raise ValueError("Expected NCHW tensor")
    if kind=="top":
        _,c,h,w=shape
        return (1,c,h,w),(300,c,h,w),(300,c,h,w),{0:"proposals"}
    if kind=="base":
        if shape[:2]!=(1,3) or min(shape[2:])<32 or max(shape[2:])>max_pixels:
            raise ValueError("Unsupported backbone input shape")
        return (1,3,32,32),shape,(1,3,max_pixels,max_pixels),{2:"height",3:"width"}
    raise ValueError(kind)

def register_optimization_profile(builder, config, name, lo, opt, hi):
    """TensorRT Python set_shape returns None on success, not a bool.
    Validate the profile object and check the returned profile index instead."""
    profile = builder.create_optimization_profile()
    if profile is None:
        raise RuntimeError("Could not create TensorRT optimization profile")
    profile.set_shape(name, lo, opt, hi)
    if not bool(profile):
        raise RuntimeError("Invalid TensorRT optimization profile")
    index = config.add_optimization_profile(profile)
    if index < 0:
        raise RuntimeError("Cannot add optimization profile")
    return profile

def make_trt_block(torch,source,fallback,kind,cache_root,checkpoint_hash,environment,fp16,max_pixels=1000):
    """Lazy one-time dynamic engine. If compilation/execution fails, use the
    already validated PyTorch Native Fast module. Does not label fallback TRT."""
    import tensorrt as trt
    class Block(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.fallback=fallback
            # Keep original as nonregistered reference for export, not an additional copy.
            object.__setattr__(self,"source_module",source)
            self.runtime=self.engine=self.context=self.logger=None
            self.failed=None;self.calls=0;self.engine_calls=0;self.fallback_calls=0
            self.ready=False;self.build_seconds=0.;self.cache_hit=False;self.execution_ms_total=0.
        def status(self):
            return dict(kind=kind,active=self.ready and self.failed is None,engine_calls=self.engine_calls,
                        fallback_calls=self.fallback_calls,reason=self.failed,build_seconds=self.build_seconds,cache_hit=self.cache_hit,
                        engine_execution_mean_ms=self.execution_ms_total/self.engine_calls if self.engine_calls else None)
        def build(self,x):
            shape=tuple(x.shape)
            lo,opt,hi,axes=engine_input_bounds(shape,kind,max_pixels)
            # Shape opt is first real frame for backbone; top optimizes the fixed 300-proposal head.
            meta=dict(version=1,environment=environment,kind=kind,precision="fp16" if fp16 else "fp32",
                      checkpoint=checkpoint_hash,minimum=lo,maximum=hi,channels=shape[1:])
            # Reuse the dynamic backbone across all source sizes. Its opt shape can differ.
            if kind=="base":meta["channels"]=shape[1]
            folder=cache_directory(cache_root,meta)
            engine_file=folder/"model.engine";onnx_file=folder/"model.onnx"
            self.logger=trt.Logger(trt.Logger.WARNING)
            self.runtime=trt.Runtime(self.logger)
            t=time.perf_counter()
            if engine_file.is_file():
                self.engine=self.runtime.deserialize_cuda_engine(engine_file.read_bytes())
                self.cache_hit=self.engine is not None
            if self.engine is None:
                # Export exactly the same weights, selecting precision only for the conv block.
                print("Building TensorRT",kind,lo,opt,hi,"(first time only)",flush=True)
                dtype=torch.float16 if fp16 else torch.float32
                with torch.inference_mode(False),torch.no_grad():
                    export=copy.deepcopy(self.source_module).eval().to(dtype=dtype)
                    dummy=torch.zeros(opt,device=x.device,dtype=dtype)
                    torch.onnx.export(export,dummy,str(onnx_file),input_names=["x"],output_names=["y"],
                          dynamic_axes={"x":axes,"y":{0:"proposals"} if kind=="top" else {2:"feature_height",3:"feature_width"}},opset_version=17,dynamo=False)
                    del export,dummy
                torch.cuda.empty_cache()
                builder=trt.Builder(self.logger)
                network=builder.create_network(1<<int(trt.NetworkDefinitionCreationFlag.EXPLICIT_BATCH))
                parser=trt.OnnxParser(network,self.logger)
                if not parser.parse(onnx_file.read_bytes()):
                    raise RuntimeError("ONNX parser: "+"; ".join(str(parser.get_error(i)) for i in range(parser.num_errors)))
                config=builder.create_builder_config()
                config.set_memory_pool_limit(trt.MemoryPoolType.WORKSPACE,512*1024*1024)
                config.builder_optimization_level=2
                if fp16:config.set_flag(trt.BuilderFlag.FP16)
                else:
                    config.clear_flag(trt.BuilderFlag.FP16)
                    config.clear_flag(trt.BuilderFlag.TF32)
                profile=register_optimization_profile(builder,config,"x",lo,opt,hi)
                blob=builder.build_serialized_network(network,config)
                if blob is None:raise RuntimeError("TensorRT engine build failed")
                self.engine=self.runtime.deserialize_cuda_engine(blob)
                if self.engine is None:raise RuntimeError("TensorRT engine load failed")
                tmp=engine_file.with_suffix(".tmp");tmp.write_bytes(bytes(blob));tmp.replace(engine_file)
                (folder/"metadata.json").write_text(json.dumps(meta,indent=2),encoding="utf-8")
                del blob,parser,network,config,builder,profile
            self.context=self.engine.create_execution_context()
            if self.context is None:raise RuntimeError("TensorRT context allocation failed")
            self.ready=True;self.build_seconds=time.perf_counter()-t
        def execute(self,x):
            if not self.ready:
                started=time.perf_counter()
                try:self.build(x)
                finally:self.build_seconds=time.perf_counter()-started
            started=time.perf_counter()
            shape=tuple(map(int,x.shape))
            if not self.context.set_input_shape("x",shape):raise RuntimeError("Engine input outside supported profile")
            dims=tuple(self.context.get_tensor_shape("y"))
            if not dims or min(dims)<1:raise RuntimeError("Unresolved TensorRT output shape")
            types={trt.float16:torch.float16,trt.float32:torch.float32}
            a=x.to(dtype=types[self.engine.get_tensor_dtype("x")]).contiguous()
            b=torch.empty(dims,device=x.device,dtype=types[self.engine.get_tensor_dtype("y")])
            if not self.context.set_tensor_address("x",int(a.data_ptr())) or not self.context.set_tensor_address("y",int(b.data_ptr())):raise RuntimeError("TensorRT binding failed")
            stream=torch.cuda.current_stream(x.device)
            if not self.context.execute_async_v3(stream_handle=stream.cuda_stream):raise RuntimeError("TensorRT execution failed")
            out=b.float().contiguous()
            # Separate warmed execution from compilation time.
            stream.synchronize()
            self.execution_ms_total+=(time.perf_counter()-started)*1000
            return out
        def forward(self,x):
            self.calls+=1
            if self.failed is None:
                try:
                    r=self.execute(x);self.engine_calls+=1;return r
                except Exception as exc:
                    self.failed=type(exc).__name__+": "+str(exc)
                    self.ready=False;self.context=self.engine=self.runtime=None
                    print("TensorRT",kind,"fallback to Native Fast:",self.failed,flush=True)
            self.fallback_calls+=1
            return self.fallback(x)
    return Block().eval()

def _array(x):
    if x is None:return None
    if hasattr(x,"detach"):x=x.detach().cpu().numpy()
    return np.asarray(x)

def compare_yolo(reference,candidate):
    """Preserve result order/classes and test coordinates, confidences/keypoints.
    Audit returns reference result; untested samples are not guaranteed equivalent."""
    a,b=reference.boxes,candidate.boxes
    if (a is None)!=(b is None):return False,"missing boxes"
    if a is None:return True,""
    ab,bb=_array(a.xyxy),_array(b.xyxy)
    if ab.shape!=bb.shape or not np.isfinite(ab).all() or not np.isfinite(bb).all():return False,"box count/shape"
    if not np.array_equal(_array(a.cls),_array(b.cls)):return False,"box classes/order"
    ac,bc=_array(a.conf),_array(b.conf)
    if not np.isfinite(ac).all() or not np.isfinite(bc).all():return False,"nonfinite confidence"
    if ac.size and np.max(np.abs(ac-bc))>.05:return False,"box confidence"
    if ab.size:
        overlap=np.maximum(0,np.minimum(ab[:,2:],bb[:,2:])-np.maximum(ab[:,:2],bb[:,:2]))
        inter=np.prod(overlap,axis=1)
        areas=np.prod(np.maximum(0,ab[:,2:]-ab[:,:2]),axis=1)+np.prod(np.maximum(0,bb[:,2:]-bb[:,:2]),axis=1)-inter
        if np.any(areas<=0) or np.any(inter/np.maximum(areas,1e-9)<.90):return False,"box IoU"
    ak,bk=reference.keypoints,candidate.keypoints
    if (ak is None)!=(bk is None):return False,"missing keypoints"
    if ak is not None:
        x,y=_array(ak.xyn),_array(bk.xyn)
        if x.shape!=y.shape or not np.isfinite(x).all() or not np.isfinite(y).all():return False,"keypoint shape"
        if x.size and np.max(np.abs(x-y))>.005:return False,"keypoint position"
        x,y=_array(ak.conf),_array(bk.conf)
        if (x is None)!=(y is None):return False,"keypoint confidence missing"
        if x is not None and (x.shape!=y.shape or not np.isfinite(x).all() or not np.isfinite(y).all() or (x.size and np.max(np.abs(x-y))>.05)):return False,"keypoint confidence"
    return True,""
