"""Shot decisions and glTF node controls. Y up. No renderer imports required."""
import math

def check(ok,msg):
    if not ok: raise ValueError(msg)

def choose(spec,stop,role,a,b):
    mode=stop.get(role+'_style',stop.get('style',spec.get('style','E')))
    check(mode in ('A','B','C','E'),'Expected A, B, C or E')
    if mode!='E':return mode
    kind=stop.get('subject','environment')
    if role=='move':
        if kind in ('detail','material','process'):return 'A'
        if kind=='route' or abs(b['yaw']-a['yaw'])>=24 or any(a[x]!=b[x] for x in 'xyz'):return 'C'
    return 'A' if kind in ('detail','material','process','object') else 'B'

def ease(u):
    return u*u*u*(10+u*(-15+6*u))

def pose_between(a,b,u,phase,mode,gain,windows):
    # Speed bias and finite detour. Each contribution vanishes at both cuts.
    bias,arc,lift,dolly,lens,light,sweep={
       'A':(0.10,4,1,-.085,-1.3,.11,1.12),
       'B':(-.12,-2,1.8,.036,1.6,.025,.35),
       'C':(.34,-9,-3.5,-.045,3.2,.055,.62)
    }[mode]
    e=ease(u+gain*bias*u*(1-u))
    w=gain*64*(u*(1-u))**3
    p={key:(a[key] if u==0 else b[key] if u==1 else a[key]+e*(b[key]-a[key])) for key in a}
    for name,(lo,hi) in windows.items():
        r=min(1.,max(0.,(u-lo)/(hi-lo)))
        p[name]=a[name]+ease(r)*(b[name]-a[name]) if 0<r<1 else (a if r==0 else b)[name]
    p['yaw']+=arc*w
    p['pitch']+=lift*w
    p['distance']*=1+dolly*w
    p['focus']*=1+dolly*w
    p['fov']+=lens*w
    check(abs(p['pitch'])<89.95 and 4<p['fov']<145,'Reduce intensity or move away from pole/FOV boundary')
    p['exposure']=1+w*light
    p['sweep']=sweep*gain*math.sin(2*math.pi*phase)*(0.10+w) if phase not in (0,1) else 0.
    p['ambient_motion']=gain
    return p

def controls(spec,stops):
    bindings=spec.get('bindings',[])
    check(isinstance(bindings,list),'bindings should be a list')
    names=set(stops[0].get('channels',{}))
    used=set()
    for binding in bindings:
        channel,node,prop,axis=(binding.get(k) for k in ('channel','node','property','axis'))
        check(channel in names and isinstance(node,str) and node.strip(),'Check node and channel')
        check(prop in ('rotate','move','scale') and axis in ('x','y','z'),'Use rotate/move/scale and axis x/y/z')
        key=(node,prop,axis)
        check(key not in used,'Duplicate transform binding')
        used.add(key)
        if prop=='scale':check(all(k['channels'][channel]>0 for k in stops),'Scale must stay positive')
    for k in stops:
        for name,pair in k.get('windows',{}).items():
            check(name in names and len(pair)==2 and all(type(x) in (float,int) for x in pair)
                  and 0<=pair[0]<pair[1]<=1,'Bad animation window')
    return bindings
