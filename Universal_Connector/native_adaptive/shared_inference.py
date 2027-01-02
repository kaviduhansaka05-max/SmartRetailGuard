"""Experimental same-frame substitutions with conservative sampled parity."""
class SharedInferenceAudit:
    def __init__(self):
        self.reset()
    def reset(self):
        self.counts={};self.blocked={};self.checks=0;self.passes=0;self.reused=0
    def requires_reference(self,key):
        n=self.counts.get(key,0)+1
        return key in self.blocked or n<=3 or n%60==0
    def choose(self,key,candidate,reference,compare):
        n=self.counts.get(key,0)+1
        self.counts[key]=n
        if key in self.blocked:
            return reference(),False
        if n<=3 or n%60==0:
            original=reference();self.checks+=1
            try:
                verdicts=[compare(a,b) for a,b in zip(original,candidate)]
                why=next((reason or "output mismatch" for ok,reason in verdicts if not ok),None)
            except Exception as exc:
                why=str(exc)
            if why is not None:
                self.blocked[key]=why
            else:self.passes+=1
            return original,False
        self.reused+=1
        return candidate,True
    def status(self):
        return dict(paired_checks=self.checks,paired_passes=self.passes,reused_frames=self.reused,
                    saved_calls=self.reused*2,blocked_paths=[dict(camera=k[0],shape=list(k[1]),reason=v) for k,v in self.blocked.items()])
