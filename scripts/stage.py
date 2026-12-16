"""Turn an inspected, rendered timeline into a presenter-paced PowerPoint in one build."""
import argparse, copy, json
from pathlib import Path
from PIL import Image
from deck import check
from workbench import build, load, local, write
from reel import run as check_reel
from contextlib import redirect_stdout
from io import StringIO

def to_pages(take,plan,text,root):
    check(len(take)>=3 and len(take)%2 and all(t['slide']==i for i,t in enumerate(take,1)),
          'Stage expects a contiguous sequence starting at slide 1')
    check(len(plan['slides'])==len(take),'For cover or appendix jobs, compose the spec directly in workbench.py')
    check(set(text['stops'])=={t['stop'] for t in take if t['role']=='hold'},'Check stop IDs against tracks.json')
    check(set(text)<={'stops','font','east_asian','ink','navigation','move_notes','art_required'},'Unsupported caption sheet key')
    output={k:text[k] for k in ('font','east_asian','ink','navigation','art_required') if k in text}
    if 'navigation' in plan:output.setdefault('navigation',plan['navigation'])
    output['slides']=[]
    for i,(t,j) in enumerate(zip(take,plan['slides']),1):
        job=copy.deepcopy(j)
        check(job['slide']==i and len(job['assets'])==1,'Plan order or asset mismatch')
        asset=job['assets'][0];image=t['id']+'.png'
        check(asset['file']==t['id']+'.mp4','Mismatched clip')
        with Image.open(local(root,image)) as im:
            check(im.format=='PNG' and im.width*9==im.height*16,'Prepare uncropped 16:9 first frames')
        job['objects']=[dict(name=asset['shape'],kind='image',file=image,box=[0,0,1,1])]
        if t['role']=='move':
            job['notes']=text.get('move_notes',{}).get(t['stop'],'')
            output['slides'].append(job);continue
        item=text['stops'][t['stop']]
        check(set(item)<={'title','body','notes','side','actions','objects','title_pt','body_pt','ink','accent'},'Unknown caption key')
        left={'left':.052,'right':.61}[item.get('side','left')]
        ink=item.get('ink',text.get('ink','#FFFFFF'))
        def add(name,label,y,h,pt,bold,color):
            job['objects'].append(dict(name=name,text=label,box=[left,y,.338,h],pt=pt,bold=bold,color=color))
        if item.get('title'):add('Heading',item['title'],.15,.20,item.get('title_pt',32),True,ink)
        if item.get('body'):add('Explanation',item['body'],.375,.25,item.get('body_pt',17),False,ink)
        links=job.get('links',[])
        labels=item.get('actions',{})
        check(len(links)<=3 and set(labels)=={v['shape'] for v in links},'Give each link a visible name. Use up to three controls.')
        for index,link in enumerate(links):
            check(isinstance(link['shape'],str),'Stage needs named controls')
            add(link['shape'],labels[link['shape']],.68+.085*index,.075,15,index==0,item.get('accent','#FFD390'))
        job['notes']=item.get('notes','')
        job['objects']+=item.get('objects',[])
        output['slides'].append(job)
    return output

def stage(folder,caption,dest,proof=False):
    root=folder.resolve()
    check(not dest.exists(),'Use a new output path')
    check(not (root/'storyboard.json').exists(),'Keep the old storyboard. Use a fresh working copy.')
    tracks=load(root/'tracks.json');plan=load(root/'plan.json');text=load(caption)
    spec=to_pages(tracks,plan,text,root)
    stream=StringIO()
    with redirect_stdout(stream):failed=check_reel(root,None,6.)
    report=json.loads(stream.getvalue())
    check(not failed,'First correct the clip checks: '+str(report['review']))
    file=root/'storyboard.json'
    write(file,spec)
    try:
        result=build(file,dest,proof)
    except Exception:
        if load(file)==spec:file.unlink()
        raise
    write(dest/'quality.json',report)
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('reel',type=Path);p.add_argument('captions',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--proof',action='store_true')
    a=p.parse_args()
    print(json.dumps(stage(a.reel,a.captions,a.output,a.proof),indent=2))
