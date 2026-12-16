"""Encode rendered tracks. Verify the actual compressed clips, not only camera poses."""
import argparse,json,re,subprocess,math,hashlib
from fractions import Fraction
from pathlib import Path

def require(value,message):
    if not value:raise ValueError(message)

def call(*args):
    return subprocess.run([str(x) for x in args],stdout=subprocess.PIPE,check=True).stdout

def ff(*args):
    return call('ffmpeg','-nostdin','-v','error','-xerror','-n',*args)

def diff(a,b):
    return round(sum(abs(x-y) for x,y in zip(a,b))/len(a),3)

def encode(track,root,folder,video):
    files=folder/track['id']
    expected=len(track['frames'])
    require(all((files/f'{j:04d}.png').is_file() for j in range(expected)),f'Incomplete frames for {files}')
    ff('-framerate',track['fps'],'-i',files/'%04d.png','-frames:v',expected,
       '-an','-c:v','libx264','-pix_fmt','yuv420p','-crf',16,'-movflags','+faststart',video)

def inspect(tr,video):
    probe=json.loads(call('ffprobe','-v','error','-show_streams','-select_streams','v:0','-of','json',video))['streams'][0]
    require(probe['codec_name']=='h264' and probe['pix_fmt']=='yuv420p','Use H.264 yuv420p')
    require(abs(float(Fraction(probe['avg_frame_rate']))-tr['fps'])<.01,'Unexpected fps in '+str(video))
    frames=tr['frames']
    require(abs(float(probe['duration'])-len(frames)/tr['fps'])<.06,'Unexpected duration in '+str(video))
    buf=ff('-i',video,'-an','-vf','scale=96:54:flags=area,format=gray','-vsync','0','-f','rawvideo','pipe:1')
    size=96*54
    require(len(buf)==size*len(frames),'Decoded frame count does not match track '+tr['id'])
    first=buf[:size];last=buf[-size:]
    steps=[diff(buf[i-size:i],buf[i:i+size]) for i in range(size,len(buf),size)]
    span=max(diff(first,buf[i:i+size]) for i in range(0,len(buf),size))
    return first,last,buf,dict(id=tr['id'],sha256=hashlib.sha256(video.read_bytes()).hexdigest(),frames=len(frames),resolution=[probe['width'],probe['height']],
                           visible_change=span,peak_step=max(steps),loop_gap=diff(first,last) if tr['role']=='hold' else None)

def run(root,folder,limit):
    tracks=json.loads((root/'tracks.json').read_text(encoding='utf8'))
    jobs={k['slide']:k for k in json.loads((root/'plan.json').read_text(encoding='utf8'))['slides']}
    prev=None;shape=None;report=[];warnings=[];previous_loop=None
    require(len(tracks)>=3 and len(tracks)%2==1,'Expect alternating holds and moves')
    for j,tr in enumerate(tracks):
        key=tr['id'];require(re.fullmatch('[A-Za-z0-9_-]+',key),'Invalid clip ID')
        require(tr['role']==('move' if j%2 else 'hold'),'Expected a hold then alternating segments')
        require(tr['slide']==tracks[0]['slide']+j,'Tracks must be consecutive')
        job=jobs[tr['slide']];item=job['assets'][0];hold=tr['role']=='hold'
        require(bool(item['loop'])==hold and item['autoplay'] and item['file']==key+'.mp4','Wrong playback target')
        video=root/item['file'];poster=video.with_suffix('.png')
        if folder:encode(tr,root,folder,video)
        if not poster.exists():ff('-i',video,'-frames:v',1,poster)
        first,last,buf,r=inspect(tr,video)
        thumbnail=ff('-i',poster,'-vf','scale=96:54:flags=area,format=gray','-frames:v',1,'-f','rawvideo','pipe:1')
        r['poster_gap']=diff(thumbnail,first)
        if shape:require(shape==r['resolution'],'Resolution changed in '+key)
        shape=r['resolution']
        if hold:
            require('advance_ms' not in job,'Stop cannot auto-advance')
            if r['loop_gap']>limit:warnings.append(key+' loop seam')
        else:
            delta=job['advance_ms']-1000*r['frames']/tr['fps']
            require(-1<=delta<=1001,'Advance time does not match movie')
        if not hold:
            size=len(first)
            differences=[diff(previous_loop[i:i+size],first) for i in range(0,len(previous_loop),size)]
            r['max_click_gap']=max(differences)
            r['worst_click_frame']=differences.index(max(differences))
            if r['max_click_gap']>limit:warnings.append(key+' abrupt on mid-loop click. Reduce ambient movement on preceding stop')
        else:previous_loop=buf
        if prev is not None:
            r['cut_gap']=diff(prev,first)
            if r['cut_gap']>limit:warnings.append(key+' scene boundary')
        if r['poster_gap']>limit:warnings.append(key+' poster')
        if r['visible_change']<.05:warnings.append(key+' may be frozen')
        if r['peak_step']>35:warnings.append(key+' abrupt luminance change')
        report.append(r);prev=last
    print(json.dumps(dict(clips=report,review=warnings),indent=2))
    return int(bool(warnings))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('--encode',type=Path,help='New outputs only. Path to Blender sequence folders')
    p.add_argument('--limit',type=float,default=6.,help='Mean luma difference in 8-bit levels')
    a=p.parse_args()
    if not math.isfinite(a.limit) or a.limit<0:p.error('Invalid limit')
    raise SystemExit(run(a.root,a.encode,a.limit))
