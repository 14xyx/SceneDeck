"""Build a dimensioned model or accept GLB, verify framing, then render and assemble offline."""
import argparse, json, shutil, subprocess, sys
from pathlib import Path
from PIL import Image
from solid import build
from framing import inspect as framing
from timeline import compile_take
from curves import motion_report

HERE=Path(__file__).resolve().parent
def save(path,content):
    with path.open('x',encoding='utf8') as f:json.dump(content,f,ensure_ascii=False,indent=2)
def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))

def main():
    p=argparse.ArgumentParser()
    for key in ('model','take','captions','out'):p.add_argument(key,type=Path)
    p.add_argument('--width',type=int,default=640)
    p.add_argument('--samples',type=int,default=8)
    p.add_argument('--denoise',action='store_true')
    p.add_argument('--watch',action='append',default=[])
    p.add_argument('--full',action='store_true',help='Render the complete timeline and build the presentation')
    p.add_argument('--proof',action='store_true',help='Export slide PNGs after a full build')
    a=p.parse_args()
    if a.out.exists():p.error('Choose a new output directory')
    if not (64<=a.width<=4096 and a.width%32==0 and 1<=a.samples<=4096):p.error('Check width and samples')
    if a.proof and not a.full:p.error('--proof requires --full')
    for program in ['blender']+(['ffmpeg','ffprobe'] if a.full else [])+(['soffice','pdftoppm'] if a.proof else []):
        if not shutil.which(program):p.error('Missing local tool: '+program)
    spec=read(a.take)
    tracks,plan=compile_take(spec)
    if tracks[0]['slide']!=1 or len(tracks)!=len(plan['slides']):p.error('Use a single consecutive take starting at 1')
    captions=read(a.captions)
    if set(captions['stops'])!={s['id'] for s in spec['stops']}:p.error('Check caption stop IDs')
    for job,t in zip(plan['slides'],tracks):
        if t['role']=='hold':
            actions=captions['stops'][t['stop']].get('actions',{})
            if set(actions)!={link['shape'] for link in job['links']}:p.error('Missing caption for a button')
    work=a.out.resolve();work.mkdir(parents=True)
    model=work/'model.glb'
    if a.model.suffix.lower()=='.glb':shutil.copyfile(a.model,model)
    else:
        data,stats=build(read(a.model))
        model.write_bytes(data);save(work/'model.json',stats)
    reel=work/'reel';reel.mkdir()
    save(reel/'tracks.json',tracks);save(reel/'plan.json',plan)
    save(work/'motion.json',motion_report(tracks))
    def launch(command,log):
        print('Running',log,flush=True)
        with (work/log).open('x',encoding='utf8') as stream:
            res=subprocess.run([str(v) for v in command],stdout=stream,stderr=subprocess.STDOUT)
        if res.returncode:
            raise SystemExit('Inspect '+str(work/log)+'\n'+(work/log).read_text(errors='replace')[-1000:])
    def render(folder,*options):
        launch(['blender','-b','--factory-startup','--disable-autoexec','--python-exit-code','1','-P',HERE/'render.py',
                '--',model,work/folder,'--tracks',reel/'tracks.json','--size',a.width,'--samples',a.samples,
                *(['--denoise'] if a.denoise else []),*options],folder+'.log')
    if a.watch:
        render('bounds','--bounds-only',*[k for name in a.watch for k in ('--watch',name)])
        report=framing(spec,read(work/'bounds'/'bounds.json'),.04)
        save(work/'framing.json',report)
        if report['violations']:
            save(work/'wider.json',spec)
            raise SystemExit('Check projected bounds. Inspect framing.json and re-test wider.json before using it.')
    frames=work/'frames'
    render('frames',*([] if a.full else ['--proof']))
    sheet=Image.new('RGB',(960,len(tracks)*180))
    for row,tr in enumerate(tracks):
        n=len(tr['frames'])
        for col,i in enumerate([0,n//2,n-1]):
            file=frames/tr['id']/f'{i:04}.png'
            with Image.open(file) as im:
                if max(b for _,b in im.convert('RGB').getextrema())<=2:
                    raise SystemExit('Nearly black frame. Inspect '+str(file))
                sheet.paste(im.convert('RGB').resize((320,180),Image.Resampling.LANCZOS),(320*col,180*row))
    sheet.save(work/'proof.png')
    print('Review',work/'proof.png',flush=True)
    if not a.full:return
    launch([sys.executable,HERE/'reel.py',reel,'--encode',frames],'quality.json')
    launch([sys.executable,HERE/'stage.py',reel,a.captions,work/'delivery',*(['--proof'] if a.proof else [])],'build.json')
    launch([sys.executable,HERE/'review.py',work/'delivery/result.pptx',work/'delivery/delivery.json',
            '--base',work/'delivery/base.pptx'],'audit.json')
    print('Check the presentation in desktop PowerPoint:',work/'delivery/result.pptx')
if __name__=='__main__':main()
