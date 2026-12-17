"""Compile a presenter-paced continuous take into camera tracks and deck jobs."""
import argparse, json, math, re
from pathlib import Path
from strokes import validate_paths
from curves import compile_keys,interpolate,verify_sampling,motion_report
from director import choose, controls, pose_between

def require(ok,message):
    if not ok:
        raise ValueError(message)

def finite(x):
    return type(x) in (int,float) and math.isfinite(x)

def pose(k):
    t=k['target']
    require(len(t)==3 and all(map(finite,t)), 'target must contain three numbers')
    p=dict(distance=k['distance'],yaw=k['yaw'],pitch=k['pitch'],fov=k.get('fov',38),
           shift=k.get('shift',0),focus=k.get('focus',k['distance']),x=t[0],y=t[1],z=t[2])
    for name,value in k.get('channels',{}).items():
        require(name not in p and name not in ('phase','time','frame','eye','target','sweep','exposure','ambient_motion') and re.fullmatch('[a-z][a-z0-9_]*',name), 'Bad channel '+name)
        p[name]=value
    require(all(map(finite,p.values())) and p['distance']>0 and p['focus']>0 and 4<p['fov']<145
            and -89.9<p['pitch']<89.9 and abs(p['shift'])<0.48, 'Check camera range')
    require(p.get('key',1)>=0,'Light energy must be non-negative')
    return p

def sample(a,b,u,phase,style,gain,windows,paths=None):
    p=pose_between(a,b,u,phase,style,gain,windows)
    for name,path in (paths or {}).items():
        p[name]=interpolate(path,u)
    if paths and 'distance' in paths and 'focus' not in paths and a['distance']==a['focus'] and b['distance']==b['focus']:
        p['focus']=p['distance']
    az,el=math.radians(p['yaw']),math.radians(p['pitch'])
    target=[p.pop(c) for c in 'xyz']
    ray=[math.cos(el)*math.sin(az), math.sin(el), math.cos(el)*math.cos(az)]
    p.update(eye=[v+p['distance']*s for v,s in zip(target,ray)],target=target,phase=phase)
    return p

def compile_take(spec):
    look=spec.get('look',{})
    if look:
        from cinema import treatment
        require(set(look)<={'rig','ambient','ground','fstop'},'Unknown look field')
        treatment(look,{'pace':'standard','motion':'standard'})
    fps=spec.get('fps',24)
    require(type(fps)==int and 12<=fps<=60,'fps must be an integer from 12 to 60')
    stops=spec['stops']
    require(2<=len(stops)<=50,'Use 2–50 stops per sequence')
    require(not stops[0].get('keys'),'The first stop has no incoming move')
    cameras=[pose(k) for k in stops]
    require(all(c.keys()==cameras[0].keys() for c in cameras),'Channel names must match across poses')
    require(len(set(k['id'] for k in stops))==len(stops),'Duplicate stop name')
    tracks=[];jobs=[]
    bindings=controls(spec,stops)
    trails=validate_paths(spec,stops)
    gain=spec.get('intensity',1)
    require(finite(gain) and 0<=gain<=1,'intensity must be in [0,1]')
    require(type(spec.get('guard_ms',80))==int and 0<=spec.get('guard_ms',80)<=1000, 'Invalid guard_ms')
    start=spec.get('start',1)
    require(type(start)==int and start>0,'Invalid first slide')
    total=spec.get('total_slides')
    if 'total_slides' in spec:
        require(type(total)==int and total>=start+2*len(stops)-2,'total_slides must cover the whole sequence')
    for idx,k in enumerate(stops):
        require(re.fullmatch('[A-Za-z0-9_-]+',k['id']),'Use a simple stop name')
        for role in (['move','hold'] if idx else ['hold']):
            ismove=role=='move'
            sec=k.get(role,3 if ismove else 4)
            require(finite(sec) and 0.5<=sec<=30,'Durations must be 0.5–30 seconds')
            n=round(sec*fps)
            a,b=cameras[idx-1 if ismove else idx],cameras[idx]
            paths=compile_keys(a,b,k,spec) if ismove else {}
            if ismove:
                verify_sampling(paths,n)
                require(a!=b or any(any(v!=values[0] for v in values) for _,values,_ in paths.values()),'Redundant move')
                require('yaw' in paths or abs(a['yaw']-b['yaw'])<=180,'Split a long orbit into shorter arcs or unwrap yaw')
            style=choose(spec,k,role,a,b)
            attenuate=k.get('camera_gain',1) if ismove else 1
            require(finite(attenuate) and 0<=attenuate<=1,'camera_gain must be in [0,1]')
            frames=[sample(a,b,j/(n-1) if ismove else 0,j/(n-1) if ismove else j/n,
                           style,gain*attenuate,k.get('windows',{}) if ismove else {},paths) for j in range(n)]
            # Keep ambient amplitude consistent at both ends of each bridge.
            for f in frames:f['ambient_motion']=gain*look.get('ambient',1)
            slide=start+len(jobs)
            stem=f"{slide:02d}_{role}_{k['id']}"
            cues=sorted({round(t*(n-1)) for times,_,_ in paths.values() for t in times[1:-1]})
            tracks.append(dict(slide=slide,cue_frames=cues,id=stem,role=role,style=style,stop=k['id'],fps=fps,look=look,bindings=bindings,trails=trails,frames=frames))
            job={'slide':slide,'assets':[{'shape':spec.get('poster','Scene'),'file':stem+'.mp4','loop':not ismove,'autoplay':True}]}
            if ismove:
                job['advance_ms']=round(n*1000/fps)+spec.get('guard_ms',80)
            else:
                job['hold']=True
                job['links']=k.get('links',[])
                for nav in job['links']:
                    dest=nav.get('to') if isinstance(nav,dict) else None
                    require(type(dest)==int and dest>=1 and (total is None or dest<=total) and dest!=slide,
                            f'Slide {slide} needs a different, valid absolute destination slide number')
            jobs.append(job)
    plan=dict(offline=True,slides=jobs)
    occupied={j['slide'] for j in jobs}
    def valid(i):return type(i)==int and i>=1 and (total is None or i<=total)
    for job in spec.get('extra_slides',[]):
        slide=job['slide']
        require(valid(slide) and slide not in occupied,'Invalid or duplicate extra page')
        for nav in job.get('links',[]):
            require(valid(nav.get('to')) and nav['to']!=slide,'Bad extra page destination')
        occupied.add(slide);jobs.append(job)
    jobs.sort(key=lambda item:item['slide'])
    if 'navigation' in spec:
        nav=spec['navigation']
        require(all(valid(i) for i in [nav.get('home',1),*nav.get('visit',[]),*nav.get('return',[])]),'Invalid navigation page')
        plan['navigation']=nav
    return tracks,plan

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('spec',type=Path)
    p.add_argument('out',type=Path)
    a=p.parse_args()
    tracks,plan=compile_take(json.loads(a.spec.read_text(encoding='utf-8-sig')))
    a.out.mkdir(parents=True,exist_ok=False)
    for name,value in [('tracks',tracks),('plan',plan),('motion',motion_report(tracks))]:
        (a.out/(name+'.json')).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf8')
    for track in tracks:
        print(track['id'],len(track['frames']),track['fps'],'fps')
