"""Evidence-based editorial review. Missing evidence stays pending, not a synthetic score."""
import argparse,hashlib,json
from pathlib import Path
WEIGHTS={'accuracy':20,'concept':15,'art':15,'motion':15,'model':10,'continuity':10,'interaction':5,'readability':5,'compatibility':5}
FIX={'accuracy':'source','concept':'direction','art':'art','motion':'render','model':'geometry',
     'continuity':'direction','interaction':'navigation','readability':'layout','compatibility':'package'}
FATAL=('wrong_content','broken_file','failed_media','bad_physics','obscured_text','dead_end')
def fresh():
    return {'checks':{name:dict(score=None,observation='',evidence=[]) for name in WEIGHTS},
            'critical':dict.fromkeys(FATAL,'unknown'),'playback':'untested','playback_record':'','exceptions':[]}
def assess(form,report,root,reel=None):
    repairs=[];pending=[];points=0;possible=0;missing=[]
    def file(name):
        if not isinstance(name,str) or not name:return False
        f=(root/name).resolve()
        return f.is_relative_to(root) and f.is_file() and f.stat().st_size>0
    def repair(stage,detail):
        repairs.append({'stage':stage,'issue':detail})
    for issue in report['repair']:repair('package',issue)
    pending.extend(report.get('creative_pending',[]))
    if 'inspection' in report:
        gate=report['inspection']
        pending.extend(gate['pending'])
        for finding in gate['issues']:
            pending.append('inspect slide '+str(finding['slide'])+' / '+finding['code'])
    facts=report['package']
    if not facts['compared_to_source']:pending.append('base comparison')
    if report.get('original_expected') and not report.get('original_checked'):pending.append('source comparison')
    if facts['videos']:
        if not reel:pending.append('media decode')
        else:
            for warning in reel.get('review',[]):repair('render',warning)
            checked={x.get('sha256') for x in reel.get('clips',[]) if x.get('frames',0)>0}
            if not report.get('video_sha256') or not set(report['video_sha256'])<=checked:
                pending.append('verify exact movies')
    for name in FATAL:
        state=form['critical'].get(name,'unknown')
        if state=='fail':repair('critical',name)
        elif state not in ('pass','na'):pending.append('critical/'+name)
        elif state=='na' and (name in ('wrong_content','broken_file','obscured_text') or
             (name=='failed_media' and facts['videos']) or (name=='dead_end' and facts['jumps'])):
            pending.append('required/'+name)
    for name,weight in WEIGHTS.items():
        row=form['checks'][name]
        score=row.get('score')
        comment=row.get('observation','').strip()
        if score=='na' and comment and name in ('motion','model','interaction'):
            active={'motion':facts['videos'] or report.get('native_slides'),
                    'model':facts['models'],'interaction':facts['jumps']}[name]
            if not active:continue
        possible+=weight
        evidence=row.get('evidence',[])
        if type(score)!=int or not 0<=score<=5 or not comment or not evidence or not all(file(e) for e in evidence):
            missing.append(name);pending.append('evidence/'+name)
            continue
        if name in ('art','readability') and not any(Path(e).suffix.lower() in ('.jpg','.jpeg','.png','.webp','.pdf') for e in evidence):
            missing.append(name);pending.append('visual/'+name)
            continue
        points+=weight*score/5
        if score<3:repair(FIX[name],comment)
    tested=form.get('playback')
    if tested=='failed':repair('playback','PowerPoint playback failed')
    if tested not in ('passed','failed','untested'):pending.append('playback status')
    if tested=='passed' and not file(form.get('playback_record')):pending.append('playback record')
    if tested=='untested':pending.append('PowerPoint playback not tested')
    for line in form.get('exceptions',[]):repair('manual',line)
    status='repair' if repairs else 'partial' if pending else 'reviewed'
    return dict(status=status,editorial_score=None if missing else round(100*points/possible,1),
                assessed_weight=possible,repair=repairs,pending=pending,playback=tested)

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('form',type=Path,nargs='?')
    cli.add_argument('--audit',type=Path);cli.add_argument('--reel',type=Path);cli.add_argument('--result',type=Path)
    cli.add_argument('--art',type=Path)
    a=cli.parse_args()
    if not a.form:
        print(json.dumps(fresh(),indent=2));raise SystemExit()
    if not a.audit or not a.result:cli.error('Supply --audit and --result')
    load=lambda f:json.loads(f.read_text(encoding='utf-8-sig'))
    report=load(a.audit)
    if report.get('sha256')!=hashlib.sha256(a.result.read_bytes()).hexdigest():
        cli.error('Audit is for another version. Run review again.')
    if 'inspection' in report:
        from qualitygate import verify
        verify(report['inspection'],a.audit.resolve().parent,report['sha256'])
    result=assess(load(a.form),report,a.form.resolve().parent,load(a.reel) if a.reel else None)
    if a.art:
        from critique import verify_report
        art=verify_report(load(a.art),report['sha256'],a.art.resolve().parent)
        result['visual_review']={k:art[k] for k in ['status','grade','score','target']}
        if art['status']=='repair':
            result['repair'].extend(dict(stage='art/'+r['axis'],issue=r['action']) for r in art['repair'])
        result['pending'].extend('visual/'+v for v in art['pending'])
    elif report.get('art_required'):
        result['pending'].append('missing visual review')
    result['status']='repair' if result['repair'] else 'partial' if result['pending'] else 'reviewed'
    print(json.dumps(result,ensure_ascii=False,indent=2))
    raise SystemExit({'reviewed':0,'repair':1,'partial':2}[result['status']])
