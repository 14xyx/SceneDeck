"""Whole-deck editorial decisions. The agent supplies meaning and evidence, Python enforces trade-offs."""
import argparse
import json
from pathlib import Path
from intent import MODES, CREATIVE
from potential import HARD, potential

WEIGHTS = (25,20,20,15,10,10)
SCENE_ROUTES = {'morph','video','three','blender'}

def director(plan):
    return plan.get('schema') == 'director-3.2'

def creative(plan):
    return director(plan) and plan['mode'] in CREATIVE

def focus_page(plan, group):
    matches = [i for i in plan.get('focus',[]) if i in group['pages']]
    need(len(matches)<=1,'Split focused pages into separate sections')
    return matches[0] if matches else None

def score_list(values, length):
    return isinstance(values,list) and len(values)==length and all(type(x)==int and 0<=x<=5 for x in values)


def need(condition, message):
    if not condition:
        raise ValueError(message)

def filled(node,key):
    value=node.get(key)
    need(isinstance(value,str) and value.strip(), 'Fill '+key)
    return value.strip()

def outline(rows,mode='reimagine'):
    need(mode in MODES,'Unknown mode')
    # Adjacent keyword hits suggest a boundary only. Never infer the thesis from a title.
    pages=[];groups=[]
    for row in rows:
        i=row['slide']
        need(type(i)==int and i==len(pages)+1,'Expected a complete source map in slide order')
        tags=row.get('subjects',[])
        locked=bool(row.get('protect') or HARD.intersection(row.get('risks',[])))
        hint=potential(tags,row.get('risks',[]))
        pages.append(dict(slide=i,title=row.get('title',''),subjects=tags,risks=row.get('risks',[]),
                          potential=hint,policy='locked' if locked else 'consider'))
        if groups and hint!='high' and pages[-2]['potential']!='high' and not locked and pages[-2]['policy']!='locked' and set(tags)&set(pages[-2]['subjects']):
            groups[-1]['pages'].append(i)
        else:
            groups.append(dict(pages=[i],question='',answer='',anchor='',handoff='',ideas=[]))
    need(pages,'No input pages')
    focus=[p['slide'] for p in pages if mode in CREATIVE and p['policy']=='consider' and p['potential']=='high']
    return dict(schema='director-3.2',mode=mode,focus=focus,audience='',purpose='',takeaway='',arc='',constraints={'fixed_count':False,'offline':True},
                sources=[],pages=pages,sections=groups)

def validate(plan):
    for key in ('audience','purpose','takeaway','arc'):filled(plan,key)
    pages=plan['pages']
    if 'schema' in plan or 'mode' in plan:
        need(director(plan) and plan.get('mode') in MODES,'Use a valid 3.2 mode and schema')
        focus=plan.get('focus')
        need(isinstance(focus,list) and all(type(i)==int and 1<=i<=len(pages) for i in focus)
             and len(set(focus))==len(focus),'Check focus page numbers')
        need(creative(plan) or not focus,'Focus requires creative mode')
        if creative(plan) and not focus and any(p['policy']=='consider' for p in pages):
            filled(plan,'no_focus_reason')
        for page in pages:
            i=page['slide']
            if HARD.intersection(page.get('risks',[])):
                need(page['policy']=='locked','Preserve hard-locked sources')
            if i in focus:
                need(page['policy']=='consider','Focus must be editable')
            elif creative(plan) and potential(page.get('subjects',[]),page.get('risks',[]))=='high':
                filled(page,'skip_reason')
    ordered=[i for group in plan['sections'] for i in group['pages']]
    need(pages and all(type(i)==int for i in ordered) and ordered==list(range(1,len(pages)+1)),
         'Group each source page once in reading order')
    need([p['slide'] for p in pages]==ordered,'Source index mismatch')
    for p in pages:
        need(p['policy'] in ('locked','consider'),'Use locked or consider')
        if p.get('risks') and p['policy']=='consider':filled(p,'risk_review')
    sources={}
    for ref in plan.get('sources',[]):
        key=filled(ref,'id')
        need(key not in sources,'Duplicate source id')
        for field in ('basis','use','limits'):filled(ref,field)
        sources[key]=ref
    for n,g in enumerate(plan['sections'],1):
        need(g['pages'],f'Section {n} is empty')
        for k in ('question','answer','anchor','handoff'):filled(g,k)
        if g.get('real_world'):need(g.get('refs'),'Identify real-world sources or change to an explicitly illustrative treatment')
        for ref in g.get('refs',[]):need(ref in sources,'Unknown reference '+str(ref))
        seen=set()
        focus=focus_page(plan,g)
        treatments=set()
        actions=set()
        locked=all(pages[i-1]['policy']=='locked' for i in g['pages'])
        for idea in g['ideas']:
            name=filled(idea,'concept')
            signature=''.join(name.lower().split())
            need(signature not in seen,'Duplicate idea in section '+str(n))
            seen.add(signature)
            for k in ('effect','gain','risk'):filled(idea,k)
            if idea['effect']!='still':
                for k in ('start','action','end'):filled(idea,k)
            count=idea.get('extra_pages',0)
            need(type(count)==int and count>=0,'extra_pages must be a non-negative integer')
            scores=idea['ratings']
            if director(plan):
                need(score_list(scores,6),'Rate clarity, art, motion, originality, continuity and control from 0 to 5')
                need(score_list([idea.get('accuracy'),idea.get('feasibility')],2),'Rate accuracy and feasibility from 0 to 5')
                if focus and idea['effect']!='still':
                    treatments.add(filled(idea,'treatment'))
                    actions.add(''.join(idea['action'].casefold().split()))
            else:
                need(score_list(scores,5),'Legacy ratings require five scores')
        if focus:
            need({'graphic','spatial','original'}<=treatments and len(actions)>=3,
                 f'Page {focus}: compare distinct graphic, spatial and original actions plus the baseline')
        need(sum(v['effect']=='still' for v in g['ideas'])==1,'Supply exactly one no-motion baseline')
        if not locked and len(seen)<3:filled(g,'shortlist_reason')
        if locked:need(len(seen)==1,'Locked sections retain the original')
    return plan

def decide(plan,capabilities):
    from routes import route,EFFECTS
    validate(plan)
    brief_only=capabilities['delivery']=='brief'
    selection_caps=({'delivery':'pptx','routes':sorted(set().union(*EFFECTS.values()))}
                    if brief_only else capabilities)
    result=[]
    for number,g in enumerate(plan['sections'],1):
        candidates=[]
        focus=focus_page(plan,g)
        for idea in g['ideas']:
            if director(plan):
                clarity=idea['ratings'][0]
                accuracy,feasible=idea['accuracy'],idea['feasibility']
                merit=sum(x*w for x,w in zip(idea['ratings'],WEIGHTS))//5
            else:
                clarity,accuracy,feasible,impact,economy=idea['ratings']
                merit=7*clarity+5*accuracy+4*feasible+2*impact+2*economy
            states=g
            if focus:
                # The target needs an immediately preceding editable state in this section.
                adjacent=focus>g['pages'][0] and plan['pages'][focus-2]['policy']=='consider'
                if not adjacent:states={**g,'pages':[focus]}
            path,why=route(idea,selection_caps,plan['constraints'],states)
            errors=list(why) if path is None else []
            if min(accuracy,feasible,clarity)<3:errors.append('insufficient clarity, fidelity or feasibility')
            if idea.get('blockers'):errors.extend(idea['blockers'])
            option=dict(idea=idea,score=merit,route=path,blocked=errors,skipped=why)
            if brief_only and path and path!='keep':
                option.update(route='brief',proposed_route=path)
            candidates.append(option)
        eligible=[c for c in candidates if not c['blocked']]
        need(eligible,'No viable idea in section '+str(number)+'. Rework the brief or material.')
        base=next(c for c in candidates if c['idea']['effect']=='still')
        choices=eligible
        fallback=None
        if focus:
            # A tool is only a candidate. Its output still needs a real motion and art review.
            scenes=[c for c in eligible if c.get('proposed_route',c['route']) in SCENE_ROUTES and c['idea']['ratings'][2]>=3]
            if scenes:
                choices=scenes
            else:
                fallback=filled(g,'fallback_reason')
        if g.get('motion_required'):
            choices=[c for c in choices if c['idea']['effect']!='still']
            need(choices,'Required movement is blocked. Try another compatible route.')
        winner=max(choices,key=lambda c:c['score'])
        if not director(plan) and not g.get('motion_required') and not base['blocked'] and winner['score']-base['score']<5:
            winner=base
        movable=[i for i in g['pages'] if plan['pages'][i-1]['policy']!='locked']
        result.append(dict(section=number,refs=g.get('refs',[]),pages=g['pages'],editable=movable,question=g['question'],
                           answer=g['answer'],anchor=g['anchor'],handoff=g['handoff'],
                           focus=focus,fallback=fallback,selected=winner,alternatives=[c for c in candidates if c is not winner]))
    meta={k:plan[k] for k in ('schema','mode','focus','no_focus_reason') if k in plan}
    if director(plan):
        meta['policies']=plan['pages']
    return {**meta,**{k:plan[k] for k in ('purpose','takeaway','audience','arc','constraints')},
            'delivery':capabilities['delivery'],'sources':plan.get('sources',[]),'sections':result}

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('operation',choices=['init','check','choose'])
    p.add_argument('input',type=Path);p.add_argument('--caps',type=Path)
    p.add_argument('--mode',choices=MODES,default='reimagine')
    a=p.parse_args()
    load=lambda f:json.loads(f.read_text(encoding='utf-8-sig'))
    data=load(a.input)
    if a.operation=='init':out=outline(data,a.mode)
    elif a.operation=='check':validate(data);out={'sections':len(data['sections']),'valid':True}
    else:
        if not a.caps:p.error('Supply --caps from routes.py')
        out=decide(data,load(a.caps))
    print(json.dumps(out,ensure_ascii=False,indent=2))
