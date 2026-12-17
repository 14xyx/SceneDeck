"""Fit a local scene into a source slide without flattening text or stretching media."""
from lxml import etree as E
import posixpath
from deck import q,xp,rels,sub,xml,dump,rp,media,R,NS,check
from workbench import shape,rect,read_box

def canvas(parts):
    node=xp(xml(parts['ppt/presentation.xml']),'p:sldSz')[0]
    return tuple(int(node.get(k)) for k in ('cx','cy'))

def overlaps(a,b):
    x,y,w,h=a
    u,v,r,s=b
    return x<u+r and u<x+w and y<v+s and v<y+h

def contain(box,aspect):
    x,y,w,h=box
    width=min(w,round(h*aspect))
    height=min(h,round(w/aspect))
    check(min(width,height)>0,'Empty media bounds')
    return (x+(w-width)//2,y+(h-height)//2,width,height)

def inherited_box(node,parts,path):
    ph=xp(node,'.//p:ph')
    check(len(ph)==1,'Use explicit geometry for unpositioned objects')
    index=ph[0].get('idx','0')
    role=ph[0].get('type','obj')
    def category(t):
        if t in ('title','ctrTitle'):return 'title'
        if t in ('obj','subTitle','body','pic','chart','tbl','media','dgm'):return 'body'
        return t
    for prefix in ('ppt/slideLayouts/','ppt/slideMasters/'):
        parents=[v for v in rels(parts,path).values() if v.startswith(prefix)]
        check(len(parents)==1,'Ambiguous parent for placeholder')
        path=parents[0]
        matches=[]
        for item in xp(xml(parts[path]),'p:cSld/p:spTree/p:sp'):
            placeholders=xp(item,'.//p:ph')
            if not placeholders:continue
            key=placeholders[0]
            if prefix=='ppt/slideLayouts/':
                if key.get('idx','0')!=index:continue
            elif category(key.get('type','obj'))!=category(role):continue
            matches.append((item,key.get('type','obj')))
        check(len(matches)==1,'Cannot uniquely resolve placeholder. Use explicit geometry.')
        item,role=matches[0]
        if xp(item,'p:spPr/a:xfrm'):return read_box(item)
    raise ValueError('Missing placeholder geometry')

def obstacles(sl,skip=None,parts=None,path=None):
    items=[]
    for node in xp(sl,'p:cSld/p:spTree/*'):
        if node is skip or node.tag in (q('p:nvGrpSpPr'),q('p:grpSpPr'),q('p:extLst')):continue
        check(node.tag in (q('p:sp'),q('p:pic'),q('p:grpSp'),q('p:cxnSp'),q('p:graphicFrame')),
              'Complex content: prepare an explicit editable layout first')
        if xp(node,'.//p:ph[@type="dt" or @type="sldNum" or @type="ftr"]') and not xp(node,'.//a:t'):continue
        if not xp(node,'p:spPr/a:xfrm|p:xfrm|p:grpSpPr/a:xfrm') and parts is not None:
            items.append(inherited_box(node,parts,path))
        else:items.append(read_box(node))
    return items

def free_box(size,blocks,aspect):
    """Find the largest aspect-fit gap among left edges and obstacle right edges."""
    w,h=size
    pad=round(min(size)*.025)
    blocks=[(x-pad,y-pad,a+2*pad,b+2*pad) for x,y,a,b in blocks if a>0 and b>0]
    check(len(blocks)<=180,'Complex slide: choose a manual scene box')
    xs={pad}|{x+a for x,y,a,b in blocks if pad<x+a<w-pad}
    ends={w-pad}|{x for x,y,a,b in blocks if pad<x<w-pad}
    best=None
    blocks.sort(key=lambda a:a[1])
    for left in sorted(xs):
        for right in sorted(ends):
            if right<=left:continue
            top=pad
            for x,y,a,b in blocks+[(0,h-pad,w,pad)]:
                if x>=right or x+a<=left:continue
                if y>top and top<h-pad:
                    candidate=contain((left,top,right-left,min(y,h-pad)-top),aspect)
                    if not best or candidate[2]>best[2]:best=candidate
                top=max(top,y+b)
    check(best and best[2]*best[3]>=w*h*.08,'No clear scene area. Move objects or replace a named picture.')
    return best

def place(parts,path,sl,scene,png,aspect):
    size=canvas(parts)
    tree=xp(sl,'p:cSld/p:spTree')[0]
    name=scene['name']
    check(isinstance(name,str) and name.strip(),'Give the scene a name')
    old=shape(sl,scene['replace']) if 'replace' in scene else None
    if old is not None:
        check(old.tag==q('p:pic') and not xp(old,'.//a:hlinkClick|.//a:hlinkHover|.//a:videoFile|.//a:audioFile|.//p14:media|.//p:ph'),
              'Replace only a plain picture, never text, a control or existing media')
    check(all(o.get('name')!=name or o.getparent().getparent() is old for o in xp(sl,'.//p:cNvPr')),'Scene name already used')
    blocks=obstacles(sl,old,parts,path)
    box=scene.get('box')
    if box is not None:area=contain(rect(box,size),aspect)
    elif old is not None:area=contain(read_box(old),aspect)
    else:area=free_box(size,blocks,aspect)
    x,y,w,h=area
    check(x>=0 and y>=0 and x+w<=size[0] and y+h<=size[1],'Scene outside slide')
    check(not any(overlaps(area,b) for b in blocks),'Scene overlaps another object. Reflow first.')
    part=media(parts,png,'png','image/png')
    rr=xml(parts[rp(path)]) if rp(path) in parts else E.Element(q('rel:Relationships'),nsmap={None:NS['rel']})
    used={o.get('Id') for o in rr}
    rid=next('rId'+str(i) for i in range(1,len(used)+2) if 'rId'+str(i) not in used)
    sub(rr,'rel:Relationship',Id=rid,Type=R+'/image',Target=posixpath.relpath(part,posixpath.dirname(path)))
    parts[rp(path)]=dump(rr)
    sid=max(map(int,xp(sl,'.//p:cNvPr/@id')))+1 if old is None else xp(old,'p:nvPicPr/p:cNvPr/@id')[0]
    pic=E.Element(q('p:pic'))
    nv=sub(pic,'p:nvPicPr')
    sub(nv,'p:cNvPr',id=sid,name=name,descr=scene.get('alt',name))
    sub(sub(nv,'p:cNvPicPr'),'a:picLocks',noChangeAspect=1)
    sub(nv,'p:nvPr')
    fill=sub(pic,'p:blipFill')
    sub(fill,'a:blip',**{'r:embed':rid})
    sub(sub(fill,'a:stretch'),'a:fillRect')
    pr=sub(pic,'p:spPr')
    tr=sub(pr,'a:xfrm')
    sub(tr,'a:off',x=x,y=y)
    sub(tr,'a:ext',cx=w,cy=h)
    sub(sub(pr,'a:prstGeom',prst='rect'),'a:avLst')
    if old is not None:tree.replace(old,pic)
    else:tree.insert(len(tree)-int(tree.find(q('p:extLst')) is not None),pic)
    return [round(n/d,6) for n,d in zip(area,size*2)]
