"""SceneDeck 2.0 • inspect and extend standard Transitional PPTX. Never overwrite input."""
import argparse, copy, hashlib, json, posixpath as pos, shutil
import struct, sys, zipfile
from pathlib import Path
from urllib.parse import unquote

def doctor():
    import importlib.util
    return dict(python=sys.version.split()[0],lxml=bool(importlib.util.find_spec("lxml")),
                **{k:shutil.which(k) for k in ("blender","ffmpeg","ffprobe","soffice")})

if __name__=='__main__' and sys.argv[1:]==['doctor']:
    print(json.dumps(doctor(),indent=2));sys.exit()
from lxml import etree as E
import native
R='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
M='http://schemas.microsoft.com/office/drawing/2017/model3d'
NS=dict(p='http://schemas.openxmlformats.org/presentationml/2006/main',
        a='http://schemas.openxmlformats.org/drawingml/2006/main',r=R,
        rel='http://schemas.openxmlformats.org/package/2006/relationships',
        mc='http://schemas.openxmlformats.org/markup-compatibility/2006',
        p14='http://schemas.microsoft.com/office/powerpoint/2010/main',am3d=M)
def q(k):
    prefix,tag=k.split(':')
    return '{'+NS[prefix]+'}'+tag
def sub(o,k,**attrs):
    return E.SubElement(o,q(k),{q(a) if ':' in a else a:str(v) for a,v in attrs.items()})
def xp(o,s):return o.xpath(s,namespaces=NS)
def check(ok,msg):
    if not ok:raise ValueError(msg)
def xml(b):
    check(b'<!DOCTYPE' not in b.upper(),'Unexpected XML doctype')
    return E.fromstring(b,E.XMLParser(resolve_entities=False,no_network=True))
def dump(o):return E.tostring(o,xml_declaration=True,encoding='UTF-8',standalone=True)
def rp(path):return pos.join(pos.dirname(path),'_rels',pos.basename(path)+'.rels')
def resolve(path,target):return pos.normpath(pos.join(pos.dirname(path),unquote(target.split('#')[0]))).lstrip('/')
def read(path):
    with zipfile.ZipFile(path) as z:
        files=z.infolist()
        check(len(files)<25000 and sum(x.file_size for x in files)<1024**3,'PPTX exceeds local inspection limit')
        check(len(set(z.namelist()))==len(files),'Duplicate package parts')
        data={p.filename:z.read(p) for p in files}
    check('ppt/presentation.xml' in data,'Expected a PPTX')
    return data
def rels(d,p):
    return {a.get('Id'):resolve(p,a.get('Target')) for a in xml(d[rp(p)]) if a.get('TargetMode')!='External'} if rp(p) in d else {}
def pages(d):
    f='ppt/presentation.xml';r=rels(d,f)
    out=[r[k] for k in xp(xml(d[f]),'p:sldIdLst/p:sldId/@r:id')]
    check(out,'Need Transitional PowerPoint slides')
    return out
def words(o):return '\n'.join(''.join(xp(t,'.//a:t/text()')) for t in xp(o,'.//a:p')).strip()
def textdata(sl):
    return '\n'.join(words(o) for o in xp(sl,'.//p:sp|.//a:tbl') if words(o))
def bounds(el):
    tr=xp(el,'p:spPr/a:xfrm|p:xfrm|p:grpSpPr/a:xfrm')
    if not tr:return None
    v=[v for path in ['a:off/@x','a:off/@y','a:ext/@cx','a:ext/@cy'] for v in xp(tr[0],path)]
    if len(v)!=4:return None
    return [round(int(t)/9525,2) for t in v]
def scan(d):
    sz=xp(xml(d['ppt/presentation.xml']),'p:sldSz')[0]
    out={'canvas_px':[int(sz.get(a))/9525 for a in ('cx','cy')],'slides':[]}
    for i,f in enumerate(pages(d),1):
        s=xml(d[f]);t=textdata(s);r=rels(d,f)
        notes=next((words(xml(d[v])) for v in r.values() if v.startswith('ppt/notesSlides/')),'')
        shapes=[]
        for o in xp(s,'p:cSld/p:spTree/*'):
            ids=xp(o,'./*/p:cNvPr')
            if ids:shapes.append(dict(id=ids[0].get('id'),name=ids[0].get('name'),kind=E.QName(o).localname,
                xywh=bounds(o),text=words(o)[:90]))
        out['slides'].append(dict(slide=i,part=f,text=t,notes=notes,objects=shapes,
            existing_timing=bool(xp(s,'.//p:timing')),transition=bool(xp(s,'.//p:transition')),tables=len(xp(s,'.//a:tbl')),charts=sum('charts/' in x for x in r.values()),
            media=[x for x in r.values() if 'media/' in x]))
    return out
def score(slides):
    results=[]
    for s in slides:
        nums=s['ratings']
        check(len(nums)==5 and all(type(v)==int and 0<=v<=5 for v in nums),'Expected five integer ratings from 0 to 5')
        pts=sum(v*w for v,w in zip(nums,[5,5,4,3,3]))
        mode='flat' if nums[-1]<=1 or s.get('protect') or pts<40 else 'accent' if pts<60 else 'hybrid' if pts<80 else 'scene'
        results.append(dict(slide=s['slide'],score=pts,mode=mode,reason=s.get('reason','')))
    return results
def glb(b):
    check(len(b)>20 and struct.unpack_from('<4sII',b)==(b'glTF',2,len(b)) and b[16:20]==b'JSON','Invalid GLB 2')
    j=json.loads(b[20:20+struct.unpack_from('<I',b,12)[0]])
    check(j.get('meshes') and not any('uri' in item for k in ('buffers','images') for item in j.get(k,[])),'Use a self-contained GLB with meshes')
def media(d,data,ext,mime):
    part='ppt/media/scenedeck-'+hashlib.sha256(data).hexdigest()[:20]+'.'+ext
    d[part]=data;ct=xml(d['[Content_Types].xml'])
    if not any(e.get('Extension','').lower()==ext and e.get('ContentType')==mime for e in ct):
        if not any(e.get('PartName')=='/'+part for e in ct):
            E.SubElement(ct,ct.tag.replace('Types','Override'),PartName='/'+part,ContentType=mime)
    d['[Content_Types].xml']=dump(ct)
    return part
def model(pic,rid,opt):
    props=xp(pic,'p:nvPicPr/p:cNvPr')[0]
    transform=xp(pic,'p:spPr/a:xfrm')[0]
    ext=transform.find(q('a:ext'))
    ac=E.Element(q('mc:AlternateContent'),nsmap={'mc':NS['mc'],'am3d':M})
    frame=sub(sub(ac,'mc:Choice',Requires='am3d'),'p:graphicFrame')
    nv=sub(frame,'p:nvGraphicFramePr');nv.append(copy.deepcopy(props))
    sub(sub(nv,'p:cNvGraphicFramePr'),'a:graphicFrameLocks',noGrp=1);sub(nv,'p:nvPr')
    tr=copy.deepcopy(transform);tr.tag=q('p:xfrm');frame.append(tr)
    node=sub(sub(sub(frame,'a:graphic'),'a:graphicData',uri=M),'am3d:model3d',**{'r:embed':rid})
    sp=sub(node,'am3d:spPr');local=copy.deepcopy(transform)
    local.find(q('a:off')).attrib.update({'x':'0','y':'0'});sp.append(local)
    sub(sub(sp,'a:prstGeom',prst='rect'),'a:avLst')
    cam=sub(node,'am3d:camera')
    distance=float(opt.get('distance',1.7))
    check(.1<distance<50,'Invalid camera distance')
    sub(cam,'am3d:pos',x=0,y=0,z=round(36000000*distance))
    sub(cam,'am3d:up',dx=0,dy=36000000,dz=0);sub(cam,'am3d:lookAt',x=0,y=0,z=0)
    sub(cam,'am3d:perspective',fov=2700000)
    tr=sub(node,'am3d:trans');sub(tr,'am3d:meterPerModelUnit',n=1000000,d=1000000)
    sub(tr,'am3d:preTrans',dx=0,dy=0,dz=0)
    scale=sub(tr,'am3d:scale')
    for k in 'xyz':sub(scale,'am3d:s'+k,n=1000000,d=1000000)
    angles=opt.get('rotate',[0,0,0])
    check(len(angles)==3 and all(-360<=x<=360 for x in angles),'Invalid rotation')
    sub(tr,'am3d:rot',**{'a'+k:round(x*60000) for k,x in zip('xyz',angles)})
    sub(tr,'am3d:postTrans',dx=0,dy=0,dz=0)
    raster=sub(node,'am3d:raster',rName='Office3DRenderer',rVer='16.0.8326')
    sub(raster,'am3d:blip',**{'r:embed':xp(pic,'p:blipFill/a:blip/@r:embed')[0]})
    sub(node,'am3d:objViewport',viewportSz=ext.get('cy'))
    ambient=sub(node,'am3d:ambientLight')
    sub(sub(ambient,'am3d:clr'),'a:srgbClr',val='FFFFFF')
    sub(ambient,'am3d:illuminance',n=1,d=2)
    for x,y,z,intensity in [(-2,3,3,52),(3,1,2,22),(1,3,-2,35)]:
        light=sub(node,'am3d:ptLight',rad=3600000)
        sub(sub(light,'am3d:clr'),'a:srgbClr',val='FFFFFF')
        sub(light,'am3d:intensity',n=intensity,d=1)
        sub(light,'am3d:pos',x=x*36000000,y=y*36000000,z=z*36000000)
    sub(ac,'mc:Fallback').append(copy.deepcopy(pic));pic.getparent().replace(pic,ac)
def movie(sl,pic,v,m,opt):
    check(not xp(sl,'p:timing|.//mc:Choice/p:timing'),'Existing timing: use a new untimed slide or a custom merge')
    pr=xp(pic,'p:nvPicPr/p:cNvPr')[0]
    # Some PDF exporters omit video posters. A separate first frame sits below the video.
    if opt.get('underlay',True):
        still=copy.deepcopy(pic)
        name=xp(still,'p:nvPicPr/p:cNvPr')[0]
        name.set('id',str(max(map(int,xp(sl,'.//p:cNvPr/@id')))+1))
        name.set('name','Static preview '+pr.get('id'))
        for item in xp(name,'a:extLst'):name.remove(item)
        pic.addprevious(still)
    pr.insert(0,E.Element(q('a:hlinkClick'),{'action':'ppaction://media'}))
    nv=xp(pic,'p:nvPicPr/p:nvPr')[0]
    vid=E.Element(q('a:videoFile'),{q('r:link'):v});nv.insert(int(nv.find(q('p:ph')) is not None),vid)
    li=nv.find(q('p:extLst'))
    if li is None:li=sub(nv,'p:extLst')
    ext=sub(li,'p:ext',uri='{DAA4B4D4-6D71-4841-9C77-6B1D26EBC388}')
    E.SubElement(ext,q('p14:media'),{q('r:embed'):m},nsmap={'p14':NS['p14']})
    timing=E.Element(q('p:timing'))
    sl.insert(len(sl)-int(sl.find(q('p:extLst')) is not None),timing)
    root=sub(sub(sub(timing,'p:tnLst'),'p:par'),'p:cTn',id=1,dur='indefinite',restart='never',nodeType='tmRoot')
    cm=sub(sub(sub(root,'p:childTnLst'),'p:video'),'p:cMediaNode',vol=80000)
    t=sub(cm,'p:cTn',id=2,fill='hold',display=0)
    if opt.get('loop',True):t.set('repeatCount','indefinite')
    sub(sub(t,'p:stCondLst'),'p:cond',delay='0' if opt.get('autoplay',True) else 'indefinite')
    sub(sub(cm,'p:tgtEl'),'p:spTgt',spid=pr.get('id'))
def assemble(d,plan,base):
    order=pages(d)
    def page(i):
        check(type(i)==int and 1<=i<=len(order),'Invalid slide '+str(i))
        return order[i-1]
    check(isinstance(plan.get('slides'),list) and plan['slides'],'Empty or missing slides plan')
    used=set()
    for job in plan['slides']:
        if set(job)-{'slide','hold','assets','links','fade','advance_ms','morph','reveal'}:
            raise ValueError('Unknown slide job key: '+str(set(job)-{'slide','hold','assets','links','fade','advance_ms','morph','reveal'}))
        check(job['slide'] not in used,'Combine all changes for a slide into a single job')
        used.add(job['slide'])
        if 'reveal' in job or 'morph' in job:
            check(not any(k in job for k in ('advance_ms','assets','hold')) and not job.get('fade'),
                  'Keep native effects separate from media or transition jobs')
        f=page(job['slide']);sl=xml(d[f]);rr=xml(d[rp(f)]) if rp(f) in d else E.Element(q('rel:Relationships'),nsmap={None:NS['rel']})
        def relate(path,typ):
            i=1
            while any(x.get('Id')=='rId'+str(i) for x in rr):i+=1
            return sub(rr,'rel:Relationship',Id='rId'+str(i),Type=typ,Target=pos.relpath(path,pos.dirname(f))).get('Id')
        def find(target):
            els=[o for o in xp(sl,'p:cSld/p:spTree/*') if any(t.get('id' if type(target)==int else 'name')==str(target) for t in xp(o,'./*/p:cNvPr'))]
            check(len(els)==1,f+' expected one visible top-level shape '+str(target))
            return els[0]
        for item in job.get('assets',[]):
            pic=find(item['shape'])
            check(pic.tag==q('p:pic') and xp(pic,'p:blipFill/a:blip/@r:embed') and not xp(pic,'.//a:videoFile|.//a:audioFile|.//p14:media|.//a:hlinkClick'),'Use a plain poster image')
            check(not xp(pic,'p:spPr/a:xfrm[@rot or @flipH or @flipV]|p:blipFill/a:srcRect[@l!=0 or @t!=0 or @r!=0 or @b!=0]|.//p:ph'),'Need an unrotated, uncropped ordinary poster')
            path=(base/item['file']).resolve()
            check(path.is_relative_to(base) and path.is_file(),'Asset must be a file inside the plan directory')
            raw=path.read_bytes();ext=path.suffix.lower()
            if ext=='.mp4':
                check(raw[4:8]==b'ftyp','Invalid MP4')
                part=media(d,raw,'mp4','video/mp4')
                movie(sl,pic,relate(part,R+'/video'),relate(part,'http://schemas.microsoft.com/office/2007/relationships/media'),item)
            elif ext=='.glb':
                glb(raw);part=media(d,raw,'glb','model/gltf.binary')
                model(pic,relate(part,'http://schemas.microsoft.com/office/2017/06/relationships/model3d'),item)
            else:raise ValueError('Expected mp4 or glb')
        if job.get('hold'):
            check('advance_ms' not in job,'A speaking stop cannot auto-advance')
            check(not xp(sl,'.//p:transition[@advTm]'),'Remove automatic advance on a speaking stop')
            check(xp(sl,'p:timing//p:video//p:cTn[@repeatCount="indefinite"]//p:cond[@delay="0"]'),
                  'Speaking stop requires autoplay loop')
        for link in job.get('links',[]):
            check(link['to']!=job['slide'],'Avoid self links')
            o=find(link['shape']);pr=xp(o,'./*/p:cNvPr')[0]
            check(not xp(o,'.//a:hlinkClick|.//a:videoFile|.//p14:media'),'Choose an unlinked navigation shape')
            click=E.Element(q('a:hlinkClick'),{q('r:id'):relate(page(link['to']),R+'/slide'),'action':'ppaction://hlinksldjump'})
            pr.insert(0,click)
        if 'advance_ms' in job:
            delay=job['advance_ms']
            check(type(delay)==int and 100<=delay<=3600000,'Invalid advance_ms')
            check(job['slide']<len(order) and not job.get('fade') and not xp(sl,'.//p:transition'),
                  'Timed move requires a following slide and no prior transition')
            check(len(job.get('assets',[]))==1 and xp(sl,'p:timing//p:video')
                  and not xp(sl,'p:timing//p:video//p:cTn[@repeatCount]')
                  and xp(sl,'p:timing//p:video//p:cond[@delay="0"]'),
                  'Use a single autoplay, non-looping move')
            tr=E.Element(q('p:transition'),advClick='1',advTm=str(delay))
            sl.insert(sl.index(sl.find(q('p:timing'))),tr)
        if job.get('fade'):
            check(not xp(sl,'.//p:transition'),'Do not replace an existing transition')
            tr=E.Element(q('p:transition'),spd='fast',advClick='1');sub(tr,'p:fade')
            sl.insert(next((i for i,o in enumerate(sl) if o.tag in [q('p:timing'),q('p:extLst')]),len(sl)),tr)
        if 'morph' in job or 'reveal' in job:
            previous=xml(d[order[job['slide']-2]]) if job['slide']>1 else None
            if 'morph' in job:native.morph(sl,previous,job['morph'])
            if 'reveal' in job:native.reveal(sl,job['reveal'])
            native.verify(sl,job,previous)
        d[f]=dump(sl)
        if rp(f) in d or len(rr):d[rp(f)]=dump(rr)
    return d
def validate(d,before=None,offline=False):
    order=pages(d);outside=[];jumps=[];movies=[];models=[];timed={};loops=[]
    for key,b in d.items():
        if key.endswith(('.xml','.rels')):xml(b)
        if not key.endswith('.rels'):continue
        parent=pos.join(pos.dirname(pos.dirname(key)),pos.basename(key)[:-5])
        known=set()
        for item in xml(b):
            rid=item.get('Id');check(rid not in known,'Duplicate relationship in '+key);known.add(rid)
            path=item.get('Target')
            if item.get('TargetMode')=='External':
                outside.append([key,rid,item.get('Type').split('/')[-1]])
                continue
            check(resolve(parent,path) in d,'Missing part in '+key+' '+path)
    if offline:check(not [x for x in outside if x[2]!='hyperlink'],'External asset dependency detected')
    for i,f in enumerate(order,1):
        sl=xml(d[f]);r=rels(d,f)
        ids={a.get('Id') for a in xml(d[rp(f)])} if rp(f) in d else set()
        for rid in xp(sl,'//@r:id|//@r:embed|//@r:link'):
            if rid:check(rid in ids,'Missing relationship '+f+' '+rid)
        for h in xp(sl,'.//a:hlinkClick[@action="ppaction://hlinksldjump"]'):
            target=r[h.get(q('r:id'))];check(target in order,'Invalid slide jump')
            jumps.append([i,order.index(target)+1])
        delay=xp(sl,'p:transition/@advTm')
        if delay:timed[i]=int(delay[0])
        if xp(sl,'p:timing//p:video//p:cTn[@repeatCount="indefinite"]'):loops.append(i)
        for pic in xp(sl,'.//p:pic[.//a:videoFile]'):
            vid=xp(pic,'.//a:videoFile/@r:link')[0]
            if vid not in r:continue
            part=r[vid];movies.append(i)
            if 'scenedeck-' in part:
                check(d[part][4:8]==b'ftyp' and r[xp(pic,'.//p14:media/@r:embed')[0]]==part,'Broken MP4 payload')
                sid=xp(pic,'p:nvPicPr/p:cNvPr/@id')[0]
                check(sid in xp(sl,'.//p:video//p:spTgt/@spid'),'Missing playback target')
        for o in xp(sl,'.//am3d:model3d'):
            key=r[o.get(q('r:embed'))];models.append(i)
            if 'scenedeck-' in key:
                glb(d[key])
                fallback=xp(o,'ancestor::mc:AlternateContent/mc:Fallback/p:pic/p:blipFill/a:blip/@r:embed')
                check(fallback and fallback[0] in r and fallback==xp(o,'am3d:raster/am3d:blip/@r:embed'),'Missing model poster')
    if before:
        check(order==pages(before),'Slide order changed')
        for f in order:
            now,old=xml(d[f]),xml(before[f])
            check(textdata(now)==textdata(old),'Text changed in '+f)
            oldrels=rels(before,f)
            check(all(rels(d,f).get(k)==v for k,v in oldrels.items()),'Original slide reference changed in '+f)
        for f in before:
            if f not in order+[rp(x) for x in order]+['[Content_Types].xml']:
                check(before[f]==d[f],'Unrelated change in '+f)
    return dict(slides=len(order),videos=movies,models=models,jumps=jumps,external=outside,timed_ms=timed,loops=loops,
                compared_to_source=bool(before))
def pack(src,config,out):
    check(out.suffix.lower()=='.pptx' and not out.exists(),'Choose a fresh .pptx output')
    source=read(src)
    check(not any(x.startswith('_xmlsignatures/') or 'vbaproject' in x.lower() for x in source),'Signed or macro-enabled package')
    plan=json.loads(config.read_text(encoding='utf-8-sig'))
    data=assemble(source.copy(),plan,config.resolve().parent)
    offline=plan.get('offline',True)
    validate(data,source,offline)
    try:
        z=zipfile.ZipFile(out,'x',compression=zipfile.ZIP_DEFLATED)
    except FileExistsError:raise
    try:
        with z:
            for name,raw in data.items():z.writestr(name,raw)
        return validate(read(out),source,offline)
    except Exception:
        out.unlink(missing_ok=True);raise
def main():
    p=argparse.ArgumentParser()
    subparsers=p.add_subparsers(dest='command',required=True)
    subparsers.add_parser('doctor')
    for name in ('scan','score','pack','validate'):
        ap=subparsers.add_parser(name)
        ap.add_argument('source',type=Path)
        if name=='pack':
            ap.add_argument('plan',type=Path);ap.add_argument('out',type=Path)
        if name=='validate':
            ap.add_argument('--against',type=Path);ap.add_argument('--offline',action='store_true')
    a=p.parse_args()
    if a.command=='scan':result=scan(read(a.source))
    elif a.command=='score':result=score(json.loads(a.source.read_text(encoding='utf-8-sig')))
    elif a.command=='pack':result=pack(a.source,a.plan,a.out)
    elif a.command=='validate':result=validate(read(a.source),read(a.against) if a.against else None,a.offline)
    else:result=doctor()
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':
    try:main()
    except (ValueError,KeyError,IndexError,OSError,zipfile.BadZipFile,E.XMLSyntaxError) as e:
        sys.exit('SceneDeck: '+str(e))
