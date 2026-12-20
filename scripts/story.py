"""Propose a source-to-deck map. Original text, notes and evidence are local only."""
import argparse,json
from pathlib import Path
from potential import potential, QUANTITY, evidence
from deck import scan,read,score,pages,xp,xml

def propose(path):
    return from_source(read(path))

def from_source(d):
    inventory=scan(d);out=[]
    for slide,name in zip(inventory['slides'],pages(d)):
        text=slide['text'];root=xml(d[name]);i=slide['slide']
        risk=[k for k in ('charts','tables','existing_timing','transition') if slide[k]]
        if xp(root,'.//*[local-name()="oMath" or local-name()="oleObj"]'):risk.append('formula_or_object')
        if root.get('show') in ('0','false'):risk.append('hidden')
        if QUANTITY.search(text):risk.append('quantitative')
        claims=evidence(text)
        if claims: risk.append('evidence')
        status=potential([],risk)
        out.append(dict(slide=i,title=text.split('\n')[0][:72],subjects=[],risks=risk,protect=status=='locked',
                        potential=status,protected_claims=claims,
                        ratings=None,reason='',suggestion='',style='',targets=[i],preserve='exact',
                        anchor='',change='',exit='',approved_edits=[]))
    return out

def brief(rows):
    seen=set();result=[]
    for row in rows:
        i=row['slide']
        if i in seen or not row.get('reason','').strip() or row.get('ratings') is None:raise ValueError(f'Review ratings and reason on {i}')
        seen.add(i)
        decision=score([row])[0]
        if decision['mode'] in ('scene','hybrid'):
            for key in ('anchor','change','exit'):
                if not row.get(key,'').strip():raise ValueError('Specify '+key+' for '+str(i))
        result.append({**decision,**{k:row.get(k) for k in ('anchor','change','exit','style','targets')}})
    return result
if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('source',type=Path)
    cli.add_argument('--brief',action='store_true')
    args=cli.parse_args()
    print(json.dumps(brief(json.loads(args.source.read_text(encoding='utf-8-sig'))) if args.brief else propose(args.source),ensure_ascii=False,indent=2))
