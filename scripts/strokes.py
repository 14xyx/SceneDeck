"""Arc-length sampled trail for diagram routes and surface strokes. Coordinates in normalized Y-up space."""
import math,bisect

def validate_paths(spec,stops):
    out=spec.get('trails',[])
    if not isinstance(out,list):raise ValueError('trails must be a list')
    for item in out:
        c=item['channel']
        if not all(c in k.get('channels',{}) and 0<=k['channels'][c]<=1 for k in stops):
            raise ValueError('Trail progress must be a channel in [0,1]')
        pts=item['points']
        if not 2<=len(pts)<=10000 or not all(len(v)==3 and all(type(x) in (int,float) and math.isfinite(x) for x in v) for v in pts):
            raise ValueError('Need 2–10000 finite XYZ points')
        if any(math.dist(p,q)<1e-8 for p,q in zip(pts,pts[1:])):raise ValueError('Remove coincident trail points')
        width=item.get('radius',.008)
        if not 0<width<1:raise ValueError('Invalid trail radius')
        rgb=item.get('color',[1,.48,.035])
        if len(rgb)!=3 or not all(0<=x<=1 for x in rgb):raise ValueError('Expected three linear RGB values in [0,1]')
    return out

def sample(points,progress):
    length=[0.]
    for a,b in zip(points,points[1:]):length.append(length[-1]+math.dist(a,b))
    s=progress*length[-1]
    i=min(len(points)-2,max(0,bisect.bisect_right(length,s)-1))
    t=(s-length[i])/(length[i+1]-length[i])
    return [x+t*(y-x) for x,y in zip(points[i],points[i+1])]

def setup(items):
    import bpy
    built=[]
    for item in items:
        pts=[(x,-z,y) for x,y,z in item['points']]
        curve=bpy.data.curves.new('Trace','CURVE')
        curve.dimensions='3D';curve.bevel_depth=item.get('radius',.008);curve.bevel_resolution=3
        curve.bevel_factor_mapping_end='SPLINE'
        spline=curve.splines.new('POLY')
        spline.points.add(len(pts)-1)
        for q,p in zip(spline.points,pts):q.co=(*p,1.)
        line=bpy.data.objects.new('Trace',curve)
        bpy.context.scene.collection.objects.link(line)
        material=bpy.data.materials.new('Trace pigment')
        material.diffuse_color=(*item.get('color',[1,.48,.035]),1.)
        curve.materials.append(material)
        marker=None
        if item.get('marker',True):
            bpy.ops.mesh.primitive_uv_sphere_add(segments=24,ring_count=12,radius=curve.bevel_depth*1.85)
            marker=bpy.context.object
            marker.data.materials.append(material)
        built.append((item['channel'],line,marker,pts))
    return built

def update(built,frame):
    for name,line,marker,pts in built:
        ratio=frame[name]
        line.hide_render=ratio<=0
        line.data.bevel_factor_end=ratio
        if marker:
            marker.location=sample(pts,ratio)
            marker.hide_render=not 0<ratio<1
