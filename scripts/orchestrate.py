"""Plan and rebuild selected regions of an existing PPTX. All processing stays local."""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from io import BytesIO
from pathlib import Path

from PIL import Image
from deck import check, read, pages, xml, dump, rp, glb, validate
from workbench import load, write, local, patch, build
from intent import start, CREATIVE, MODES
from plan import decide, director
from story import from_source
from rebuild import place
from compose import expand, adjacent
from reel import ff, call, encode
from qualitygate import motion, fps, inspect
from refit import refit_text, refit_scene, undo_risky_edits, strictly_better

HERE=Path(__file__).resolve().parent

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def init(source,root,request='',mode=None):
    info=start(source,root,request,mode)
    write(root/'scenes.json',dict(source_sha256=digest(source),mode=info['mode'],
                                slides=[dict(slide=i) for i in info['focus']]))
    if info['mode'] in CREATIVE:
        info['next']='Group pages and set focus or no_focus_reason in direction.json. Run plan. Add selected actions to scenes.json slides, then build.'
    return info

def plan_job(root):
    """Expose the selected route, target object candidates and required build fields."""
    root=root.resolve()
    direction=load(local(root,'direction.json'))
    decisions=decide(direction,load(local(root,'caps.json')))
    inventory=load(local(root,'inventory.json'))
    actions=[]
    for section in decisions['sections']:
        choice=section['selected']
        route=choice['route']
        if route=='keep':continue
        targets=[section['focus']] if section.get('focus') else section['editable']
        for i in targets:
            page=inventory['slides'][i-1]
            actions.append(dict(slide=i,route=route,action=choice['idea'].get('action'),
                field={'morph':'states' if choice['idea'].get('extra_pages') else 'match','native':'reveal','links':'links','blender':'scene.render or scene.file',
                       'three':'scene.file','video':'scene.file','glb':'scene.file + scene.poster'}.get(route,'custom'),
                extra_pages=choice['idea'].get('extra_pages',0),
                objects=[(o['id'],o['name'],o['kind']) for o in page['objects']],
                fallback=section.get('fallback')))
    return dict(mode=decisions['mode'],actions=actions)

def render(config,root,folder):
    from solid import build as model_build
    from timeline import compile_take
    check(set(config)<={'model','take','clip','width','samples'},'Unknown render field')
    source=local(root,config['model'])
    model=folder/'model.glb'
    if source.suffix.lower()=='.glb':shutil.copyfile(source,model)
    else:model.write_bytes(model_build(load(source))[0])
    glb(model.read_bytes())
    tracks,_=compile_take(load(local(root,config['take'])))
    choices=[t for t in tracks if t['id']==config['clip']]
    check(len(choices)==1,'Choose a track id from timeline.py')
    width,samples=config.get('width',1280),config.get('samples',16)
    check(type(width)==type(samples)==int and 64<=width<=4096 and width%32==0 and 1<=samples<=4096,'Check width/samples')
    write(folder/'tracks.json',choices)
    frames=folder/'frames'
    args=['blender','-b','--factory-startup','--disable-autoexec','--python-exit-code','1','-P',HERE/'render.py',
          '--',model,frames,'--tracks',folder/'tracks.json','--size',str(width),'--samples',str(samples)]
    args.append('--denoise')
    result=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    check(result.returncode==0,'Rendering failed: '+result.stdout.decode(errors='replace')[-1100:])
    if b'Denoiser unavailable' in result.stdout:
        print('Denoiser unavailable. Inspect grain before delivery.',file=sys.stderr)
    video=folder/'scene.mp4'
    encode(choices[0],folder,frames,video)
    return video

def video_frames(path,folder):
    stream=json.loads(call('ffprobe','-v','error','-select_streams','v:0','-show_streams','-of','json',path))['streams']
    check(stream and stream[0]['codec_name']=='h264' and stream[0]['pix_fmt']=='yuv420p','Use H.264 yuv420p video')
    check(stream[0].get('sample_aspect_ratio','1:1') in ('1:1','N/A'),'Use square pixels')
    # Decode every frame with bounded memory. Sample full-sized keys by decoded index.
    with tempfile.TemporaryFile() as out:
        subprocess.run(['ffmpeg','-nostdin','-v','error','-xerror','-i',path,'-map','0:v:0','-an','-vf',
                        'scale=96:54:flags=area,format=gray','-vsync','0','-f','rawvideo','pipe:1'],stdout=out,check=True)
        n=96*54
        count,rem=divmod(out.tell(),n)
        check(not rem and count>=3,'At least three decoded video frames required')
        out.seek(0)
        stats=motion(out,count,fps(stream[0]),n)
        stats['sha256']=digest(path)
        if any(item['code']=='frozen' for item in stats['flags']):
            raise ValueError('Scene appears frozen. Inspect motion or use a static picture.')
    for event in stats['flags']:
        i=event['frame']
        ff('-i',path,'-map','0:v:0','-an','-vf','select=eq(n'+chr(92)+','+str(i)+')',
           '-frames:v',1,folder/('risk-'+str(i)+'-'+event['code']+'.png'))
    select='+'.join('eq(n'+chr(92)+','+str(i)+')' for i in (0,count//2,count-1))
    ff('-i',path,'-map','0:v:0','-an','-vf','select='+select,'-vsync','0',folder/'key-%d.png')
    return folder/'key-1.png',stats

def prepare(scene,root,work,number):
    check(set(scene)<={'name','file','poster','replace','box','alt','render','autoplay','distance','rotate'},
          'Unknown scene option')
    check(('file' in scene)!=('render' in scene),'Choose a file or render recipe')
    folder=work/('scene-'+str(number))
    folder.mkdir()
    path=render(scene['render'],root,folder) if 'render' in scene else local(root,scene['file'])
    ext=path.suffix.lower()
    check(ext in ('.mp4','.glb'),'Use MP4 or a self-contained GLB')
    media=folder/('asset'+ext)
    shutil.copyfile(path,media)
    asset=dict(shape=scene['name'],file=media.relative_to(work).as_posix())
    clip=None
    if ext=='.mp4':
        check(not set(scene).intersection({'poster','distance','rotate'}),'Video uses its own first frame')
        autoplay=scene.get('autoplay',True)
        check(type(autoplay)==bool,'Use a boolean autoplay')
        poster,clip=video_frames(media,folder)
        asset.update(loop=False,autoplay=autoplay)
    else:
        glb(media.read_bytes())
        check('poster' in scene and 'autoplay' not in scene,'A GLB requires a matching poster and has no autoplay')
        poster=local(root,scene['poster'])
        asset.update({key:scene[key] for key in ('distance','rotate') if key in scene})
    buf=BytesIO()
    with Image.open(poster) as im:
        check(im.format=='PNG','Use a PNG poster')
        im.convert('RGBA').save(buf,format='PNG')
        aspect=im.width/im.height
    return asset,buf.getvalue(),aspect,clip,folder

def choose_media(scene,root,work,number,repair,log):
    # Only explicitly listed, semantically interchangeable clips may replace an original.
    choices=scene.get('alternates',[])
    check(isinstance(choices,list) and len(choices)<=2,'At most two alternate videos')
    primary={k:v for k,v in scene.items() if k!='alternates'}
    if not choices or not repair:return prepare(primary,root,work,number)
    check('render' in primary or primary.get('file','').lower().endswith('.mp4'),'Alternates require video')
    check(all(isinstance(f,str) and f.lower().endswith('.mp4') for f in choices),'Choose local MP4 alternatives')
    best=None
    reasons=[]
    for index,file in enumerate([None]+choices):
        name=str(number) if not index else str(number)+'-alt'+str(index)
        item=primary if not index else dict({k:v for k,v in primary.items() if k!='render'},file=file)
        try:
            result=prepare(item,root,work,name)
        except ValueError as exc:
            if 'Scene appears frozen' not in str(exc):raise
            reasons.append(dict(clip=index,flags=['frozen']))
            continue
        stats=result[3]
        if not index:best=result
        if not stats['flags']:
            if index:
                log.append(dict(slide=number,action='select_alternate',tried=reasons,
                                selected=file,sha256=stats['sha256']))
            return result
        reasons.append(dict(clip=index,flags=stats['flags'],sha256=stats['sha256']))
    check(best is not None,'Scene appears frozen and no clean alternate was supplied')
    log.append(dict(slide=number,action='keep_original',tried=reasons))
    return best

def cached_media(cache,i,scene,work):
    from copy import deepcopy
    # Reuse the exact checked asset and decoded frame evidence during a layout-only retry.
    asset,png,aspect,clip,folder=cache[i]
    target=work/folder.name
    target.mkdir()
    for item in folder.iterdir():
        if item.suffix.lower() in ('.png','.mp4','.glb'):
            shutil.copyfile(item,target/item.name)
    check((work/asset['file']).is_file(),'Missing cached scene')
    if clip:check(digest(work/asset['file'])==clip['sha256'],'Cached video changed')
    check(asset['shape']==scene['name'],'Scene target changed during retry')
    return deepcopy(asset),png,aspect,deepcopy(clip),target

def assemble_source(original,rows,jobs,root,work,locked,repair,log,cache):
    parts=patch(original,jobs,locked)
    if repair:refit_text(parts,jobs,log)
    order=pages(parts)
    changes=[]
    clips=[]
    areas=[]
    by_number=jobs_by_number(jobs)
    for row in rows:
        i=row['slide']
        path=order[i-1]
        index=pages(parts).index(path)+1
        row['targets']=[index]
        if i not in by_number:continue
        job=by_number[i]
        row.update(protect=False,preserve='mapped')
        change=dict(slide=index)
        if 'scene' in job:
            scene=job['scene']
            if cache is not None and i in cache:
                asset,png,aspect,clip,folder=cached_media(cache,i,scene,work)
                log.append(dict(slide=i,action='reuse_checked_scene',sha256=digest(work/asset['file'])))
            else:
                asset,png,aspect,clip,folder=choose_media(scene,root,work,i,repair,log)
                if cache is not None:
                    target=work.parent/'checked-media'/folder.name
                    target.mkdir(parents=True)
                    for item in folder.iterdir():
                        if item.suffix.lower() in ('.png','.mp4','.glb'):
                            shutil.copyfile(item,target/item.name)
                    cache[i]=(asset,png,aspect,clip,target)
            sl=xml(parts[path])
            if repair:scene=refit_scene(parts,path,sl,scene,aspect,i,log)
            area=place(parts,path,sl,scene,png,aspect)
            parts[path]=dump(sl)
            areas.append(dict(source=i,slide=index,box=area,name=scene['name']))
            change['assets']=[asset]
            if clip:clips.append(dict(clip,id=folder.name,slide=index))
        if 'match' in job:
            change['morph']=adjacent(parts,order[i-2],path,job['match'])
            rows[i-2].update(protect=False,preserve='mapped')
        if 'links' in job:change['links']=[dict(x) for x in job['links']]
        if 'reveal' in job:change['reveal']=job['reveal']
        if len(change)>1:changes.append(change)
        if 'states' in job:
            extra=expand(parts,path,job['states'])
            changes.extend(extra)
            row['targets'].extend(j['slide'] for j in extra)
    for job in changes:
        for link in job.get('links',[]):
            dest=link['to']
            check(type(dest)==int and 1<=dest<=len(rows),'Use source slide numbers for links')
            link['to']=rows[dest-1]['targets'][0]
    check(changes,'No scene or animation requested. Use workbench.py for a layout-only repair.')
    return parts,changes,clips,areas

def jobs_by_number(jobs):
    return {job['slide']:job for job in jobs}

def attempt(original,root,dest,preview,repair,config,cache=None):
    root=root.resolve()
    original=original.resolve()
    check(not dest.exists(),'Use a fresh destination')
    check(set(config)=={'mode','slides','source_sha256'},'Use the scenes.json produced by init')
    check(original.suffix.lower()=='.pptx' and config['source_sha256']==digest(original),'Source changed. Repeat init.')
    src=read(original)
    validate(src,offline=True)
    rows=from_source(src)
    locked={r['slide'] for r in rows if r['protect']}
    mode=config['mode']
    check(mode in MODES,'Unknown mode')
    decisions=None
    fixed=False
    if mode in CREATIVE:
        direction=load(local(root,'direction.json'))
        check(director(direction) and direction['mode']==mode,'Match the 3.2+ direction and scope')
        check(len(direction['pages'])==len(rows),'Wrong source page count')
        for row,page in zip(rows,direction['pages']):
            check(set(row['risks'])<=set(page['risks']),'Missing original risk on slide '+str(row['slide']))
        decisions=decide(direction,load(local(root,'caps.json')))
        check(decisions['delivery']=='pptx','Planning-only host')
        fixed=decisions['constraints'].get('fixed_count',False)
        for section in decisions['sections']:
            locked.update(set(section['pages'])-set(section['editable']))
            if section['selected']['route']=='keep':locked.update(section['pages'])
    jobs=config['slides']
    check(jobs and len(jobs_by_number(jobs))==len(jobs),'One job per source slide')
    affected=set(jobs_by_number(jobs))
    paired=set()
    for job in jobs:
        i=job['slide']
        check(type(i)==int and i not in locked and 1<=i<=len(rows),'Invalid or protected slide '+str(i))
        check(set(job)<={'slide','edits','align','states','match','scene','links','reveal'} and len(job)>1,'Check job fields')
        check(sum(k in job for k in ('scene','states','match','reveal'))<=1,'Choose one timeline per source slide')
        check(all(set(e)<={'shape','box','font','pt','color','bold'} for e in job.get('edits',[])),'Keep source wording')
        if 'match' in job:
            check(i>1 and i-1 not in locked and i-1 not in paired and i not in paired,
                  'Match needs two editable adjacent pages without conflicting pairs')
            check(not set(jobs_by_number(jobs).get(i-1,{})).intersection({'scene','states','match','reveal'}),
                  'Previous match state must be a still')
            affected.add(i-1)
            paired.update([i-1,i])
        if 'states' in job:
            check(not fixed,'Fixed count requires an in-place scene')
    if decisions:
        by_number=jobs_by_number(jobs)
        for section in decisions['sections']:
            focus=section.get('focus')
            if not focus or section.get('fallback'):continue
            chosen=section['selected']
            task=by_number.get(focus,{})
            if chosen['route']=='morph':
                extra=chosen['idea'].get('extra_pages',0)
                check(task.get('states' if extra else 'match'),'Review failed: missing focus states for slide '+str(focus))
                check(extra==len(task.get('states',[])),'Set extra_pages to the number of new states')
            elif chosen['route'] in ('video','blender','three'):
                scene=task.get('scene',{})
                check('render' in scene or scene.get('file','').lower().endswith('.mp4'),
                      'Provide the planned scene video or render for slide '+str(focus))
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        work=Path(temp)
        log=[]
        base,changes,clips,areas=assemble_source(original,rows,jobs,root,work,locked,repair,log,cache)
        with zipfile.ZipFile(work/'prepared.pptx','x',compression=zipfile.ZIP_DEFLATED) as z:
            for k,v in base.items():z.writestr(k,v)
        write(work/'assembly.json',dict(source='prepared.pptx',slides=changes,art_required=bool(decisions)))
        out=work/'out'
        result=build(work/'assembly.json',out,preview)
        write(out/'mapping.json',rows)
        review=[sys.executable,HERE/'review.py',out/'result.pptx',out/'delivery.json','--base',out/'base.pptx',
                '--map',out/'mapping.json','--original',original,'--mode',mode]
        if decisions:
            write(out/'decisions.json',decisions)
            review.extend(['--decisions',out/'decisions.json'])
        report=subprocess.run(review,capture_output=True,text=True,encoding='utf8')
        if report.returncode:raise ValueError('Review failed: '+(report.stderr or report.stdout)[-1600:])
        audit=json.loads(report.stdout)
        warnings=[f"slide {c['slide']}: {flag['code']} at frame {flag['frame']}" for c in clips for flag in c['flags']]
        write(out/'quality.json',dict(clips=clips,review=warnings))
        for c in clips:
            for frame in (work/c['id']).glob('*.png'):
                shutil.copyfile(frame,out/(c['id']+'-'+frame.name))
        # Compare untouched parts directly to the source, not only to the prepared base.
        final=read(out/'result.pptx')
        paths=pages(src)
        changed={paths[i-1] for i in affected}
        allowed=changed|{rp(f) for f in changed}|{'[Content_Types].xml'}
        if any('states' in j for j in jobs):allowed.update(['ppt/presentation.xml',rp('ppt/presentation.xml')])
        check(all(src[k]==final.get(k) for k in src if k not in allowed),'Unselected source part changed')
        check(digest(original)==config['source_sha256'],'Source changed during build')
        gate=inspect(original,out,rows,final,changes,clips,result['layout_review'],preview,log)
        write(out/'inspection.json',gate)
        audit['inspection']=gate
        write(out/'audit.json',audit)
        summary=dict(inspection=gate['status'],issues=gate['issues'],repairs=log,mode=mode,source_sha256=config['source_sha256'],sha256=result['sha256'],areas=areas,
                     pages=[r['targets'] for r in rows],layout_review=result['layout_review'],
                     creative_pending=audit['creative_pending'],powerpoint_playback='untested')
        write(out/'summary.json',summary)
        check(not dest.exists(),'Destination appeared during build')
        out.rename(dest)
    return summary

def run(original,root,dest,preview=False,repair=False):
    root=root.resolve()
    config=load(local(root,'scenes.json'))
    if not (repair and preview):
        return attempt(original,root,dest,preview,repair,config)
    check(not dest.exists(),'Use a fresh destination')
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        initial=Path(temp)/'initial'
        retry=Path(temp)/'retry'
        cache={} if any(job.get('edits') for job in config['slides']) else None
        first=attempt(original,root,initial,preview,repair,config,cache)
        chosen=initial
        candidate,changed=undo_risky_edits(config,first)
        if candidate:
            record=dict(action='retry_without_text_edits',source_pages=changed,prior=first['sha256'],
                        prior_issues=first['issues'],prior_repairs=first['repairs'],accepted=False)
            try:
                second=attempt(original,root,retry,preview,repair,candidate,cache)
                record.update(trial=second['sha256'],trial_issues=second['issues'])
                if strictly_better(first,second):
                    chosen=retry
                    record['accepted']=True
            except (ValueError,subprocess.CalledProcessError) as err:
                record['reason']=str(err)[:300]
            rejected=initial if chosen==retry else retry
            audit=load(chosen/'audit.json')
            gate=audit['inspection']
            for i in changed:
                for frame in rejected.glob(f'compare-{i:03}-*.png'):
                    path=chosen/('rejected-'+frame.name)
                    shutil.copyfile(frame,path)
                    gate['evidence'][path.name]=digest(path)
            gate['repairs'].append(record)
            summary=load(chosen/'summary.json')
            summary['repairs']=gate['repairs']
            for name,obj in [('inspection',gate),('audit',audit),('summary',summary)]:
                (chosen/(name+'.json')).write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf8')
        check(not dest.exists(),'Destination appeared during review')
        chosen.rename(dest)
    return load(dest/'summary.json')

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    sub=cli.add_subparsers(dest='command',required=True)
    sub.add_parser('plan').add_argument('job',type=Path)
    for name in ('init','build'):
        p=sub.add_parser(name)
        p.add_argument('source',type=Path)
        p.add_argument('job',type=Path)
        if name=='init':
            p.add_argument('--mode',choices=MODES)
            p.add_argument('--request',default='')
        else:
            p.add_argument('out',type=Path)
            p.add_argument('--proof',action='store_true',help='Render source and result for pairwise inspection')
            p.add_argument('--repair',action='store_true',help='Refit proposed layout and try declared alternate clips')
    a=cli.parse_args()
    try:
        if a.command=='init':result=init(a.source,a.job,a.request,a.mode)
        elif a.command=='plan':result=plan_job(a.job)
        else:result=run(a.source,a.job,a.out,a.proof,a.repair)
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except (ValueError,KeyError,OSError,subprocess.CalledProcessError) as e:
        cli.error(str(e))
