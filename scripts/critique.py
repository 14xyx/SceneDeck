"""Independent art review. Measurements and human/agent judgements are deliberately separate."""
import argparse, json
from pathlib import Path
from artboard import digest, load, visual_file, fingerprint
from plan import need
WEIGHTS={'composition':12,'color':10,'model':13,'material':12,'type':10,
         'motion':12,'camera':10,'originality':10,'coherence':6,'finish':5}
FIX={
'composition':'改变物件占比或视线入口，再看缩略图和最挤的一帧。',
'color':'调整明暗分组、主辅色比例，复查强调色和背景冲突。',
'model':'先修轮廓、尺度和连接处，检查正常距离与放大视角。',
'material':'调整粗糙度、接触阴影、主光角度，保留高光中的细节。',
'type':'缩短行长、调整层级或移动文字，检查动效中最亮一帧。',
'motion':'分开主体动作与环境循环，复查接触点及起停速度。',
'camera':'降低次级运镜，校正视线与焦点，复核首、中、尾。',
'originality':'保留信息任务，另做一种构图和叙事动作并排比较。',
'coherence':'对照相邻章节，统一尺度、方向和符号含义。',
'finish':'检查边缘、对齐、透明层和纹理，修正后查看投影尺寸。'}
QUESTIONS=('first_attention','without_text','template_signs','weak_surface','unneeded_motion',
           'alternative','weakest','best','release_decision')
def fresh(audit,choice=None):
    return dict(sha256=audit['sha256'],selection=fingerprint(choice) if choice else None,
                reviewer='separate_pass',observations={k:'' for k in QUESTIONS},
                evidence={},checks={k:dict(score=None,observation='',refs=[],fix='') for k in WEIGHTS},
                blockers=[],recheck={})

def grade(score):
    return next(mark for cut,mark in [(95,'S'),(90,'A'),(85,'B'),(75,'C'),(60,'D'),(0,'F')] if score>=cut)

def notes(s):return isinstance(s,str) and bool(s.strip())

def assess(form,audit,root,choice=None,prior=None):
    need(form['sha256']==audit['sha256'],'Critique belongs to another file')
    need(form.get('selection')==(fingerprint(choice) if choice else None),'Selection changed, review again')
    need(form['reviewer'] in ('separate_pass','independent'),'Identify review method')
    facts=audit['package'];count=facts['slides']
    pending=[];repair=[];assets={};coverage=set()
    if choice and not choice.get('chosen'):pending.append('choose a viable visual direction')
    if choice and choice.get('mode')!='proof':pending.append('visual comparison was not rendered')
    for k in QUESTIONS:
        if not notes(form['observations'].get(k)):pending.append('observation/'+k)
    for key,item in form['evidence'].items():
        i=item['page']
        need(type(i)==int and 1<=i<=count,'Out of range proof page')
        need(item['kind'] in ('image','video'),'Use image or video')
        video=item['kind']=='video'
        if video:need(notes(item.get('time')),'Identify time or frame range')
        h=visual_file(root,item['file'],video)
        if item.get('sha256') and h!=item['sha256']:raise ValueError('Evidence changed: '+key)
        assets[key]=dict(page=i,sha256=h,kind=item['kind'],time=item.get('time'),file=item['file'])
        if not video:coverage.add(i)
    if coverage!=set(range(1,count+1)):pending.append('missing page images '+str(sorted(set(range(1,count+1))-coverage)))
    required_motion=bool(facts['videos'] or audit.get('native_slides'))
    na={'material','camera','model','motion'}
    if facts['models']:na-=set(('material','model'))
    if required_motion:na.discard('motion')
    total=0;weight=0;absent=[];subscores={}
    for k,w in WEIGHTS.items():
        item=form['checks'][k];s=item.get('score');comment=item.get('observation')
        if s=='na' and k in na and notes(comment):continue
        weight+=w
        refs=item.get('refs',[])
        if (type(s)!=int or not 0<=s<=10 or not notes(comment) or not refs or
            any(r not in assets for r in refs)):
            absent.append(k);continue
        if k in ('motion','camera') and required_motion:
            if not any(assets[r]['kind']=='video' for r in refs):absent.append(k);continue
        elif not any(assets[r]['kind']=='image' for r in refs):
            absent.append(k);continue
        total+=s*w
        subscores[k]=s
        if s<9:
            repair.append(dict(axis=k,priority=10-s,where=sorted(set(assets[r]['page'] for r in refs)),
                               observed=comment,action=item.get('fix') or FIX[k]))
    if absent:pending.append('missing scores or evidence '+','.join(absent))
    score=None if absent else round(10*total/weight,4)
    issues=audit.get('repair',[])+form.get('blockers',[])
    for issue in issues:
        need(notes(issue),'Describe the blocker')
        repair.append(dict(axis='blocking',priority=11,where=[],observed=issue,action='先修复阻塞项，再比较同一位置。'))
    if prior:
        need(prior['sha256']!=audit['sha256'],'Recheck requires a revised artifact')
        for axis in {r['axis'] for r in prior['repair']}:
            check=form.get('recheck',{}).get(axis,{})
            keys=check.get('refs',[])
            if not notes(check.get('observation')) or not keys or any(k not in assets for k in keys):
                pending.append('before/after comparison for '+axis)
    repair.sort(key=lambda row:-row['priority'])
    below=any(v<6 for v in subscores.values())
    if score is not None and score>=90 and not below and not issues:
        repair=[]  # Minor reservations remain in the visual review, not mandatory work.
    status='repair' if issues or below or (score is not None and score<90) else 'partial' if pending else 'target_met'
    if pending or issues or below:mark=None
    else:mark=grade(score)
    action={'F':'replace','D':'redesign','C':'major','B':'polish','A':'retain','S':'retain'}.get(mark,'inspect')
    if below and score is not None and score<75:action='redesign'
    return dict(sha256=audit['sha256'],status=status,grade=mark,score=score if not pending else None,
                target=90,action=action,subscores=subscores,applicable_weight=weight,
                repair=repair,pending=pending,evidence=assets,selection=form.get('selection'),
                reviewer=form['reviewer'],observations=form['observations'],checks=form['checks'],
                recheck=form.get('recheck',{}),previous=prior['sha256'] if prior else None)

def verify_report(review,result_hash,root):
    need(review['sha256']==result_hash,'Wrong art review version')
    for item in review['evidence'].values():
        need(visual_file(root,item['file'],item['kind']=='video')==item['sha256'],'Stale visual evidence')
    return review

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('audit',type=Path)
    for k in ['choice','form','result','prior']:p.add_argument('--'+k,type=Path)
    a=p.parse_args()
    audit=load(a.audit);choice=load(a.choice) if a.choice else None
    if not a.form:
        print(json.dumps(fresh(audit,choice),indent=2));raise SystemExit()
    if not a.result or digest(a.result)!=audit['sha256']:p.error('Supply the same --result as review.py')
    out=assess(load(a.form),audit,a.form.resolve().parent,choice,load(a.prior) if a.prior else None)
    print(json.dumps(out,ensure_ascii=False,indent=2))
    raise SystemExit({'target_met':0,'repair':1,'partial':2}[out['status']])
