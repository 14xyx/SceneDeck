"""Inspect decoded clips, estimated Morph paths and paired renders. No aesthetic auto-score."""
from collections import Counter
from fractions import Fraction
from pathlib import Path
import shutil
import subprocess
import tempfile

from PIL import Image, ImageChops, ImageDraw, ImageStat
from artboard import digest
from deck import check, pages, xml, xp, bounds, read, scan
from reel import diff
from workbench import proof
from rebuild import overlaps

def motion(stream, count, rate, size=96*54):
    """One pass with constant memory. Frame indices are zero-based."""
    check(count>=3 and rate>0,'Missing frame rate or frames')
    first=previous=stream.read(size)
    check(len(first)==size,'Short first frame')
    older=None
    peak=span=0.
    step=0.
    last_static=0
    longest=0
    event={}
    for i in range(1,count):
        current=stream.read(size)
        check(len(current)==size,'Truncated clip')
        delta=diff(previous,current)
        span=max(span,diff(first,current))
        if delta>peak:
            peak=delta
            peak_index=i
        if older is not None and min(delta,step)>25 and diff(older,current)<5:
            event.setdefault('single_frame_flash',i-1)
        if delta>=.06:
            # Ignore planned initial and terminal holds. Only flag a pause between movements.
            if last_static>0 and i-1-last_static>longest:
                longest=i-1-last_static
                pause=last_static
            last_static=i
        older,previous,step=previous,current,delta
    if span<.05:event['frozen']=0
    if peak>35 and 'single_frame_flash' not in event:event['abrupt_change']=peak_index
    if longest/rate>=.6:event['internal_hold']=pause
    return dict(frames=count,fps=round(rate,5),visible_change=span,peak_step=peak,
                longest_internal_hold_s=round(longest/rate,3),
                flags=[dict(code=k,frame=i,seconds=round(i/rate,3)) for k,i in event.items()])

def fps(stream):
    for key in ('avg_frame_rate','r_frame_rate'):
        try:
            value=float(Fraction(stream.get(key,'0')))
            if value>0:return value
        except (ZeroDivisionError,ValueError,TypeError):pass
    raise ValueError('Video has no usable frame rate')

def between(a,b,t):
    return tuple(x+(y-x)*t for x,y in zip(a,b))

def path_risks(parts,jobs):
    """Linear bounding-box proxy, explicitly not PowerPoint playback."""
    order=pages(parts)
    risks=[]
    for job in jobs:
        if not job.get('morph'):continue
        n=job['slide']
        def boxes(index):
            result={}
            for node in xp(xml(parts[order[index]]),'p:cSld/p:spTree/*'):
                names=xp(node,'./*/p:cNvPr/@name')
                box=bounds(node)
                if names and box:result[names[0]]=(box,bool(xp(node,'.//a:t')))
            return result
        src,dst=boxes(n-2),boxes(n-1)
        for name in job['morph']:
            if name not in src or name not in dst:
                risks.append(dict(slide=n,code='unknown_bounds',shape=name))
                continue
            a,b=src[name][0],dst[name][0]
            for other,(d,text) in dst.items():
                if other==name or other not in src or not (text or other in job['morph']):continue
                if other in job['morph'] and other<name:continue
                c=src[other][0]
                if overlaps(a,c) or overlaps(b,d):continue
                for tick in range(1,40):
                    t=tick/40
                    if overlaps(between(a,b,t),between(c,d,t)):
                        risks.append(dict(slide=n,code='possible_crossing',shape=name,other=other,progress=t))
                        break
    return risks

def measure(before,after):
    def proxy(im):return im.convert('RGB').resize((320,180),Image.Resampling.LANCZOS)
    a,b=proxy(before),proxy(after)
    delta=ImageChops.difference(a,b)
    change=sum(ImageStat.Stat(delta).mean)/3
    blank=max(ImageStat.Stat(b).stddev)<1 and max(ImageStat.Stat(a).stddev)>4
    return dict(mean_delta=round(change,3),possible_blank=blank)

def sheet(paths,labels,target):
    """Inspect source and delivery side by side without cropping or stretching."""
    width=540
    height=330
    image=Image.new('RGB',(width*len(paths),height),'#101822')
    draw=ImageDraw.Draw(image)
    for i,(path,label) in enumerate(zip(paths,labels)):
        with Image.open(path) as frame:
            frame.thumbnail((width-12,height-38),Image.Resampling.LANCZOS)
            image.paste(frame,(i*width+(width-frame.width)//2,31+(height-38-frame.height)//2))
        draw.text((i*width+12,9),label,fill='#F2F7FB')
    image.save(target)

def rendered_text(pdf,count):
    if not shutil.which('pdftotext'):return None
    data=subprocess.run(['pdftotext','-enc','UTF-8',pdf,'-'],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    if data.returncode:return None
    chunks=data.stdout.decode('utf8',errors='replace').split(chr(12))
    if chunks and not chunks[-1].strip():chunks.pop()
    if len(chunks)!=count:return None
    return [Counter(ch for ch in text if ch.isalnum()) for text in chunks]

def spread(frame,rect,canvas):
    x,y,w,h=rect
    xx,yy=frame.width/canvas[0],frame.height/canvas[1]
    region=(max(0,round(x*xx)),max(0,round(y*yy)),min(frame.width,round((x+w)*xx)),min(frame.height,round((y+h)*yy)))
    if region[2]<=region[0] or region[3]<=region[1]:return 0
    # Ignore isolated pixels. Ink may be either lighter or darker than the background.
    band=frame.crop(region).convert('L')
    bins=band.histogram()
    def quantile(values):
        total=0
        for n,amount in enumerate(values):
            total+=amount
            if total>band.width*band.height*.002:return n
        return 255
    return 255-quantile(bins)-quantile(bins[::-1])

def faint_text(a,b,canvas,old,new):
    after={item['id']:item for item in new if item.get('xywh')}
    for item in old:
        other=after.get(item['id'])
        if not other or item['kind']!='sp' or not item.get('text') or not item.get('xywh'):continue
        if other.get('text')!=item['text']:continue
        start=spread(a,item['xywh'],canvas)
        end=spread(b,other['xywh'],canvas)
        if start>=55 and end<min(25,start*.22):
            yield dict(code='faint_text',shape=item['name'],object_id=item['id'],before=start,after=end)

def compare(original,out,rows,problems,pending):
    comparisons=[]
    source_info=scan(read(original))
    output_info=scan(read(out/'result.pptx'))
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        root=Path(tmp)
        shutil.copyfile(original,root/'result.pptx')
        before=proof(root/'result.pptx',root)
        after=sorted(out.glob('page-*.png'))
        check(len(before)==len(rows) and len(after)==sum(len(r['targets']) for r in rows),
              'Incomplete page render. Check hidden slides and PDF export.')
        old=rendered_text(root/'result.pdf',len(before))
        new=rendered_text(out/'result.pdf',len(after))
        if old is None or new is None:pending.append('PDF text comparison unavailable')
        for row in rows:
            source=row['slide']
            first=root/before[source-1]
            for n in row['targets']:
                second=after[n-1]
                name=f'compare-{source:03}-{n:03}.png'
                sheet([first,second],[f'Source {source}',f'Output {n}'],out/name)
                with Image.open(first) as a,Image.open(second) as b:
                    metrics=measure(a,b)
                    for issue in faint_text(a,b,source_info['canvas_px'],source_info['slides'][source-1]['objects'],
                                            output_info['slides'][n-1]['objects']):
                        problems.append(dict(slide=n,**issue))
                if metrics['possible_blank']:
                    problems.append(dict(slide=n,code='possible_blank'))
                if old is not None and new is not None:
                    missing=sum((old[source-1]-new[n-1]).values())
                    metrics['missing_alphanumeric']=missing
                    if missing:problems.append(dict(slide=n,code='check_rendered_text',missing=missing))
                comparisons.append(dict(source=source,slide=n,file=name,**metrics))
    return comparisons

def inspect(original,out,rows,final,changes,clips,layout,preview,repairs):
    problems=path_risks(final,changes)
    pending=[]
    comparisons=[]
    files=[]
    for n,code,*objects in layout:
        problems.append(dict(slide=n,code=code,objects=objects))
    if preview:
        comparisons=compare(original,out,rows,problems,pending)
        files.extend(item['file'] for item in comparisons)
        files.extend(f.name for f in out.glob('page-*.png'))
    else:pending.append('Source and output renders not compared')
    for clip in clips:
        for flag in clip['flags']:problems.append(dict(slide=clip['slide'],**flag))
        key=clip['id']
        frames=sorted(out.glob(key+'-key-*.png'))
        check(len(frames)==3,'Incomplete motion proof')
        name=key+'-motion.png'
        sheet(frames,['First','Middle','Last'],out/name)
        files.extend([name,*[f.name for f in frames]])
        files.extend(f.name for f in out.glob(key+'-risk-*.png'))
    actions={
        'possible_crossing':'Check in slideshow and adjust the route or separate steps.',
        'unknown_bounds':'Inspect matched objects in slideshow.',
        'possible_blank':'Check the rendered page and restore missing content.',
        'check_rendered_text':'Compare the original wording, wrapping and clipping in the two renders.',
        'faint_text':'Restore visible text contrast or move the affected label.',
        'single_frame_flash':'Inspect this frame and its neighbors, then re-render the affected shot.',
        'abrupt_change':'Confirm an intentional cut or smooth the transition.',
        'internal_hold':'Confirm a planned pause or check for repeated frames.',
        'outside':'Inspect object bounds and move the object back into view.',
        'inspect_text_overlap':'Check both labels and separate their text areas.'}
    for problem in problems:problem['action']=actions.get(problem['code'],'Inspect the affected page.')
    return dict(sha256=digest(out/'result.pptx'),status='inspect' if problems else 'partial' if pending else 'checked',
                issues=problems,pending=pending,repairs=repairs,comparisons=comparisons,
                evidence={name:digest(out/name) for name in files},playback='untested')

def verify(gate,root,sha):
    check(gate['sha256']==sha,'Review belongs to another deck')
    for name,expected in gate['evidence'].items():
        f=(root/name).resolve()
        check(f.is_relative_to(root.resolve()) and f.is_file() and digest(f)==expected,'Missing or changed review evidence: '+name)
