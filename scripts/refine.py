"""Propose a bounded revision. Never overwrite an approved file or change source content."""
import argparse, copy, json
from pathlib import Path
from artboard import load
from plan import need

def propose(review,attempt,plate=None,scope=None):
    need(type(attempt)==int and attempt>=1,'Use a positive revision number')
    result=dict(based_on=review['sha256'],attempt=attempt,manual=review['repair'],pending=review['pending'],
                changed=[],rerender=[],action=review['action'])
    if review['status']!='repair':
        result['action']='collect_evidence' if review['pending'] else 'retain'
        return result,None
    axes={r['axis'] for r in review['repair']}
    if 'blocking' in axes:
        result['action']='correct_blockers'
        return result,None
    if attempt>2 or review['action'] in ('replace','redesign'):
        result['action']='redesign_from_brief'
        return result,None
    if plate is None or not axes.intersection({'motion','camera'}):return result,None
    affected={i for r in review['repair'] if r['axis'] in ('motion','camera') for i in r['where']}
    allowed=set(scope or [])
    need(allowed and allowed<=affected,'Select only reviewed problem pages via --pages')
    revision=copy.deepcopy(plate)
    start=revision.get('start',1)
    stops=revision['stops']
    need(all(start<=i<=start+2*len(stops)-2 for i in allowed),'Page outside this take')
    for j in range(1,len(stops)):
        move=start+2*j-1
        if not allowed.intersection({move-1,move,move+1}):continue
        stop=stops[j]
        gain=stop.get('camera_gain',1)
        new=round(gain*.55,4)
        if new!=gain:
            stop['camera_gain']=new
            result['changed'].append(dict(stop=stop['id'],field='camera_gain',before=gain,after=new))
            result['rerender'].append(move)
    if not result['changed']:return result,None
    from timeline import compile_take
    compile_take(revision)
    result['action']='preview_lower_camera_motion'
    return result,revision

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('review',type=Path);cli.add_argument('--attempt',type=int,required=True)
    cli.add_argument('--take',type=Path);cli.add_argument('--output',type=Path);cli.add_argument('--pages',nargs='+',type=int)
    a=cli.parse_args()
    if a.take and (not a.output or not a.pages):cli.error('Specify --pages and a new --output for a take revision')
    result,spec=propose(load(a.review),a.attempt,load(a.take) if a.take else None,a.pages)
    if spec:
        with a.output.open('x',encoding='utf8') as stream:json.dump(spec,stream,indent=2,ensure_ascii=False)
    print(json.dumps(result,ensure_ascii=False,indent=2))
