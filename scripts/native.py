"""Native PowerPoint entrances on click and object Morph with a standard fade fallback."""
from itertools import count
from lxml import etree as ET
P='http://schemas.openxmlformats.org/presentationml/2006/main'
MC='http://schemas.openxmlformats.org/markup-compatibility/2006'
MORPH='http://schemas.microsoft.com/office/powerpoint/2015/09/main'
NS={'p':P,'mc':MC,'p159':MORPH,
    'a':'http://schemas.openxmlformats.org/drawingml/2006/main'}

def el(parent,tag,**attrs):
    return ET.SubElement(parent,'{'+P+'}'+tag,{k:str(v) for k,v in attrs.items()})

def query(obj,expr):
    return obj.xpath(expr,namespaces=NS)

def check(condition,msg):
    if not condition:raise ValueError(msg)

def insert(sl,obj,before):
    sl.insert(next((i for i,child in enumerate(sl) if child.tag in ['{'+P+'}'+k for k in before]),len(sl)),obj)

def match(sl,name):
    attr='id' if type(name) is int else 'name'
    entries=[n for n in query(sl,'p:cSld/p:spTree/*/*/p:cNvPr') if n.get(attr)==str(name)]
    check(len(entries)==1,'Expected a unique animation target '+str(name))
    n=entries[0];obj=n.getparent().getparent()
    check(n.get('hidden') not in ('1','true') and not query(obj,'.//a:videoFile|.//a:audioFile|.//a:hlinkClick|.//p:oleObj'),
          'Keep media, hidden objects and navigation outside native reveals')
    check(obj.tag in ['{'+P+'}'+k for k in ('pic','sp','grpSp','graphicFrame')],'Unsupported target')
    return n.get('id')

def morph(sl,previous,names):
    check(previous is not None,'Morph needs a preceding slide')
    check(not query(sl,'.//p:transition|.//p:timing'),'Do not replace existing transition or timing')
    check(isinstance(names,list) and names and len(names)==len(set(names)),'Supply distinct matching object names')
    for name in names:
        check(isinstance(name,str) and name.startswith('!!') and name[2:].strip(),'Use a matching !!name on both slides')
        for page in [sl,previous]:match(page,name)
    ac=ET.Element('{'+MC+'}AlternateContent',nsmap={'mc':MC,'p159':MORPH})
    choice=ET.SubElement(ac,'{'+MC+'}Choice',Requires='p159')
    tr=el(choice,'transition',spd='med',advClick='1')
    ET.SubElement(tr,'{'+MORPH+'}morph',option='byObject')
    fallback=ET.SubElement(ac,'{'+MC+'}Fallback')
    el(el(fallback,'transition',spd='med',advClick='1'),'fade')
    insert(sl,ac,['timing','extLst'])

def reveal(sl,groups):
    check(isinstance(groups,list) and groups,'Define at least one click')
    check(not query(sl,'.//p:timing|.//p:transition[@advTm or @advClick="0" or @advClick="false"]'),
          'Reveal needs an untimed slide with manual advance')
    seen=set()
    ids=count(1)
    def clock(parent,**attrs):return el(parent,'cTn',id=next(ids),**attrs)
    def start(node,delay):el(el(node,'stCondLst'),'cond',delay=delay)
    def group(parent,delay,**attrs):
        node=clock(el(parent,'par'),fill='hold',**attrs)
        start(node,delay)
        return el(node,'childTnLst')
    def behavior(action,shape,duration):
        node=el(action,'cBhvr')
        t=clock(node,dur=duration,fill='hold')
        start(t,0)
        el(el(node,'tgtEl'),'spTgt',spid=shape)
        return node
    tree=ET.Element('{'+P+'}timing')
    root=clock(el(el(tree,'tnLst'),'par'),dur='indefinite',restart='never',nodeType='tmRoot')
    sequence=el(el(root,'childTnLst'),'seq',concurrent='1',nextAc='seek')
    main=clock(sequence,dur='indefinite',nodeType='mainSeq')
    children=el(main,'childTnLst')
    for ix,item in enumerate(groups):
        check(isinstance(item,dict) and set(item)<=set(('shapes','effect','ms')),'Unknown reveal field')
        mode=item.get('effect','fade')
        check(mode in ('appear','fade'),'Use appear or fade')
        ms=item.get('ms',350)
        check(type(ms)==int and 100<=ms<=3000,'Fade duration should be 100–3000 ms')
        names=item.get('shapes')
        check(isinstance(names,list) and names,'Missing target list')
        together=group(group(children,'indefinite'),0)
        for order,name in enumerate(names):
            shape=match(sl,name)
            check(shape not in seen,'An entrance can run once per object')
            seen.add(shape)
            part=group(together,0,presetID=10 if mode=='fade' else 1,presetClass='entr',presetSubtype=0,
                       nodeType='withEffect' if order else 'clickEffect',grpId=ix)
            show=el(part,'set')
            data=behavior(show,shape,1)
            el(el(data,'attrNameLst'),'attrName').text='style.visibility'
            el(el(show,'to'),'strVal',val='visible')
            if mode=='fade':behavior(el(part,'animEffect',transition='in',filter='fade'),shape,ms)
    for direction,event in [('prevCondLst','onPrev'),('nextCondLst','onNext')]:
        el(el(el(el(sequence,direction),'cond',evt=event,delay=0),'tgtEl'),'sldTgt')
    insert(sl,tree,['extLst'])

def verify(sl,job,previous=None):
    if 'morph' in job:
        check(query(sl,'mc:AlternateContent/mc:Choice/p:transition/p159:morph[@option="byObject"]')
              and query(sl,'mc:AlternateContent/mc:Fallback/p:transition/p:fade'),'Missing Morph or fade fallback')
        check(previous is not None,'Missing preceding slide')
        for name in job['morph']:
            match(previous,name);match(sl,name)
    if 'reveal' not in job:return
    steps=query(sl,'p:timing//p:cTn[@nodeType="mainSeq"]/p:childTnLst/p:par')
    check(len(steps)==len(job['reveal']),'Wrong reveal click count')
    ids=query(sl,'p:timing//p:cTn/@id')
    check(len(ids)==len(set(ids)),'Duplicate animation clock')
    for step,item in zip(steps,job['reveal']):
        expected=[match(sl,k) for k in item['shapes']]
        check(query(step,'.//p:set/p:cBhvr/p:tgtEl/p:spTgt/@spid')==expected,'Wrong reveal target or order')
        check(len(query(step,'.//p:cTn[@nodeType="clickEffect"]'))==1,'Invalid click group')
        check(query(step,'p:cTn/p:stCondLst/p:cond[@delay="indefinite"]'),'Reveal must wait for click')
        fades=query(step,'.//p:animEffect[@filter="fade"]')
        wanted=expected if item.get('effect','fade')=='fade' else []
        check(query(step,'.//p:animEffect/p:cBhvr/p:tgtEl/p:spTgt/@spid')==wanted,'Wrong fade target')
        check(len(fades)==len(wanted) and all(query(f,'p:cBhvr/p:cTn/@dur')==[str(item.get('ms',350))] for f in fades),'Wrong fade timing')
