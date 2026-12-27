"""Recorded-video-only measurements; no change to production analytics."""
from collections import defaultdict
import math

class Metrics:
    def __init__(self,zones,direction):
        self.zones=zones;self.direction=direction;self.n=0;self.people=0;self.peak=0
        self.entries=0;self.exits=0;self.tracks={};self.sums=defaultdict(int);self.peaks=defaultdict(int)
    def observe(self,people,t):
        # people: tracker id and normalized bottom-center x,y
        self.n+=1;self.people+=len(people);self.peak=max(self.peak,len(people))
        for name,(x,y,r,b) in self.zones.items():
            count=sum(x<=px<=r and y<=py<=b for _,px,py in people)
            self.sums[name]+=count;self.peaks[name]=max(self.peaks[name],count)
        entrance=self.zones.get('entrance')
        if entrance:
            x,y,r,b=entrance
            for pid,px,py in people:
                horizontal=self.direction in ('right','left')
                # Only count crossings observed inside the marked doorway.
                if not (x<=px<=r and y<=py<=b):
                    self.tracks.pop(pid,None);continue
                v=(px-x)/(r-x) if horizontal else (py-y)/(b-y)
                if self.direction in ('left','up'):v=1-v
                side=-1 if v<.40 else 1 if v>.60 else 0
                previous=self.tracks.get(pid)
                if previous and t-previous[1]<=2 and side and previous[0]!=side:
                    if previous[0]==-1:self.entries+=1
                    else:self.exits+=1
                if side:self.tracks[pid]=(side,t)
            self.tracks={p:v for p,v in self.tracks.items() if t-v[1]<=2}
    def report(self):
        zones=[{'name':k,'average':round(self.sums[k]/max(1,self.n),2),'peak':self.peaks[k]} for k in self.zones if k!='entrance']
        return {'analytics':True,'entries':self.entries if 'entrance' in self.zones else None,'exits':self.exits if 'entrance' in self.zones else None,
                'net_flow':self.entries-self.exits if 'entrance' in self.zones else None,'avg_people':round(self.people/max(1,self.n),2),'peak_people':self.peak,
                'zones':zones,'busiest_zone':max(zones,key=lambda x:x['average'])['name'] if zones and any(z['average'] for z in zones) else None}
