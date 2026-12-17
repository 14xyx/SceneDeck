"""Expand a source page into successive native Morph states with independent notes."""
import copy
import posixpath
from lxml import etree as E
from deck import xml,xp,dump,q,rp,R,sub,rels,pages,check
from workbench import shape,move,read_box
from rebuild import canvas,obstacles,overlaps

def duplicate(parts,source):
    pres='ppt/presentation.xml'
    doc=xml(parts[pres])
    check(not xp(doc,'.//*[local-name()="sectionLst" or local-name()="custShowLst"]'),
          'Sections or custom shows require an in-place scene')
    ct=xml(parts['[Content_Types].xml'])
    def fresh(prefix,original):
        n=1
        while prefix+str(n)+'.xml' in parts:n+=1
        path=prefix+str(n)+'.xml'
        entry=next(e for e in ct if e.get('PartName')=='/'+original)
        clone=copy.deepcopy(entry)
        clone.set('PartName','/'+path)
        ct.append(clone)
        parts[path]=parts[original]
        return path
    i=pages(parts).index(source)
    new=fresh('ppt/slides/slide',source)
    # Optional creation identifiers must not identify two different slides.
    cloned=xml(parts[new])
    for identifier in xp(cloned,'p:extLst/p:ext/*[local-name()="creationId"]'):
        ext=identifier.getparent()
        ext.getparent().remove(ext)
    parts[new]=dump(cloned)
    rr=xml(parts[rp(source)])
    for relation in rr:
        kind=relation.get('Type').split('/')[-1]
        check(kind in ('notesSlide','slideLayout','image','slide','hyperlink','themeOverride'),
              'Unsupported state dependency: '+kind)
        if kind!='notesSlide':continue
        oldnotes=rels(parts,source)[relation.get('Id')]
        newnotes=fresh('ppt/notesSlides/notesSlide',oldnotes)
        relation.set('Target',posixpath.relpath(newnotes,'ppt/slides'))
        back=xml(parts[rp(oldnotes)])
        for r in back:
            if r.get('Type')==R+'/slide':r.set('Target',posixpath.relpath(new,'ppt/notesSlides'))
        parts[rp(newnotes)]=dump(back)
    parts[rp(new)]=dump(rr)
    parts['[Content_Types].xml']=dump(ct)
    ids=xp(doc,'p:sldIdLst')[0]
    sid=max(int(node.get('id')) for node in ids)+1
    check(sid<2147483648,'Slide id range exhausted')
    links=xml(parts[rp(pres)])
    used={x.get('Id') for x in links}
    key=next('rId'+str(n) for n in range(1,len(used)+2) if 'rId'+str(n) not in used)
    sub(links,'rel:Relationship',Id=key,Type=R+'/slide',Target=posixpath.relpath(new,'ppt'))
    item=E.Element(q('p:sldId'),{'id':str(sid),q('r:id'):key})
    ids.insert(i+1,item)
    parts[pres]=dump(doc)
    parts[rp(pres)]=dump(links)
    return new

def expand(parts,source,states):
    check(isinstance(states,list) and 1<=len(states)<=20,'Supply 1–20 state changes')
    size=canvas(parts)
    sl=xml(parts[source])
    names={}
    for state in states:
        check(isinstance(state,list) and state,'Each state needs a list of object moves')
        for edit in state:
            check(set(edit)=={'shape','box'},'States accept shape and box only')
            target=edit['shape']
            if target in names:continue
            node=shape(sl,target)
            check(node.tag in (q('p:sp'),q('p:pic')) and not xp(node,'.//a:hlinkClick|.//p:ph|.//a:videoFile|.//a:audioFile'),
                  'Animate only standalone text, geometry or pictures')
            ident=xp(node,'./*/p:cNvPr')[0].get('id')
            names[target]='!!SceneDeck'+ident
    check(len(set(names.values()))==len(names),'Repeated object under different aliases')
    for target,name in names.items():
        check(name not in xp(sl,'.//p:cNvPr/@name'),'Morph name collision')
        xp(shape(sl,target),'./*/p:cNvPr')[0].set('name',name)
    parts[source]=dump(sl)
    jobs=[]
    for state in states:
        source=duplicate(parts,source)
        frame=xml(parts[source])
        moving=[]
        for edit in state:
            key=names[edit['shape']]
            check(key not in moving,'Duplicate motion target')
            obj=shape(frame,key)
            before=read_box(obj)
            move(obj,edit['box'],size)
            check(read_box(obj)!=before,'Move must change position or scale')
            moving.append(key)
        for key in moving:
            obj=shape(frame,key)
            check(not any(overlaps(read_box(obj),box) for box in obstacles(frame,obj,parts,source)),
                  'Motion endpoint overlaps another object')
        parts[source]=dump(frame)
        jobs.append(dict(slide=pages(parts).index(source)+1,morph=moving))
    return jobs

def adjacent(parts,previous,current,pairs):
    """Match two existing neighboring source pages without inserting new pages."""
    check(isinstance(pairs,list) and pairs,'Provide the source and target for each match')
    a,b=xml(parts[previous]),xml(parts[current])
    names=[]
    seen=set()
    for pair in pairs:
        check(set(pair)=={'from','to'},'Use from and to for an existing-page match')
        nodes=[shape(a,pair['from']),shape(b,pair['to'])]
        check(not set(nodes).intersection(seen),'Duplicate match')
        seen.update(nodes)
        check(nodes[0].tag==nodes[1].tag and nodes[0].tag in (q('p:pic'),q('p:sp')),'Match pictures to pictures or shapes to shapes')
        check(read_box(nodes[0])!=read_box(nodes[1]),'No geometry change in match')
        key='!!SceneDeckPair'+str(len(names)+1)
        for sl,node in zip((a,b),nodes):
            check(not xp(node,'.//p:ph|.//a:hlinkClick|.//a:videoFile|.//a:audioFile'),'Choose plain objects')
            check(key not in xp(sl,'.//p:cNvPr/@name'),'Match name collision')
            xp(node,'./*/p:cNvPr')[0].set('name',key)
        names.append(key)
    parts[previous]=dump(a)
    parts[current]=dump(b)
    return names
