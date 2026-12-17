"""Generate an optional wider take for full-object shots from Blender projection bounds."""
import json,math,argparse
from pathlib import Path

def inspect(spec,rows,margin):
    if not 0<=margin<.4 or not rows:raise ValueError('Check margin and camera samples')
    factor=1.;overs=[]
    for row in rows:
        if row['depth']<=0:raise ValueError('Camera crosses the named mesh. Reposition it before widening.')
        x,y=row['center']
        if min(x,1-x,y,1-y)<=margin:raise ValueError('Reduce shift or margin first')
        l,b,r,t=row['box']
        ratio=max((x-l)/(x-margin),(y-b)/(y-margin),(r-x)/(1-x-margin),(t-y)/(1-y-margin))
        if ratio>1.0001:
            overs.append([row['clip'],row['frame'],row['node']]);factor=max(factor,ratio)
    if overs:
        # One common pullback keeps endpoints and matching focus distances continuous.
        previous=0
        for k in spec['stops']:
            d=k['distance'];offset=d*(factor*1.06-1)
            k['distance']=d+offset
            k['focus']=k.get('focus',d)+offset
            for tval in k.get('keys',{}).get('distance',[]):
                tval[1]*=factor*1.06
            for tval in k.get('keys',{}).get('focus',[]):
                tval[1]+=previous+(offset-previous)*tval[0]
            previous=offset
    return dict(samples=len(rows),violations=len(overs),first=overs[:8],scale=factor)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('spec',type=Path);p.add_argument('bounds',type=Path)
    p.add_argument('--margin',type=float,default=.04)
    p.add_argument('--propose',type=Path)
    a=p.parse_args()
    read=lambda f:json.loads(f.read_text(encoding='utf-8-sig'))
    spec=read(a.spec)
    report=inspect(spec,read(a.bounds),a.margin)
    print(json.dumps(report,indent=2))
    if report['violations'] and a.propose:
        with a.propose.open('x',encoding='utf8') as stream:json.dump(spec,stream,ensure_ascii=False,indent=2)
    raise SystemExit(int(bool(report['violations'])))
