"""Measure pitch, grade and ground clearance from ground-truth sampled animation data."""
import csv,json,argparse,math
from collections import defaultdict
p=argparse.ArgumentParser()
p.add_argument('csv')
p.add_argument('--grade',type=float,required=True,help='Maximum absolute grade, percent')
p.add_argument('--gap',type=float,required=True,help='Maximum absolute wheel/contact gap, scene units')
p.add_argument('--pitch-step',type=float,required=True,help='Maximum pitch change per sample, degrees')
a=p.parse_args()
if not all(math.isfinite(v) and v>=0 for v in (a.grade,a.gap,a.pitch_step)):
    p.error("Limits must be finite and nonnegative")
counts=defaultdict(int)
last={};stats=defaultdict(lambda:[0,0,0]);violations=[];n=0
with open(a.csv,encoding='utf-8-sig',newline='') as f:
    for row in csv.DictReader(f):
        n+=1
        t,x,y,z,pitch,gap=[float(row[k]) for k in ['time','x','y','z','pitch','gap']]
        assert_all=all(math.isfinite(v) for v in [t,x,y,z,pitch,gap])
        name=row['id']
        if not assert_all or not name:raise ValueError('Invalid sample')
        grade=step=0
        counts[name]+=1
        if name in last:
            T,X,Y,Z,P=last[name]
            if t<=T:raise ValueError('Non-monotonic time')
            grade=100*abs(y-Y)/max(1e-9,math.hypot(x-X,z-Z))
            step=abs((pitch-P+180)%360-180)
        last[name]=t,x,y,z,pitch
        metrics=[grade,abs(gap),step]
        stats[name]=list(map(max,metrics,stats[name]))
        if any(v>l+1e-7 for v,l in zip(metrics,(a.grade,a.gap,a.pitch_step))):
            violations.append(dict(id=name,time=t,values=metrics))
if not n or min(counts.values())<2:raise ValueError('Need at least two samples per id')
print(json.dumps(dict(samples=n,metrics=['grade_pct','gap','pitch_delta_deg'],peaks=stats,failures=len(violations),examples=violations[:10]),indent=2))
raise SystemExit(int(bool(violations)))
