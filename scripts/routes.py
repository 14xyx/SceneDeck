"""Choose an available implementation for an editorial idea. No network, no installs."""
import argparse, importlib.util, json, shutil, subprocess, sys
from pathlib import Path

EFFECTS={
    'still':['keep'],
    'travel':['blender','three','video','morph'],
    'product':['glb','blender','three','video','morph'],
    'explode':['blender','three','morph','video'],
    'process':['blender','three','video','native','vector'],
    'time':['morph','native','video','vector'],
    'follow':['three','blender','video','vector'],
    'micro':['blender','three','video','morph'],
    'data':['native','vector','morph'],
    'story':['video','morph','blender','three','native'],
    'type':['native','morph','vector'],
    'explain':['native','vector','morph','video','blender','three'],
    'explore':['links','glb','native']
}
def executable(name,arguments):
    if not shutil.which(name):return False
    try:
        return subprocess.run([name,*arguments],timeout=12,stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0
    except (OSError,subprocess.TimeoutExpired):return False

def detect(confirm=(),without=()):
    tools=dict(pack=sys.version_info>=(3,10) and importlib.util.find_spec('lxml') is not None,
               blender=executable('blender',['--version']),
               ffprobe=executable('ffprobe',['-version']),
               h264=executable('ffmpeg','-nostdin -v error -f lavfi -i color=s=16x16:d=0.1 -frames:v 1 -c:v libx264 -pix_fmt yuv420p -f null -'.split()),
               pdf_render=executable('soffice',['--version']))
    for k in confirm:tools[k]=True
    for k in without:tools[k]=False
    media=tools['h264'] and tools['ffprobe']
    routes=['keep']
    if tools['pack']:
        routes+=['native','morph','links','glb']
        if tools.get('vector'):routes+=['vector']
        if media:
            routes+=['video']
            if tools.get('blender'):routes+=['blender']
            if tools.get('three'):routes+=['three']
    level=1
    if tools['pack']:
        level=2
        if media:level=3
        if 'blender' in routes or 'three' in routes:level=4
        if level==4 and tools.get('visual') and tools.get('powerpoint'):level=5
    return dict(level='L'+str(level),tools=tools,routes=routes,
                delivery='pptx' if tools['pack'] else 'brief',
                note='A detected binary is not a verified render or playback. Recheck the proposed route in a small proof.')

def route(idea,caps,constraints,section):
    kind=idea['effect']
    if kind not in EFFECTS and kind!='custom':raise ValueError('Unknown effect '+str(kind))
    choices=idea.get('routes',EFFECTS.get(kind))
    if not isinstance(choices,list) or not choices:raise ValueError('Supply candidate routes')
    if len(set(choices))!=len(choices):raise ValueError('Duplicate route')
    if kind=='custom' and not idea.get('implementation'):raise ValueError('Describe the custom implementation')
    if kind=='still' and choices!=['keep']:raise ValueError('The baseline keeps the original')
    if kind!='still' and 'keep' in choices:raise ValueError('Write a separate static baseline')
    reasons=[]
    if kind!='still' and caps['delivery']=='brief':
        return None,['No verified file writer. Retain concept in the brief.']
    if kind!='still' and constraints.get('fixed_count') and idea.get('extra_pages',0)>0:
        return None,['extra slides forbidden']
    if kind!='still' and idea.get('external_dependency') and constraints.get('offline',True):
        return None,['offline presentation required']
    for method in choices:
        if method not in set().union(*EFFECTS.values()):raise ValueError('Unknown route '+method)
        reason=None
        if kind!='custom' and method not in EFFECTS[kind]:reason='does not express this effect by default'
        elif method not in caps['routes']:reason='tools not confirmed'
        elif method in constraints.get('exclude',[]):reason='excluded by audience environment'
        elif method=='glb' and not idea.get('has_glb'):reason='needs a verified, self-contained GLB'
        elif method=='video' and not idea.get('has_video'):reason='needs an actual video'
        elif method=='morph' and len(section['pages'])+idea.get('extra_pages',0)<2:reason='needs two consecutive states'
        elif method=='links' and not idea.get('destinations'):reason='needs explicit destination slides'
        elif method in ('blender','three','video') and constraints.get('editable_only'):reason='pre-rendered media restricted'
        if not reason:return method,reasons
        reasons.append(method+' — '+reason)
    return None,reasons

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--confirm',nargs='*',choices=['powerpoint','visual','vector','three'],default=[])
    p.add_argument('--without',nargs='*',choices=['pack','blender','ffprobe','h264','pdf_render','powerpoint','visual','vector','three'],default=[])
    a=p.parse_args()
    print(json.dumps(detect(a.confirm,a.without),ensure_ascii=False,indent=2))
