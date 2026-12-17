"""Compare original evidence and locked source slides. Verify delivered playback against plan."""
from pathlib import Path
import argparse,json,hashlib,re
import native
from story import from_source
from intent import MODES, CREATIVE
from potential import evidence
from plan import SCENE_ROUTES, director
from deck import bounds,read,validate,xml,xp,rels,pages,scan,q,check,rp

def normalized(s):return re.sub(r'\s+','',s)

def bundle(deck,path):
    # Fingerprint locked slides plus every reachable internal dependency except adjacent slides.
    stack=[path];seen=set();parts=[]
    slides=set(pages(deck))
    while stack:
        name=stack.pop()
        if name in seen:continue
        seen.add(name)
        for key in (name,rp(name)):
            if key in deck:parts.append(hashlib.sha256(deck[key]).digest())
        stack.extend(v for v in rels(deck,name).values() if v not in slides)
    return sorted(parts)

def source_check(src,d,rows):
    old,new=pages(src),pages(d)
    a,b=scan(src)['slides'],scan(d)['slides']
    source_rows=from_source(src)
    check(sorted(r['slide'] for r in rows)==list(range(1,len(old)+1)),'Map every original slide once')
    issues=[];changes=[]
    for row in rows:
        i=row['slide'];targets=row['targets'];s=a[i-1]
        check(targets and all(type(j)==int and 0<j<=len(new) for j in targets),'Missing targets for '+str(i))
        if row.get('protect') or row.get('preserve','exact')=='exact':
            if len(targets)!=1 or bundle(src,old[i-1])!=bundle(d,new[targets[0]-1]):issues.append(f'{i}: locked slide or dependency changed')
            continue
        check(row['preserve']=='mapped','Use exact or mapped')
        if source_rows[i-1]['protect']:
            issues.append(f'{i}: use exact protection for native data, old timing, hidden slides or embedded objects')
        # A number such as 15 must not be accepted as present inside 115.
        # Do not let presenter notes substitute for visible text, or vice versa.
        for field in ('text','notes'):
            available=[normalized(v) for j in targets for v in b[j-1][field].splitlines() if normalized(v)]
            for line in s[field].splitlines():
                value=normalized(line)
                if not value:continue
                if value in available:
                    available.remove(value);continue
                if line in row.get('approved_edits',[]) and not evidence(line):
                    changes.append([i,field,line]);continue
                issues.append(f'{i}: missing or changed {field} {line[:100]}')
        for k in ['tables','charts']:
            if sum(b[j-1][k] for j in targets)<s[k]:issues.append(f'{i}: missing {k}')

    return issues,changes

def audit(d,plan,root,before=None):
    facts=validate(d,before,True);order=pages(d)
    issues=[];edges=set();seen=set()
    auto=facts['timed_ms']
    for job in plan['slides']:
        i=job['slide'];check(1<=i<=len(order) and i not in seen,'Invalid/duplicate plan slide')
        seen.add(i);page=order[i-1];s=xml(d[page]);r=rels(d,page)
        if 'morph' in job or 'reveal' in job:
            try:native.verify(s,job,xml(d[order[i-2]]) if i>1 else None)
            except ValueError as error:issues.append(f'{i}: {error}')
        if job.get('fade') and not xp(s,'p:transition/p:fade'):issues.append(f'{i}: missing fade')
        if (job.get('hold') or 'advance_ms' in job) and auto.get(i)!=job.get('advance_ms'):issues.append(f'{i}: wrong advance_ms')
        if i in auto and 'advance_ms' in job:
            if i>=len(order) or i+1 in auto:issues.append(f'{i}: no following speaking stop')
            edges.add((i,i+1))
        for link in job.get('links',[]):
            dest=link['to']
            check(type(dest)==int and 1<=dest<=len(order),'Invalid planned destination')
            edges.add((i,dest))
            if dest==i:issues.append(f'{i}: self link')
            by='id' if type(link['shape'])==int else 'name'
            matches=[n for n in xp(s,'p:cSld/p:spTree/*/*/p:cNvPr') if n.get(by)==str(link['shape'])]
            if len(matches)!=1 or not any(r.get(x.get(q('r:id'))) == order[dest-1] for x in xp(matches[0],'a:hlinkClick') if 1<=dest<=len(order)):
                issues.append(f'{i}: wrong destination on {link["shape"]}')
        for asset in job.get('assets',[]):
            src=(root/asset['file']).resolve();check(src.is_relative_to(root),'Asset outside delivery folder')
            movie=src.suffix.lower()=='.mp4'
            selector='id' if type(asset['shape'])==int else 'name'
            owners=[n.getparent().getparent() for n in xp(s,'.//p:cNvPr') if n.get(selector)==str(asset['shape'])]
            if movie:
                if bool(i in facts['loops'])!=bool(asset.get('loop',True)):issues.append(f'{i}: loop mismatch')
                autoplay=bool(xp(s,'p:timing//p:video//p:cond[@delay="0"]'))
                if autoplay!=asset.get('autoplay',True):issues.append(f'{i}: autoplay mismatch')
            media=[ref for node in owners for ref in xp(node,'.//p14:media/@r:embed' if movie else './/am3d:model3d/@r:embed')]
            raw=src.read_bytes()
            if not any(d.get(r.get(k))==raw for k in media):issues.append(f'{i}: embedded asset mismatch')
    def reach(start,backward):
        reached={start}
        for _ in range(len(order)):
            prev=len(reached)
            for x,y in edges:
                if backward:x,y=y,x
                if x in reached:reached.add(y)
            if len(reached)==prev:break
        return reached
    if 'navigation' in plan:
        nav=plan['navigation'];start=nav.get('home',1)
        check(start in seen,'Home must have a job in the plan')
        forward,back=reach(start,False),reach(start,True)
        for i in nav.get('visit',sorted(seen)):
            if i not in forward:issues.append(f'{i}: unreachable by buttons and timers')
        for i in nav.get('return',[]):
            if i not in back:issues.append(f'{i}: no route home')
    return facts,issues
def moved(d, job):
    """Require a measurable position or size change on at least one matched anchor."""
    i=job['slide']
    if i<2 or not job.get('morph'):return False
    def rect(slide,name):
        objects=xp(slide,'p:cSld/p:spTree/*')
        match=[o for o in objects if name in xp(o,'./*/p:cNvPr/@name')]
        return bounds(match[0]) if len(match)==1 else None
    before,after=[xml(d[key]) for key in pages(d)[i-2:i]]
    for name in job['morph']:
        a,b=rect(before,name),rect(after,name)
        if a and b and a!=b:return True
    return False

def creative_check(decisions, rows, jobs, facts, expected_mode=None, deck=None):
    """Check the selected route on the specific focus page. Never certify visual quality."""
    issues=[]
    pending=[]
    if not decisions or not director(decisions):
        if expected_mode in CREATIVE:
            issues.append('Missing 3.2 creative decisions. Run intent.py and plan.py choose.')
        if expected_mode not in ('repair','enhance'):
            pending.append('Technical audit only. Creative decisions not checked.')
        return issues,pending
    mode=decisions['mode']
    if expected_mode and expected_mode!=mode:
        issues.append('Mode differs from requested scope')
    if mode not in CREATIVE:
        return issues,pending
    if decisions.get('delivery')!='pptx':
        issues.append('Planning only. No build verified.')
    if rows is None:
        issues.append('Supply original and mapping for source jobs or map planned pages to output targets')
        return issues,pending
    if sorted(s['focus'] for s in decisions['sections'] if s.get('focus'))!=sorted(decisions['focus']):
        issues.append('Incomplete focus coverage')
    if not decisions['focus'] and not decisions.get('no_focus_reason') and any(p['policy']=='consider' for p in decisions['policies']):
        issues.append('Explain why this deck stays static')
    for section in decisions['sections']:
        i=section.get('focus')
        if not i:continue
        if i not in rows or i not in section['editable']:
            issues.append(f'{i}: no editable focus target')
            continue
        if section.get('fallback'):
            pending.append(f"{i}: limited treatment — {section['fallback']}")
            continue
        route=section['selected']['route']
        targets=set(rows[i]['targets'])
        local=[j for j in jobs if j['slide'] in targets]
        if route not in SCENE_ROUTES:
            issues.append(f'{i}: a reveal, link or static model alone cannot demonstrate the planned action')
        elif route=='morph':
            section_targets={j for page in section['editable'] if page in rows for j in rows[page]['targets']}
            if not any(j['slide']-1 in section_targets and moved(deck,j) for j in local):
                issues.append(f'{i}: need adjacent mapped states with a changed Morph anchor at this focus page')
        elif not any(j['slide'] in facts['videos'] and any(a['file'].lower().endswith('.mp4') for a in j.get('assets',[])) for j in local):
            issues.append(f'{i}: planned scene video absent from focus targets')
    return issues,pending

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('result','plan'):p.add_argument(k,type=Path)
    for k in ('base','original','map','decisions'):p.add_argument('--'+k,type=Path)
    p.add_argument('--mode',choices=MODES)
    a=p.parse_args()
    load=lambda f:json.loads(f.read_text(encoding='utf-8-sig'))
    d=read(a.result)
    plan=load(a.plan)
    facts,issues=audit(d,plan,a.plan.resolve().parent,read(a.base) if a.base else None)
    changes=[]
    rows=decisions=None
    check(bool(a.original)==bool(a.map),'Supply both --original and --map')
    if a.original:
        problems,changes=source_check(read(a.original),d,load(a.map));issues+=problems
    if a.decisions:
        decisions=load(a.decisions)
        if decisions['constraints'].get('fixed_count') and facts['slides']!=(len(pages(read(a.original))) if a.original else len(decisions.get('policies',[]))):
            issues.append('Missing source or changed page count')
        if a.map:
            rows={k['slide']:k for k in load(a.map)}
            if decisions.get('delivery')=='brief':issues.append('Planning-only decisions cannot verify a rendered deck')
            all_pages=[i for section in decisions['sections'] for i in section['pages']]
            if sorted(all_pages)!=sorted(rows):issues.append('Mismatched decision and source pages')
            for section in decisions['sections']:
                route=section['selected']['route']
                targets={j for i in section['editable'] if i in rows for j in rows[i]['targets']}
                jobs=[j for j in plan['slides'] if j['slide'] in targets]
                expected={'native':any(j.get('reveal') for j in jobs),'morph':any(j.get('morph') for j in jobs),
                          'links':any(j.get('links') for j in jobs),'glb':bool(targets.intersection(facts['models']))}
                if route in ('blender','three','video'):expected[route]=bool(targets.intersection(facts['videos']))
                if route in expected and not expected[route]:issues.append(f'Section {section["section"]}: planned {route} absent')
                for i in section['pages']:
                    if i in rows and (section['selected']['route']=='keep' or i not in section['editable']):
                        if not (rows[i].get('protect') or rows[i].get('preserve','exact')=='exact'):
                            issues.append(f'{i}: expected exact source protection')
    if decisions and director(decisions) and not a.original and not plan.get('original_expected'):
        # For new presentations the source pages are virtual. Explicitly map any extra states.
        rows={r['slide']:r for r in plan.get('targets',[])}
    mode=a.mode or plan.get('mode')
    problems,pending=creative_check(decisions,rows,plan['slides'],facts,mode,d)
    issues.extend(problems)
    full=bool(decisions and director(decisions) and decisions['mode'] in CREATIVE)
    video_parts={v for page in pages(d) for k,v in rels(d,page).items() if v.lower().endswith(('.mp4','.wmv','.mov','.avi'))}
    native_slides=[j['slide'] for j in plan['slides'] if 'reveal' in j or 'morph' in j]
    print(json.dumps(dict(package=facts,scope='creative-plan' if full else 'technical',
          creative_pending=pending,art_required=full or plan.get('art_required',bool(a.decisions)),original_checked=bool(a.original),original_expected=bool(a.original or a.map or plan.get('original_expected')),
          sha256=hashlib.sha256(a.result.read_bytes()).hexdigest(),native_slides=native_slides,
          video_sha256=sorted(hashlib.sha256(d[v]).hexdigest() for v in video_parts),
          approved_edits=changes,repair=issues),indent=2,ensure_ascii=False))
    raise SystemExit(int(bool(issues)))
