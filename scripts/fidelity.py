"""Compare aligned reference and render silhouettes. No online inference or hidden segmentation."""
import argparse,json,math
from pathlib import Path
from PIL import Image,ImageChops,ImageStat

def check(ok,msg):
    if not ok:raise ValueError(msg)

def mask(im,mode,threshold):
    check(type(threshold)==int and 1<=threshold<=254,'Threshold must be 1–254')
    if mode=='alpha':
        check('A' in im.getbands() or 'transparency' in im.info,'Supply an alpha cutout or explicit grayscale masks')
        band=im.convert('RGBA').getchannel('A')
    else:
        check(mode=='mask','Use alpha or mask')
        band=im.convert('L')
    return band.point(lambda x:255 if x>=threshold else 0)

def measure(image):
    box=image.getbbox();w,h=image.size
    check(box,'Empty silhouette')
    x,y,r,b=box
    area=image.histogram()[255]
    check(area<w*h,'No background. Use cutouts or aligned masks.')
    return dict(center=[(x+r)/(2*w),(y+b)/(2*h)],extent=[(r-x)/w,(b-y)/h],
                area=area/(w*h),touches_border=x==0 or y==0 or r==w or b==h)

def compare(ref,test,mode='alpha',threshold=128,targets=None):
    ratio=ref.width/ref.height
    check(abs(test.width/test.height/ratio-1)<.005,'Match aspect ratio and camera crop before comparing')
    a=mask(ref,mode,threshold)
    b=mask(test,mode,threshold)
    if b.size!=a.size:b=b.resize(a.size,Image.Resampling.NEAREST)
    f,g=measure(a),measure(b)
    common=ImageChops.darker(a,b);merged=ImageChops.lighter(a,b)
    iou=common.histogram()[255]/merged.histogram()[255]
    dx,dy=[v-u for u,v in zip(f['center'],g['center'])]
    errs=[v/u-1 for u,v in zip(f['extent'],g['extent'])]
    # A second comparison separates silhouette discrepancies from framing.
    def normalized(layer):
        return layer.crop(layer.getbbox()).resize((256,256),Image.Resampling.NEAREST)
    u,v=normalized(a),normalized(b)
    aligned=ImageChops.darker(u,v).histogram()[255]/ImageChops.lighter(u,v).histogram()[255]
    metrics=dict(iou=iou,normalized_iou=aligned,center_error=math.hypot(dx,dy),
                 width_error=abs(errs[0]),height_error=abs(errs[1]))
    if common.getbbox() and mode=='alpha':
        src=ref.convert('RGB');dst=test.convert('RGB').resize(ref.size)
        delta=ImageStat.Stat(ImageChops.difference(src,dst),common).mean
        metrics['mean_rgb_error']=sum(delta)/765.
    checks=[]
    for k,value in (targets or {}).items():
        check(k in metrics and type(value) in (int,float) and math.isfinite(value) and value>=0,'Invalid tolerance '+k)
        if k.endswith('iou'):
            check(value<=1,'IoU must be at most one')
            if metrics[k]<value:checks.append(k)
        elif metrics[k]>value:checks.append(k)
    return dict(reference=f,render=g,offset=[dx,dy],relative_size=errs,metrics=metrics,
                outside_tolerance=checks,clipped=f['touches_border'] or g['touches_border'])

def propose(take,report,stop):
    check(not report['clipped'],'Do not infer a full size from cropped silhouettes.')
    hits=[s for s in take['stops'] if s['id']==stop]
    check(len(hits)==1,'Specify one existing stop')
    pose=hits[0]
    check('lens_mm' not in pose,'Run cinema.py before FOV calibration')
    a,b=report['relative_size']
    check(abs((1+a)/(1+b)-1)<.10,'Check shape or orientation before calibrating the camera.')
    size_factor=math.sqrt((1+a)*(1+b))
    check(.6<size_factor<1.7,'Large size mismatch. Check reference units and pose.')
    field=pose.get('fov',38)
    fov=math.degrees(2*math.atan(math.tan(math.radians(field)*.5)*size_factor))
    shift=pose.get('shift',0)
    old=report['render']['center'][0]
    target=report['reference']['center'][0]
    shift=target-.5-(old-.5-shift)/size_factor
    check(abs(shift)<.48 and 4<fov<145,'Required FOV or shift outside range')
    pose.update(shift=shift,fov=fov)
    from timeline import compile_take
    compile_take(take)
    return take

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('reference',type=Path);p.add_argument('render',type=Path)
    p.add_argument('--mode',choices=['alpha','mask'],default='alpha')
    p.add_argument('--threshold',type=int,default=128)
    for field in ('tolerances','take','output'):p.add_argument('--'+field,type=Path)
    p.add_argument('--stop')
    args=p.parse_args()
    load=lambda f:json.loads(f.read_text(encoding='utf-8-sig'))
    if any([args.take,args.stop,args.output]) and not all([args.take,args.stop,args.output]):p.error('Use --take, --stop and --output together')
    with Image.open(args.reference) as src,Image.open(args.render) as dst:
        report=compare(src,dst,args.mode,args.threshold,load(args.tolerances) if args.tolerances else None)
    print(json.dumps(report,indent=2))
    if args.output:
        candidate=propose(load(args.take),report,args.stop)
        with args.output.open('x',encoding='utf8') as stream:json.dump(candidate,stream,ensure_ascii=False,indent=2)
    raise SystemExit(int(bool(report['outside_tolerance'])))
