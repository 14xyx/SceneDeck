"""Prepare and compare original art directions for the same communication task."""
import argparse, hashlib, json, re
from pathlib import Path
from itertools import combinations
from plan import need, filled
from visual import luminance

LIBRARY=Path(__file__).resolve().parent.parent/'references'/'lookbook.json'
STARTS={'product':'product','travel':'space','story':'cinema','explain':'teaching','data':'teaching',
        'process':'craft','type':'type','time':'motion','follow':'nature','explore':'interface',
        'explode':'product','micro':'craft'}
AXES=('composition','light','typography','movement')
MEASURES=('attention','fit','identity','motion','feasible','clarity')
WEIGHTS=(3,4,3,3,3,4)

def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def fingerprint(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()

def digest(path):
    with path.open('rb') as stream:
        h=hashlib.sha256()
        for block in iter(lambda:stream.read(1<<20),b''):h.update(block)
    return h.hexdigest()

def visual_file(root,rel,video=False):
    need(isinstance(rel,str) and rel and not Path(rel).is_absolute(),'Use a relative proof path')
    f=(root/rel).resolve()
    need(f.is_relative_to(root.resolve()) and f.is_file(),'Missing local proof '+rel)
    with f.open('rb') as fp:head=fp.read(16)
    img=(head.startswith((b'\x89PNG\r\n\x1a\n',b'\xff\xd8\xff')) or
         (head[:4]==b'RIFF' and head[8:12]==b'WEBP'))
    need((head[4:8]==b'ftyp') if video else img,'Expected '+('an MP4' if video else 'a PNG, JPEG or WebP')+' at '+rel)
    return digest(f)

def profile():
    return dict(like=[],avoid=[],palette=[],pace='standard',motion='standard',notes='')

def color(x):
    need(isinstance(x,str) and re.fullmatch('#[0-9a-fA-F]{6}',x),'Use #RRGGBB')
    return luminance(bytes.fromhex(x[1:]))

def preferences(data):
    need(isinstance(data,dict) and set(data)<=set(profile()),'Unknown project preference')
    config={**profile(),**data}
    for key in ('like','avoid','palette'):
        need(isinstance(config[key],list) and all(isinstance(v,str) and v.strip() for v in config[key]),'Use a string list for '+key)
    for item in config['palette']:color(item)
    need(config['pace'] in ('slow','standard','brisk') and config['motion'] in ('reduced','standard','expressive'),'Unknown pace or motion')
    need(isinstance(config['notes'],str),'Invalid notes')
    need(not {k.casefold().strip() for k in config['like']}&{k.casefold().strip() for k in config['avoid']},'Resolve conflicting preferences')
    return config

def template(decisions,custom=None):
    prefs=preferences(custom or {})
    scenes=[s for s in decisions['sections'] if s['selected']['route']!='keep']
    seeds=list(dict.fromkeys(STARTS.get(s['selected']['idea']['effect'],'type') for s in scenes))
    catalog=load(LIBRARY)
    return dict(based_on=fingerprint(decisions),preferences=prefs,
                research={tag:catalog[tag] for tag in seeds},
                scope=[s['section'] for s in scenes],
                brief='',mode='proof',references=[],options=[
                   dict(id=k,refs=[],composition='',light='',typography='',movement='',
                        palette={'paper':'','ink':'','accent':''},proof='',observation='',
                        ratings=dict.fromkeys(MEASURES),blockers=[],treatment={}) for k in 'ABC'])

def norm(s):
    return ''.join(s.lower().split())

def compare(board,decisions,root):
    from cinema import treatment
    need(board['based_on']==fingerprint(decisions),'Rebuild brief for changed editorial decisions')
    prefs=preferences(board['preferences'])
    mode=board['mode']
    need(mode in ('proof','concept'),'Choose proof or concept')
    sections={s['section']:s for s in decisions['sections'] if s['selected']['route']!='keep'}
    scope=board['scope']
    need(scope and len(set(scope))==len(scope) and set(scope)<=set(sections),'Choose unlocked sections only')
    filled(board,'brief')
    if mode=='concept':filled(board,'limitation')
    refs={}
    for item in board['references']:
        key=filled(item,'id')
        need(key not in refs,'Duplicate reference id')
        need(item['kind'] in ('supplied','observed','principle'),'Unknown reference type')
        for k in ('basis','observation','transfer','avoid'):filled(item,k)
        refs[key]=item
    need(refs,'Record an observed reference or an offline principle')
    need(len(board['options'])>=3,'Compare at least three designs per key visual brief')
    ids=set();used=set();results=[];proofs=set()
    for v in board['options']:
        name=filled(v,'id')
        need(name not in ids,'Duplicate design id')
        ids.add(name)
        need(v['refs'] and set(v['refs'])<=set(refs),'Unresolved design reference')
        used.update(v['refs'])
        for k in AXES+('observation',):filled(v,k)
        p=v['palette']
        bg,fg,accent=[color(p[k]) for k in ('paper','ink','accent')]
        contrast=(max(bg,fg)+.05)/(min(bg,fg)+.05)
        art=treatment(v.get('treatment',{}),prefs)
        ratings=[v['ratings'][key] for key in MEASURES]
        need(all(type(x)==int and 0<=x<=5 for x in ratings),'Review each design on six 0–5 scales')
        need(isinstance(v.get('blockers',[]),list),'blockers must be a list')
        issues=list(v.get('blockers',[]))
        if min(ratings[1],ratings[4],ratings[5])<3:issues.append('Rework fit, feasibility or clarity')
        if contrast<4.5 and not v.get('contrast_resolution','').strip():issues.append('Inspect contrast and record a verified correction')
        if prefs['avoid'] and not v.get('avoid_check','').strip():issues.append('Review exclusions')
        proof=None
        if mode=='proof':
            proof=visual_file(root,v['proof'])
            need(proof not in proofs,'Same proof reused across options')
            proofs.add(proof)
        results.append(dict(id=name,score=sum(x*y for x,y in zip(WEIGHTS,ratings)),issues=issues,
                            contrast=round(contrast,2),sha256=proof,treatment=art))
    for a,b in combinations(board['options'],2):
        need(sum(norm(a[k])!=norm(b[k]) for k in AXES)>=2,'Change more than color or a single visual axis')
    viable=sorted((r for r in results if not r['issues']),key=lambda x:-x['score'])
    selected=None
    reason='redesign'
    if viable:
        selected=viable[0]
        reason='ranked'
        if len(viable)>1 and viable[0]['score']-viable[1]['score']<5:
            candidates={r['id']:r for r in viable if viable[0]['score']-r['score']<5}
            selected=candidates.get(board.get('prefer'))
            if selected:filled(board,'tradeoff')
            reason='compared' if selected else 'compare_again'
    winner=next((x for x in board['options'] if selected and x['id']==selected['id']),None)
    return dict(status=reason if mode=='proof' or not selected else 'provisional',scope=scope,
                mode=mode,results=results,chosen=winner,treatment=selected['treatment'] if selected else None,
                preferences=prefs,reference_ids=sorted(used),based_on=board['based_on'],board_hash=fingerprint(board))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['init','compare','catalog','profile'])
    p.add_argument('decisions',nargs='?',type=Path)
    p.add_argument('--prefs',type=Path);p.add_argument('--board',type=Path)
    a=p.parse_args()
    if a.action=='catalog':out=load(LIBRARY)
    elif a.action=='profile':out=profile()
    elif not a.decisions:p.error('Supply decisions.json')
    elif a.action=='init':out=template(load(a.decisions),load(a.prefs) if a.prefs else None)
    elif not a.board:p.error('Supply --board board.json')
    else:out=compare(load(a.board),load(a.decisions),a.board.resolve().parent)
    print(json.dumps(out,ensure_ascii=False,indent=2))
    if a.action=='compare' and not out['chosen']:raise SystemExit(1)
