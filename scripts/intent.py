"""Start an existing-deck job in a fresh local directory. No network or source writes."""
import argparse
import json
import re
from pathlib import Path

MODES = ('repair','enhance','reimagine','cinematic')
CREATIVE = ('reimagine','cinematic')

def mode_for(request='', override=None):
    """Conservative hints on the user's instruction only. Agent resolves mixed requests."""
    if override is not None:
        if override not in MODES:
            raise ValueError('Unknown mode')
        return override
    text = request.strip().lower()
    if re.search(r'仅修复|只修|只改(?:错|字|第?\d+页的)|排错|修复错位|修正错别字|^(?:请)?修复|^fix\b|\b(?:fix only|only fix|typos? only|repair)\b', text):
        return 'repair'
    if re.search(r'轻度|微调|小幅美化|只(?:做|加|优化|改)?(?:排版|美化|淡入|动画)|(?:保持|保留|不改动?)(?:原有|原来|原)?(?:的)?(?:视觉|布局|版式|排版)|不要重构|不要动画|不要电影|仅调整排版|只做轻|仅美化|\b(?:light polish|keep (?:the )?layout|no redesign|no animation)\b', text):
        return 'enhance'
    if re.search(r'电影级|电影感|极致效果|沉浸式|cinematic|immersive', text):
        return 'cinematic'
    return 'reimagine'

def start(source, dest, request='', mode=None):
    from routes import detect
    from deck import scan, read
    from story import propose
    from plan import outline
    selected = mode_for(request, mode)
    rows = propose(source)
    direction = outline(rows, mode=selected)
    files = dict(mapping=rows, direction=direction, caps=detect(), inventory=scan(read(source)))
    dest.mkdir(parents=True, exist_ok=False)
    for key, value in files.items():
        (dest/(key+'.json')).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf8')
    return dict(mode=selected, focus=direction['focus'],
                locked=[r['slide'] for r in rows if r['protect']],
                next='Group pages by purpose in direction.json. Set focus only for deliberate scenes, or document no_focus_reason. Then run plan.py choose.'
                     if selected in CREATIVE else 'Limit edits to the requested scope.')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('dest',type=Path)
    parser.add_argument('--request',default='')
    parser.add_argument('--mode',choices=MODES)
    print(json.dumps(start(**vars(parser.parse_args())),ensure_ascii=False,indent=2))
