"""Whole-deck editorial decisions. The agent supplies meaning and evidence, Python enforces trade-offs."""
import argparse
import json
from pathlib import Path

def need(condition, message):
    if not condition:
        raise ValueError(message)

def filled(node,key):
    value=node.get(key)
    need(isinstance(value,str) and value.strip(), 'Fill '+key)
    return value.strip()

def outline(rows):
    # Adjacent keyword hits suggest a boundary only. Never infer the thesis from a title.
    pages=[];groups=[]
    for row in rows:
        i=row['slide']
        need(type(i)==int and i==len(pages)+1,'Expected a complete source map in slide order')
        tags=row.get('subjects',[])
        locked=bool(row.get('protect'))
        pages.append(dict(slide=i,title=row.get('title',''),subjects=tags,risks=row.get('risks',[]),
                          policy='locked' if locked else 'consider'))
        if groups and not locked and pages[-2]['policy']!='locked' and set(tags)&set(pages[-2]['subjects']):
            groups[-1]['pages'].append(i)
        else:
            groups.append(dict(pages=[i],question='',answer='',anchor='',handoff='',ideas=[]))
    need(pages,'No input pages')
    return dict(audience='',purpose='',takeaway='',arc='',constraints={'fixed_count':False,'offline':True},
                sources=[],pages=pages,sections=groups)

def validate(plan):
    for key in ('audience','purpose','takeaway','arc'):filled(plan,key)
    pages=plan['pages']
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
            need(len(scores)==5 and all(type(x)==int and 0<=x<=5 for x in scores),
                 'Rate clarity, fidelity, feasibility, impact and economy from 0 to 5')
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
        for idea in g['ideas']:
            clarity,accuracy,feasible,impact,economy=idea['ratings']
            merit=7*clarity+5*accuracy+4*feasible+2*impact+2*economy
            path,why=route(idea,selection_caps,plan['constraints'],g)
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
        # A close result favors a stable page. Honor required animation via explicit constraint.
        winner=max(eligible,key=lambda c:(c['score'],c['idea']['effect']=='still'))
        if g.get('motion_required'):
            options=[c for c in eligible if c['idea']['effect']!='still']
            need(options,'Required movement is blocked. Try another compatible route.')
            winner=max(options,key=lambda c:c['score'])
        elif not base['blocked'] and winner['score']-base['score']<5:
            winner=base
        movable=[i for i in g['pages'] if plan['pages'][i-1]['policy']!='locked']
        result.append(dict(section=number,refs=g.get('refs',[]),pages=g['pages'],editable=movable,question=g['question'],
                           answer=g['answer'],anchor=g['anchor'],handoff=g['handoff'],
                           selected=winner,alternatives=[c for c in candidates if c is not winner]))
    return {**{k:plan[k] for k in ('purpose','takeaway','audience','arc','constraints')},
            'delivery':capabilities['delivery'],'sources':plan.get('sources',[]),'sections':result}

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('operation',choices=['init','check','choose'])
    p.add_argument('input',type=Path);p.add_argument('--caps',type=Path)
    a=p.parse_args()
    load=lambda f:json.loads(f.read_text(encoding='utf-8-sig'))
    data=load(a.input)
    if a.operation=='init':out=outline(data)
    elif a.operation=='check':validate(data);out={'sections':len(data['sections']),'valid':True}
    else:
        if not a.caps:p.error('Supply --caps from routes.py')
        out=decide(data,load(a.caps))
    print(json.dumps(out,ensure_ascii=False,indent=2))
