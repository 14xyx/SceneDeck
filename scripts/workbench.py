"""Build or patch a local presentation, pack interaction, and audit the delivered file."""
import argparse, copy, hashlib, json, math, re, shutil, subprocess, tempfile, zipfile
from io import BytesIO
from pathlib import Path
from lxml import etree as E
from deck import read, scan, pages, check, dump, xml, xp, q, validate, pack, rp
from review import audit

def load(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))

def local(root, f):
    p=(root/f).resolve()
    check(not Path(f).is_absolute() and p.is_relative_to(root) and p.is_file(),'Expected a local project asset: '+str(f))
    return p

def rgb(code):
    check(isinstance(code,str) and re.fullmatch('#?[0-9a-fA-F]{6}',code),'Expected #RRGGBB')
    return code.lstrip('#').upper()

def number(v):
    return type(v) in (float,int) and math.isfinite(v)

def rect(box, size):
    check(len(box)==4 and all(number(x) for x in box),'Use four finite normalized coordinates')
    x,y,w,h=box
    check(0<=x<x+w<=1.0000001 and 0<=y<y+h<=1.0000001,'Object outside slide')
    result=[round(v*limit) for v,limit in zip(box,size*2)]
    check(min(result[2:])>0,'Object too small')
    return result

def shape(sl,target):
    key='id' if type(target)==int else 'name'
    hits=[n.getparent().getparent() for n in xp(sl,'p:cSld/p:spTree/*/*/p:cNvPr') if n.get(key)==str(target)]
    check(len(hits)==1,'Need one matching object: '+str(target))
    return hits[0]

def transform(obj):
    found=xp(obj,'p:spPr/a:xfrm|p:xfrm|p:grpSpPr/a:xfrm')
    check(len(found)==1,'Inherited placeholder has no explicit position')
    tr=found[0]
    check(tr.get('rot','0')=='0','Use the original editor for rotated targets')
    off,ext=tr.find(q('a:off')),tr.find(q('a:ext'))
    check(off is not None and ext is not None,'Missing geometry')
    return off,ext

def read_box(obj):
    a,b=transform(obj)
    return [int(a.get('x')),int(a.get('y')),int(b.get('cx')),int(b.get('cy'))]

def move(obj,box,size):
    x,y,w,h=rect(box,size)
    off,ext=transform(obj)
    if obj.tag==q('p:pic'):
        check(abs(w/h/(int(ext.get('cx'))/int(ext.get('cy')))-1)<.005,'Resizing would stretch image')
    if obj.tag==q('p:graphicFrame') and xp(obj,'.//a:tbl'):
        check([w,h]==read_box(obj)[2:],'Resize a table via its rows and columns')
    off.attrib.update({'x':str(x),'y':str(y)})
    ext.attrib.update({'cx':str(w),'cy':str(h)})

def align(sl,item,size):
    names=item['shapes']
    check(len(names)>=2,'Supply at least two objects')
    objs=[shape(sl,name) for name in names]
    check(len(set(objs))==len(objs),'Duplicate alignment target')
    boxes=[read_box(o) for o in objs]
    mode=item['mode']
    modes={'left':(0,0),'center':(0,.5),'right':(0,1),'top':(1,0),'middle':(1,.5),'bottom':(1,1)}
    if mode in ('space-x','space-y'):
        a=int(mode=='space-y')
        ordered=sorted(boxes,key=lambda b:b[a])
        lo=ordered[0][a];hi=ordered[-1][a]+ordered[-1][a+2]
        gap=(hi-lo-sum(b[a+2] for b in ordered))/(len(ordered)-1)
        check(gap>=0,'Cannot distribute without overlap')
        for b in ordered:
            b[a]=round(lo);lo+=gap+b[a+2]
    else:
        check(mode in modes,'Unsupported alignment')
        a,portion=modes[mode]
        anchor=boxes[0][a]+boxes[0][a+2]*portion
        for b in boxes:b[a]=round(anchor-b[a+2]*portion)
    for obj,b in zip(objs,boxes):move(obj,[v/s for v,s in zip(b,size*2)],size)

def style_text(obj,change):
    check(obj.tag==q('p:sp') and not xp(obj,'.//a:fld|.//a:hlinkClick'),'Use plain, unlinked text')
    runs=xp(obj,'p:txBody/a:p/a:r')
    check(runs,'No text runs')
    if 'text' in change:
        check(len(runs)==1 and len(xp(obj,'p:txBody/a:p'))==1 and not xp(obj,'.//a:br'),
              'Preserve mixed formatting. Only replace single-run text.')
        node=runs[0].find(q('a:t'))
        check('expect' in change and node.text==change['expect'],'Text did not match the expected source')
        check(isinstance(change['text'],str) and '\n' not in change['text'],'Use a single line')
        node.text=change['text']
    if not set(change).intersection({'font','pt','color','bold'}):return
    for run in runs:
        pr=run.find(q('a:rPr'))
        if pr is None:
            pr=E.Element(q('a:rPr'));run.insert(0,pr)
        if 'pt' in change:
            check(number(change['pt']) and 1<=change['pt']<=400,'Bad font size')
            pr.set('sz',str(round(change['pt']*100)))
        if 'bold' in change:
            check(type(change['bold'])==bool,'bold must be boolean')
            pr.set('b',str(int(change['bold'])))
        if 'color' in change:
            for c in xp(pr,'a:solidFill|a:noFill|a:gradFill|a:pattFill|a:blipFill|a:grpFill'):pr.remove(c)
            fill=E.Element(q('a:solidFill'));E.SubElement(fill,q('a:srgbClr'),val=rgb(change['color']))
            pr.insert(int(pr.find(q('a:ln')) is not None),fill)
        if 'font' in change:
            for tag in ('latin','ea'):
                child=pr.find(q('a:'+tag))
                if child is None:
                    child=E.Element(q('a:'+tag))
                    last={'latin':['ea','cs','sym','rtl','extLst'],'ea':['cs','sym','rtl','extLst']}[tag]
                    pr.insert(next((i for i,o in enumerate(pr) if E.QName(o).localname in last),len(pr)),child)
                child.set('typeface',change['font'])

def patch(source,jobs,locked):
    parts=read(source)
    check(not any(k.startswith('_xmlsignatures/') or 'vbaproject' in k.lower() for k in parts),'Signed or macro-enabled source')
    order=pages(parts);sz=xp(xml(parts['ppt/presentation.xml']),'p:sldSz')[0]
    size=[int(sz.get(key)) for key in ('cx','cy')]
    for job in jobs:
        i=job['slide']
        check(type(i)==int and 1<=i<=len(order) and i not in locked,'Invalid or locked page')
        check(not set(job).intersection({'objects','notes','background'}),'Do not replace source pages. Use edits or align.')
        if not job.get('edits') and not job.get('align'):continue
        f=order[i-1];sl=xml(parts[f])
        for edit in job.get('edits',[]):
            check(set(edit)<={'shape','box','text','expect','font','pt','color','bold'},'Unknown edit field')
            obj=shape(sl,edit['shape'])
            if 'box' in edit:move(obj,edit['box'],size)
            if set(edit)-{'shape','box'}:style_text(obj,edit)
        for rule in job.get('align',[]):align(sl,rule,size)
        parts[f]=dump(sl)
    return parts

def compose(spec,root):
    from pptx import Presentation
    from pptx.util import Pt
    from pptx.dml.color import RGBColor
    from pptx.enum.text import MSO_ANCHOR,PP_ALIGN,MSO_AUTO_SIZE
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE
    from PIL import Image
    doc=Presentation()
    doc.slide_width=12192000;doc.slide_height=6858000
    size=[doc.slide_width,doc.slide_height]
    def col(code):return RGBColor.from_string(rgb(code))
    def text(frame,body,obj):
        check(isinstance(body,str) and body.strip(),'Supply visible text')
        frame.clear();frame.word_wrap=True;frame.auto_size=MSO_AUTO_SIZE.NONE
        frame.margin_top=frame.margin_left=frame.margin_right=frame.margin_bottom=0
        frame.vertical_anchor=MSO_ANCHOR.MIDDLE
        for j,line in enumerate(body.split('\n')):
            p=frame.add_paragraph() if j else frame.paragraphs[0]
            p.alignment={'left':PP_ALIGN.LEFT,'center':PP_ALIGN.CENTER,'right':PP_ALIGN.RIGHT}[obj.get('align','left')]
            p.space_before=p.space_after=Pt(0)
            run=p.add_run();run.text=line
            run.font.size=Pt(obj.get('pt',20));run.font.bold=obj.get('bold',False)
            run.font.name=obj.get('font',spec.get('font','Aptos'))
            run.font.color.rgb=col(obj.get('color',spec.get('ink','#192533')))
            E.SubElement(run._r.get_or_add_rPr(),q('a:ea'),typeface=obj.get('east_asian',spec.get('east_asian','Microsoft YaHei')))
    for i,job in enumerate(spec['slides'],1):
        check(job['slide']==i and not set(job).intersection({'edits','align'}),'New slide numbers must be contiguous. Use objects.')
        sl=doc.slides.add_slide(doc.slide_layouts[6])
        bg=sl.background.fill;bg.solid();bg.fore_color.rgb=col(job.get('background',spec.get('background','#FFFFFF')))
        check(job.get('objects'),'Provide at least one object')
        names=set()
        for item in job['objects']:
            name=item['name'];kind=item.get('kind','text')
            check(isinstance(name,str) and name.strip() and name not in names,'Duplicate or blank object name')
            names.add(name)
            box=rect(item['box'],size)
            if kind=='text':
                o=sl.shapes.add_textbox(*box);text(o.text_frame,item['text'],item)
            elif kind=='image':
                path=local(root,item['file'])
                with Image.open(path) as im:
                    check(im.format in ('PNG','JPEG'),'Supply PNG or JPEG')
                    ratio=im.width/im.height
                x,y,w,h=box
                if item.get('fit','contain')=='contain':
                    cw=min(w,round(h*ratio));ch=min(h,round(w/ratio))
                    box=[x+(w-cw)//2,y+(h-ch)//2,cw,ch]
                else:check(item['fit']=='cover','Unknown fit')
                o=sl.shapes.add_picture(str(path),*box)
                if item.get('fit')=='cover':
                    if ratio>w/h:o.crop_left=o.crop_right=(1-w/h/ratio)/2
                    else:o.crop_top=o.crop_bottom=(1-ratio*h/w)/2
            elif kind=='table':
                rows=item['rows']
                check(rows and rows[0] and all(len(row)==len(rows[0]) for row in rows),'Ragged table')
                o=sl.shapes.add_table(len(rows),len(rows[0]),*box)
                for r,row in enumerate(rows):
                    for c,value in enumerate(row):
                        cell=o.table.cell(r,c)
                        cell.text=str(value)
                        cell.fill.solid()
                        cell.fill.fore_color.rgb=col('#153F47' if r==0 else ('#F0F5F4' if r%2 else '#E1ECEA'))
                        for par in cell.text_frame.paragraphs:
                            for run in par.runs:
                                run.font.size=Pt(item.get('pt',16));run.font.bold=r==0
                                run.font.color.rgb=col('#FFFFFF' if r==0 else '#19353C')
            elif kind=='chart':
                categories=item['categories'];data=CategoryChartData();data.categories=categories
                check(categories and item['series'],'Supply chart data')
                for series in item['series']:
                    values=series['values']
                    check(len(values)==len(categories) and all(number(x) for x in values),'Chart categories and values do not match')
                    data.add_series(series['name'],values)
                ct={'line':XL_CHART_TYPE.LINE_MARKERS,'column':XL_CHART_TYPE.COLUMN_CLUSTERED,'bar':XL_CHART_TYPE.BAR_CLUSTERED}[item['chart']]
                o=sl.shapes.add_chart(ct,*box,data)
                o.chart.has_legend=len(item['series'])>1
                o.chart.has_title=False
                if 'series_colors' in item:
                    check(len(item['series_colors'])==len(item['series']),'Need one color per series')
                    for serie,color in zip(o.chart.series,item['series_colors']):
                        if item['chart']=='line':serie.format.line.color.rgb=col(color)
                        else:
                            serie.format.fill.solid()
                            serie.format.fill.fore_color.rgb=col(color)
            else:raise ValueError('Unknown object type '+kind)
            o.name=name
        if job.get('notes'):sl.notes_slide.notes_text_frame.text=job['notes']
    blob=BytesIO();doc.save(blob);blob.seek(0)
    return read(blob)

def inspect_layout(parts):
    info=scan(parts);width,height=info['canvas_px'];findings=[]
    for page in info['slides']:
        seen=[]
        for node in page['objects']:
            box=node.get('xywh')
            if not box:continue
            x,y,w,h=box;label=node['name']
            if x<-.5 or y<-.5 or x+w>width+.5 or y+h>height+.5:
                findings.append([page['slide'],'outside',label])
            if not node['text'] or w*h==0:continue
            for other,(u,v,a,b) in seen:
                overlap=max(0,min(x+w,u+a)-max(x,u))*max(0,min(y+h,v+b)-max(y,v))
                if overlap>.03*min(w*h,a*b):findings.append([page['slide'],'inspect_text_overlap',label,other])
            seen.append((label,box))
    return findings

def proof(file,out):
    check(shutil.which('soffice') and shutil.which('pdftoppm'),'Install LibreOffice and Poppler to request --proof')
    with tempfile.TemporaryDirectory() as temp:
        profile=(Path(temp)/'profile').as_uri()
        subprocess.run(['soffice','-env:UserInstallation='+profile,'--headless','--convert-to','pdf','--outdir',str(out),str(file)],
                       check=True,timeout=120,stdout=subprocess.PIPE)
    subprocess.run(['pdftoppm','-scale-to','1280','-png',str(out/'result.pdf'),str(out/'page')],check=True,timeout=120)
    return sorted(p.name for p in out.glob('page-*.png'))

def write(path,obj):
    with path.open('x',encoding='utf8') as f:json.dump(obj,f,ensure_ascii=False,indent=2)

def build(config,dest,preview=False):
    spec=load(config);root=config.resolve().parent
    check(not dest.exists(),'Use a new output folder')
    jobs=spec['slides']
    check(jobs and len(set(j['slide'] for j in jobs))==len(jobs),'One job per slide')
    locked=spec.get('locked',[])
    source=local(root,spec['source']) if 'source' in spec else None
    check(not locked or source,'Locks refer to existing pages only')
    if source:
        check(source.suffix.lower()=='.pptx','Use .pptx')
        if spec.get('source_sha256'):
            check(hashlib.sha256(source.read_bytes()).hexdigest()==spec['source_sha256'],'Changed source')
        data=patch(source,jobs,locked)
    else:data=compose(spec,root)
    total=len(pages(data))
    check(all(type(i)==int and 1<=i<=total for i in locked),'Invalid lock')
    validate(data,offline=True)
    plan=dict(slides=[],offline=True,original_expected=bool(source))
    if 'navigation' in spec:plan['navigation']=spec['navigation']
    if 'art_required' in spec:plan['art_required']=spec['art_required']
    media={}
    for job in jobs:
        change={k:copy.deepcopy(v) for k,v in job.items() if k not in ('objects','notes','background','align','edits')}
        for asset in change.get('assets',[]):
            path=local(root,asset['file'])
            key='media/'+hashlib.sha256(path.read_bytes()).hexdigest()+path.suffix.lower()
            media[key]=path;asset['file']=key
        plan['slides'].append(change)
    dest.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        out=Path(temp)/'package';out.mkdir()
        for k,v in media.items():
            (out/k).parent.mkdir(exist_ok=True)
            shutil.copyfile(v,out/k)
        base=out/'base.pptx';end=out/'result.pptx'
        with zipfile.ZipFile(base,'x',compression=zipfile.ZIP_DEFLATED) as z:
            for k,v in data.items():z.writestr(k,v)
        write(out/'delivery.json',plan)
        pack(base,out/'delivery.json',end)
        final=read(end)
        facts,issues=audit(final,plan,out,data)
        check(not issues,'Check delivery: '+str(issues))
        if source:
            orig=read(source)
            intended={pages(orig)[j['slide']-1] for j in jobs}
            allowed=intended|{rp(f) for f in intended}|{'[Content_Types].xml'}
            changed=[f for f in orig if f not in allowed and orig[f]!=final.get(f)]
            check(not changed,'Unselected parts changed: '+str(changed))
        findings=inspect_layout(final)
        images=proof(end,out) if preview else []
        if preview:check(len(images)==total,'Incomplete page renders')
        report=dict(mode='patch' if source else 'compose',package=facts,layout_review=findings,
                    unchanged_unselected_parts=bool(source),previews=images,
                    sha256=hashlib.sha256(end.read_bytes()).hexdigest(),powerpoint_playback='untested')
        write(out/'build.json',report)
        write(out/'inventory.json',scan(final))
        check(not dest.exists(),'Destination created during build')
        out.rename(dest)
    return report

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('spec',type=Path);cli.add_argument('out',type=Path)
    cli.add_argument('--proof',action='store_true')
    args=cli.parse_args()
    try:print(json.dumps(build(args.spec,args.out.resolve(),args.proof),ensure_ascii=False,indent=2))
    except (KeyError,ValueError,OSError,subprocess.SubprocessError) as e:cli.error(str(e))
