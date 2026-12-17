"""Bounded local repairs. No text changes, no source writes, no automatic retiming."""
from copy import deepcopy
from deck import check,xml,xp,dump,pages,q
from workbench import shape,read_box,move,number
from rebuild import obstacles,overlaps,canvas,contain,free_box

def fits(box,size,blocks):
    x,y,w,h=box
    return (min(w,h)>0 and x>=0 and y>=0 and x+w<=size[0] and y+h<=size[1]
            and not any(overlaps(box,b) for b in blocks))

def nearest(box,size,blocks):
    """Translate only, preserving dimensions and media proportions."""
    if fits(box,size,blocks):return box
    W,H=size
    x,y,w,h=box
    pad=round(min(size)*.012)
    check(len(blocks)<=120,'Complex slide: reflow manually')
    xs={x,pad,W-w-pad}
    ys={y,pad,H-h-pad}
    for left,top,width,height in blocks:
        xs.update([left-w-pad,left+width+pad])
        ys.update([top-h-pad,top+height+pad])
    options=sorted(((u,v,w,h) for u in xs for v in ys if 0<=u<=W-w and 0<=v<=H-h),
                   key=lambda v:((v[0]-x)**2+(v[1]-y)**2,v))
    return next((candidate for candidate in options if fits(candidate,size,blocks)),None)

def normalized(box,size):
    return [v/d for v,d in zip(box,size*2)]

def refit_text(parts,jobs,log):
    size=canvas(parts)
    order=pages(parts)
    for job in jobs:
        edits=[e for e in job.get('edits',[]) if 'box' in e]
        if not edits or job.get('align') or 'states' in job or 'match' in job:continue
        path=order[job['slide']-1]
        sl=xml(parts[path])
        for edit in edits:
            obj=shape(sl,edit['shape'])
            if obj.tag!=q('p:sp') or not xp(obj,'.//a:t') or xp(obj,'.//a:hlinkClick|.//p:ph'):continue
            before=read_box(obj)
            blocks=obstacles(sl,obj,parts,path)
            if fits(before,size,blocks):continue
            after=nearest(before,size,blocks)
            check(after,'No space for moved text. Revise the proposed layout.')
            move(obj,normalized(after,size),size)
            check(fits(read_box(obj),size,blocks),'Text still overlaps')
            log.append(dict(slide=job['slide'],action='move_edited_text',shape=edit['shape'],
                            before=normalized(before,size),after=normalized(after,size)))
        parts[path]=dump(sl)

def refit_scene(parts,path,sl,scene,aspect,slide,log):
    if 'box' not in scene:return scene
    size=canvas(parts)
    raw=scene['box']
    check(len(raw)==4 and all(number(v) for v in raw) and min(raw[2:])>0,'Invalid scene dimensions')
    old=shape(sl,scene['replace']) if 'replace' in scene else None
    blocks=obstacles(sl,old,parts,path)
    area=[round(v*d) for v,d in zip(raw,size*2)]
    box=contain(area,aspect)
    if fits(area,size,[]) and fits(box,size,blocks):return scene
    new=nearest(box,size,blocks)
    if new is None:
        gap=free_box(size,blocks,aspect)
        check(gap[2]>=.7*box[2],'Repair would shrink scene too much. Recompose instead.')
        new=gap
    check(fits(new,size,blocks),'Unsafe scene position')
    fixed=deepcopy(scene)
    fixed['box']=normalized(new,size)
    log.append(dict(slide=slide,action='refit_scene',shape=scene['name'],before=raw,after=fixed['box']))
    return fixed


def undo_risky_edits(config,summary):
    """Remove our own style/box edits only on source pages showing lost text."""
    targets={dest:i for i,group in enumerate(summary['pages'],1) for dest in group}
    risky={targets[issue['slide']] for issue in summary['issues']
           if issue['code'] in ('faint_text','check_rendered_text','possible_blank')}
    candidate=deepcopy(config)
    changed=[]
    for job in candidate['slides']:
        if job['slide'] not in risky or not job.get('edits'):continue
        issues=[issue for issue in summary['issues'] if targets[issue['slide']]==job['slide']]
        if any(issue['code'] in ('possible_blank','check_rendered_text') for issue in issues):
            keep=[]
        else:
            affected={v for item in issues if item['code']=='faint_text'
                      for v in (item['shape'],int(item['object_id']))}
            keep=[edit for edit in job['edits'] if edit['shape'] not in affected]
        if len(keep)==len(job['edits']):continue
        if keep or set(job)-{'slide','edits'}:
            changed.append(job['slide'])
            if keep:job['edits']=keep
            else:del job['edits']
    return (candidate,changed) if changed else (None,[])

def strictly_better(first,second):
    def keys(item):
        return {(x['slide'],x['code'],str(x.get('shape','')),str(x.get('objects',''))) for x in item['issues']}
    return second['pages']==first['pages'] and keys(second)<keys(first)
