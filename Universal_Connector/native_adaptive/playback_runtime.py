"""Bound CPU decoder pools and render overlays without changing sampled frames."""
import os

def decoder_threads():
    try:
        return max(0,min(16,int(os.environ.get("SRG_DECODER_THREADS","2"))))
    except ValueError:
        return 2

def configure_cv(cv):
    if hasattr(cv,"setNumThreads"):
        try:
            threads=int(os.environ.get("SRG_CV_THREADS","1"))
            if threads>=0:cv.setNumThreads(threads)
        except Exception:
            pass

def open_capture(cv,path):
    # Only an explicitly supported FFmpeg open-only option is used.
    # Unsupported versions/codecs fall through to the original automatic reader.
    threads=decoder_threads()
    if threads and hasattr(cv,"CAP_PROP_N_THREADS") and hasattr(cv,"CAP_FFMPEG"):
        cap=None
        try:
            cap=cv.VideoCapture(path,cv.CAP_FFMPEG,[cv.CAP_PROP_N_THREADS,threads])
            if cap.isOpened():
                return cap
        except Exception:
            pass
        if cap is not None:
            cap.release()
    return cv.VideoCapture(path)

def overlay_changes(cv,base,marked,core):
    # Equivalent to core[np.any(marked != base,axis=2)] = marked[...]
    # for the uint8 BGR frames produced by VideoCapture.
    diff=cv.absdiff(marked,base)
    changed=cv.bitwise_not(cv.inRange(diff,(0,0,0),(0,0,0)))
    cv.copyTo(marked,changed,core)
    return core
