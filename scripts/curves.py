"""Shape-preserving, synchronized camera and object keyframes, independent of frame rate."""
import math
from bisect import bisect_right

def check(ok,message):
    if not ok:raise ValueError(message)

def compile_keys(a,b,stop,spec):
    keys=stop.get('keys',{})
    check(isinstance(keys,dict),'keys must be an object')
    positive={'distance','focus'}|{x['channel'] for x in spec.get('bindings',[]) if x['property']=='scale'}
    unit={x['channel'] for x in spec.get('trails',[])}
    paths={}
    for name,knots in keys.items():
        check(name in a and name in b,'Unknown key channel '+name)
        check(name not in stop.get('windows',{}),'Choose windows or keys for '+name)
        check(isinstance(knots,list) and 0<len(knots)<=128,'Expected 1–128 intermediate keys')
        times=[0.];values=[a[name]]
        for pair in knots:
            check(isinstance(pair,(list,tuple)) and len(pair)==2 and
                  all(type(v) in (int,float) and math.isfinite(v) for v in pair),'Invalid time/value pair')
            t,v=pair
            check(times[-1]<t<1,'Use strictly increasing fractions between 0 and 1')
            check(name not in positive or v>0,'Nonpositive scale or focal distance')
            check(name not in unit or 0<=v<=1,'Trail progress outside [0,1]')
            check(name!='pitch' or -89.9<v<89.9,'Pitch out of bounds')
            check(name!='shift' or abs(v)<.48,'Shift out of bounds')
            check(name!='fov' or 4<v<145,'FOV out of bounds')
            check(name!='key' or v>=0,'Negative light power')
            times.append(t);values.append(v)
        times.append(1.);values.append(b[name])
        spans=[y-x for x,y in zip(times,times[1:])]
        diff=[(y-x)/dt for x,y,dt in zip(values,values[1:],spans)]
        slopes=[0.]
        for i in range(1,len(times)-1):
            left,right=diff[i-1:i+1]
            if left*right<=0:slopes.append(0.)
            else:
                p=2*spans[i]+spans[i-1];q=spans[i]+2*spans[i-1]
                slopes.append((p+q)/(p/left+q/right))
        slopes.append(0.)
        paths[name]=(times,values,slopes)
    return paths

def interpolate(path,u):
    times,values,slopes=path
    if u<=0:return values[0]
    if u>=1:return values[-1]
    i=bisect_right(times,u)-1
    dt=times[i+1]-times[i];x=(u-times[i])/dt
    if values[i]==values[i+1]:return values[i]
    w=x*x*(3-2*x)
    return (1-w)*values[i]+w*values[i+1]+dt*x*(1-x)*((1-x)*slopes[i]-x*slopes[i+1])

def verify_sampling(paths,n):
    for channel,(times,values,_) in paths.items():
        # Require at least one displayed frame per event interval.
        indices=[round(t*(n-1)) for t in times]
        check(len(set(indices))==len(indices),f'Unresolvable {channel} cue. Lengthen the move or raise fps.')
        if channel=='yaw':
            check(all(abs(y-x)<=180 for x,y in zip(values,values[1:])),'Unwrap the yaw path')

def motion_report(tracks):
    peaks=[]
    for tr in tracks:
        if tr['role']!='move':continue
        frames=tr['frames'];fps=tr['fps']
        def peak(key):
            values=[f[key] for f in frames]
            rates=[(math.dist(a,b) if isinstance(a,list) else abs(a-b))*fps for a,b in zip(values,values[1:])]
            return dict(rate=round(max(rates),5),frame=rates.index(max(rates))+1)
        channels={'eye','target','yaw','pitch','focus','fov'}|{b['channel'] for b in tr['bindings']}
        peaks.append(dict(id=tr['id'],peak_per_second={k:peak(k) for k in sorted(channels)}))
    return peaks
