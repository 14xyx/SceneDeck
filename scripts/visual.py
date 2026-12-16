"""Sample contrast behind text from the uncaptioned plate. Advisory, not a judgement of legibility."""
import argparse, json, math, subprocess, hashlib
from pathlib import Path
from functools import lru_cache

@lru_cache(maxsize=32768)
def luminance(rgb):
    vals=[v/255 for v in rgb]
    lin=[s/12.92 if s<=.04045 else ((s+.055)/1.055)**2.4 for s in vals]
    return sum(v*c for v,c in zip(lin,(.2126,.7152,.0722)))

def evaluate(rgb,width,height,region):
    x,y,w,h=region['xywh']
    if not (0<=x<x+w<=1.000001 and 0<=y<y+h<=1.000001):raise ValueError('Use normalized top-left rectangles')
    fg=bytes.fromhex(region['color'].lstrip('#'))
    if len(fg)!=3:raise ValueError('Use RRGGBB')
    ink=luminance(fg)
    ratios=[]
    for j in range(int(y*height),min(height,math.ceil((y+h)*height))):
        for i in range(int(x*width),min(width,math.ceil((x+w)*width))):
            p=3*(j*width+i)
            light=luminance(rgb[p:p+3])
            ratios.append((max(ink,light)+.05)/(min(ink,light)+.05))
    return sorted(ratios)[len(ratios)//10]

def inspect(file,regions):
    if not regions:raise ValueError('Supply text regions')
    video=file.suffix.lower() in ('.mp4','.mov','.m4v')
    vf=('fps=3,' if video else '')+'scale=160:90:flags=area'
    cmd=['ffmpeg','-v','error','-xerror','-nostdin','-i',str(file),'-vf',vf,
         '-pix_fmt','rgb24','-f','rawvideo','pipe:1']
    worst=[(float('inf'),-1) for r in regions]
    count=0
    with subprocess.Popen(cmd,stdout=subprocess.PIPE) as proc:
        while True:
            frame=proc.stdout.read(160*90*3)
            if not frame:break
            if len(frame)!=160*90*3:raise ValueError('Incomplete frame')
            for i,r in enumerate(regions):
                value=evaluate(frame,160,90,r)
                worst[i]=min(worst[i],(value,count))
            count+=1
    if proc.returncode or not count:raise ValueError('No usable frames')
    results=[dict(label=r['label'],worst_p10=round(score,2),seconds=round(t/3,2),
                  review=score<r.get('threshold',4.5)) for r,(score,t) in zip(regions,worst)]
    return dict(samples=count,results=results)

def media(files):
    clips=[];warnings=[]
    for path in files:
        data=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_streams','-of','json',str(path)]))['streams'][0]
        raw=subprocess.check_output(['ffmpeg','-nostdin','-v','error','-xerror','-i',str(path),'-an','-vf','scale=1:1,format=gray','-vsync','0','-f','rawvideo','pipe:1'])
        if not raw:raise ValueError('Empty video')
        if data.get('codec_name')!='h264' or data.get('pix_fmt')!='yuv420p':warnings.append(path.name+' check format')
        clips.append(dict(id=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),frames=len(raw)))
    return dict(clips=clips,review=warnings)

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('files',type=Path,nargs='+');cli.add_argument('--regions',type=Path)
    a=cli.parse_args()
    if a.regions:
        if len(a.files)!=1:cli.error('Check one background per region list')
        result=inspect(a.files[0],json.loads(a.regions.read_text(encoding='utf-8-sig')))
    else:result=media(a.files)
    print(json.dumps(result,ensure_ascii=False,indent=2))
