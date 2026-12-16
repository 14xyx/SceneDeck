"""Apply a selected art direction to a fresh shot spec without overriding explicit timings."""
import argparse, copy, json, math
from pathlib import Path
from plan import need
from artboard import load

# Key, fill, rim, bounce multipliers. These are creative starting points.
RIGS={'studio':[1,1,1,1],'daylight':[.91,1.42,.70,1.3],'amber':[.88,.56,1.27,.64],
      'night':[.39,.27,.86,.42],'bright':[1.16,1.56,.85,1.58],'edge':[.48,.51,1.68,.52],
      'portrait':[1.13,.23,.55,.43],'shafts':[1.03,.31,1.38,.25]}
BEATS={'feedback':(.10,.25),'text':(.30,.60),'build':(.50,1.),'product':(1.2,2.5),
       'travel':(2.,4.),'story':(4.,8.),'hold':(6.,15.)}
LAYERS=('environment','subject','camera','information','interaction')

def finite(x):return type(x) in (float,int) and math.isfinite(x)

def treatment(options,prefs):
    need(set(options)<={'rig','fstop','intensity','style','lens_mm','pace','ground','ambient'},'Unknown art parameter')
    t=dict(rig='studio',fstop=4.0,intensity=.75,style='E',pace=prefs['pace'],ambient=.65)
    if prefs['motion']=='expressive':t['intensity']=1.
    t.update(options)
    need(t['rig'] in RIGS and t['style'] in ('A','B','C','E'),'Invalid lighting rig or camera mode')
    need(t['pace'] in ('slow','standard','brisk'),'Unknown pace')
    for k,lo,hi in [('fstop',1,32),('intensity',0,1),('ambient',0,1),('lens_mm',12,240)]:
        if k in t:need(finite(t[k]) and lo<=t[k]<=hi,'Out of range '+k)
    if 'ground' in t:
        from artboard import color
        color(t['ground'])
    if prefs['motion']=='reduced':
        t['intensity']=min(.2,t['intensity']);t['ambient']=min(.2,t['ambient'])
    return t

def duration(kind,pace):
    lo,hi=BEATS[kind]
    return round(lo+(hi-lo)*{'slow':.78,'standard':.5,'brisk':.23}[pace],3)

def fov(mm):
    # 36 mm horizontal gate, cropped to 16:9. Export vertical FOV.
    need(finite(mm) and 12<=mm<=240,'Use 12–240 mm')
    return math.degrees(2*math.atan((36*9/16)/(2*mm)))

def apply(spec,choice):
    need(choice.get('chosen') and choice['status'] in ('ranked','compared','provisional'),'Resolve the comparison first')
    t=treatment(choice['treatment'],choice['preferences'])
    out=copy.deepcopy(spec)
    out['look']={k:t[k] for k in ('rig','fstop','ambient','ground') if k in t}
    out.setdefault('style',t['style'])
    out.setdefault('intensity',t['intensity'])
    if choice['preferences']['motion']=='reduced':out['intensity']=min(out['intensity'],.2)
    for i,k in enumerate(out['stops']):
        if 'lens_mm' in k:
            need('fov' not in k,'Choose lens_mm or fov, not both')
            k['fov']=fov(k.pop('lens_mm'))
        elif 'lens_mm' in t:k.setdefault('fov',fov(t['lens_mm']))
        k.setdefault('hold',duration('hold',t['pace']))
        if i:
            kind=k.get('beat',{'process':'story','material':'product','detail':'product','object':'product'}.get(k.get('subject'),'travel'))
            need(kind in ('travel','product','story'),'Invalid camera beat')
            k.setdefault('move',duration(kind,t['pace']))
        lead=k.get('lead','subject' if k.get('subject')=='process' else 'camera')
        need(lead in LAYERS,'Invalid lead layer')
        if i and lead=='subject':k.setdefault('camera_gain',.22)
    return out

def rhythm(spec,pace):
    warnings=[];beats=[]
    for i,stop in enumerate(spec['stops']):
        for key in (('move','hold') if i else ('hold',)):
            kind=('hold' if key=='hold' else stop.get('beat',{'process':'story','material':'product','detail':'product','object':'product'}.get(stop.get('subject'),'travel')))
            seconds=stop[key];lo,hi=BEATS[kind]
            beats.append({'id':stop['id'],'role':key,'seconds':seconds})
            if not lo<=seconds<=hi:warnings.append(f"{stop['id']} {key} outside {lo}–{hi} s, review intent")
    return dict(beats=beats,review=warnings,suggested_ms={k:round(1000*duration(k,pace)) for k in ('feedback','text','build')})

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ['take','choice','output']:p.add_argument(key,type=Path)
    a=p.parse_args()
    selected=load(a.choice)
    result=apply(load(a.take),selected)
    from timeline import compile_take
    compile_take(result)
    with a.output.open('x',encoding='utf8') as fp:json.dump(result,fp,indent=2,ensure_ascii=False)
    print(json.dumps(rhythm(result,selected['treatment']['pace']),ensure_ascii=False,indent=2))
