"""Compile a dimensioned, Y-up assembly into portable glTF 2 binary. Pure Python."""
import argparse, json, math, re, struct
from pathlib import Path

def require(ok,message):
    if not ok:raise ValueError(message)

def num(x):
    return type(x) in (int,float) and math.isfinite(x) and abs(x)<=1e6

def vec(a):
    require(isinstance(a,(list,tuple)) and len(a)==3 and all(map(num,a)),'Expected three finite values')
    return a

def linear(c):
    require(isinstance(c,str) and re.fullmatch('#[a-fA-F0-9]{6}',c),'Supply a #RRGGBB color')
    return [v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in (x/255 for x in bytes.fromhex(c[1:]))]

def turn(x,y,z):
    x,y,z=(math.radians(v)/2 for v in (x,y,z))
    sx,sy,sz=map(math.sin,(x,y,z));cx,cy,cz=map(math.cos,(x,y,z))
    return [sx*cy*cz-cx*sy*sz,cx*sy*cz+sx*cy*sz,cx*cy*sz-sx*sy*cz,cx*cy*cz+sx*sy*sz]

def lathe(profile,n):
    """Rings in (radius,height) order. Hard splits preserve the profile's intentional creases."""
    require(2<=len(profile)<=512 and len(profile)*n<=100000,'Profile too small or complex')
    for pair in profile:
        require(len(pair)==2 and all(map(num,pair)) and pair[0]>=0,'Invalid profile point')
    vertices=[];normals=[];indices=[]
    angles=[(math.sin(i*math.tau/n),math.cos(i*math.tau/n)) for i in range(n)]
    for (r,h),(s,k) in zip(profile,profile[1:]):
        dh=k-h;dr=s-r
        length=math.hypot(dr,dh)
        require(length>1e-7 and max(r,s)>0,'Degenerate profile segment')
        base=len(vertices)
        for si,co in angles:
            normal=(si*dh/length,-dr/length,co*dh/length)
            vertices.extend([(si*r,h,co*r),(si*s,k,co*s)])
            normals.extend([normal,normal])
        for i in range(n):
            a=base+2*i;b=base+2*((i+1)%n)
            if r:indices.extend([a,b,a+1])
            if s:indices.extend([a+1,b,b+1])
    return vertices,normals,indices

def box(size,bevel,steps):
    # Project face grids onto a rounded box. One shared geometric normal on each seam.
    radii=[v/2 for v in vec(size)]
    require(num(bevel) and 0<=bevel<min(radii),'Bevel must be smaller than the shortest half-edge')
    inner=[r-bevel for r in radii]
    def axis(k):
        if not bevel:return [-radii[k],radii[k]]
        right=[inner[k]+bevel*i/steps for i in range(steps+1)]
        return [-v for v in right[::-1]]+right
    vertices=[];normals=[];indices=[]
    for k in range(3):
        u,v=(k+1)%3,(k+2)%3
        for sign in [-1,1]:
            a,b=axis(u),axis(v);base=len(vertices)
            for i,x in enumerate(a):
                for j,y in enumerate(b):
                    p=[0.,0.,0.];p[k]=sign*radii[k];p[u]=x;p[v]=y
                    if bevel:
                        core=[min(w,max(-w,t)) for w,t in zip(inner,p)]
                        diff=[t-c for t,c in zip(p,core)]
                        normal=[t/math.hypot(*diff) for t in diff]
                        p=[t+bevel*s for t,s in zip(core,normal)]
                    else:normal=[sign if l==k else 0 for l in range(3)]
                    vertices.append(p);normals.append(normal)
                    if i and j:
                        z=base+i*len(b)+j
                        tri=[z-len(b)-1,z-1,z,z-len(b)-1,z,z-len(b)]
                        indices.extend(tri if sign>0 else tri[::-1])
    return vertices,normals,indices

def geometry(part):
    kind=part['kind'];n=part.get('segments',80);steps=part.get('steps',4)
    require(type(n)==int and 8<=n<=512 and type(steps)==int and 1<=steps<=24,'Invalid tessellation')
    b=part.get('bevel',0)
    require(num(b) and b>=0,'Invalid bevel')
    if kind=='box':return box(part['size'],b,steps)
    if kind=='lathe':return lathe(part['profile'],n)
    require(kind in ('cylinder','ring'),'Use box, lathe, ring, cylinder or group')
    r=part['radius'];h=part['height']/2
    inside=part.get('inner',0)
    require(num(r) and num(h) and num(inside) and 0<=inside<r and h>0,'Invalid cylinder')
    require((inside>0)==(kind=='ring'),'Use inner radius for rings only')
    require(b<min((r-inside)/2,h),'Bevel too large for wall thickness')
    prof=[(inside,-h)]
    if b:
        for j in range(steps+1):
            a=j*math.pi/(steps*2);prof.append((r-b+b*math.sin(a),-h+b-b*math.cos(a)))
        prof+= [(x,-y) for x,y in prof[1:][::-1]]
    else:prof.extend([(r,-h),(r,h)])
    prof.append((inside,h))
    if inside:prof.append((inside,-h))
    return lathe(prof,n)

def build(scene):
    units=scene.get('units','m')
    require(units in ('m','cm','mm'),'Expected m, cm or mm')
    scale={'m':1.,'cm':.01,'mm':.001}[units]
    d=dict(asset={'version':'2.0','generator':'SceneDeck'},scene=0,scenes=[{'nodes':[]}],
           nodes=[],materials=[],meshes=[],accessors=[],bufferViews=[])
    blob=bytearray();names={};materials={};triangles=0
    def buffer(values,indices=False):
        offset=len(blob)
        if indices:
            blob.extend(struct.pack('<%dI'%len(values),*values))
        else:
            for point in values:blob.extend(struct.pack('<3f',*point))
        view=dict(buffer=0,byteOffset=offset,byteLength=len(blob)-offset,target=34963 if indices else 34962)
        a=dict(bufferView=len(d['bufferViews']),componentType=5125 if indices else 5126,
               count=len(values),type='SCALAR' if indices else 'VEC3')
        if not indices:
            a.update(min=list(map(min,zip(*values))),max=list(map(max,zip(*values))))
        d['bufferViews'].append(view);d['accessors'].append(a)
        return len(d['accessors'])-1
    for name,style in scene['materials'].items():
        metallic=style.get('metallic',0);rough=style.get('roughness',.42)
        require(all(num(x) and 0<=x<=1 for x in (metallic,rough)),'Invalid PBR parameters')
        pbr=dict(baseColorFactor=linear(style['color'])+[1.],metallicFactor=metallic,roughnessFactor=rough)
        materials[name]=len(d['materials'])
        d['materials'].append(dict(name=name,pbrMetallicRoughness=pbr,emissiveFactor=linear(style.get('emission','#000000'))))
    for p in scene['parts']:
        name=p['name'];kind=p['kind'];parent=p.get('parent')
        require(isinstance(name,str) and 0<len(name.encode())<=52,'Use short named components')
        require(parent is None or parent in names,'Declare the parent first')
        pos=vec(p.get('at',[0,0,0]));rot=vec(p.get('rotate',[0,0,0]))
        pivot=vec(p.get('pivot',[0,0,0]))
        mesh=None
        pattern=p.get('array',{'count':1})
        count=pattern['count']
        require(type(count)==int and 1<=count<=512 and len(names)+count<=4096,'Invalid array count')
        require(set(pattern)<={'count','angle','step'},'Unknown array option')
        step=vec(pattern.get('step',[0,0,0]));angle=pattern.get('angle',0)
        require(num(angle) and (count==1 or angle or any(step)),'Repeated parts need an offset or rotation')
        if kind!='group':
            vertices,normals,idx=geometry(p)
            triangles+=len(idx)//3*count
            require(triangles<=2500000,'Reduce tessellation or instance count')
            verts=[[(x-t)*scale for x,t in zip(pt,pivot)] for pt in vertices]
            require(p['material'] in materials,'Missing material for '+name)
            attrs=dict(POSITION=buffer(verts),NORMAL=buffer(normals))
            prim=dict(attributes=attrs,indices=buffer(idx,True),material=materials[p['material']])
            mesh=len(d['meshes']);d['meshes'].append(dict(name=name,primitives=[prim]))
        for j in range(count):
            label=name if count==1 else f'{name}_{j:03d}'
            require(label not in names,'Duplicate part '+label)
            theta=math.radians(angle*j);si,co=math.sin(theta),math.cos(theta)
            x,y,z=[u+v+j*w for u,v,w in zip(pos,pivot,step)]
            at=[(x*co+z*si)*scale,y*scale,(z*co-x*si)*scale]
            rx,ry,rz=rot
            require(not angle or not rz,'Put a rotated radial array under a separate group')
            node=dict(name=label,translation=at,rotation=turn(rx,ry+angle*j,rz))
            if mesh is not None:node['mesh']=mesh
            nodeid=names[label]=len(d['nodes']);d['nodes'].append(node)
            if parent is None:d['scenes'][0]['nodes'].append(nodeid)
            else:d['nodes'][names[parent]].setdefault('children',[]).append(nodeid)
    require(d['meshes'],'Assembly requires geometry')
    d['buffers']=[dict(byteLength=len(blob))]
    head=json.dumps(d,separators=(',',':'),allow_nan=False,ensure_ascii=False).encode()
    head+=b' '*(-len(head)%4)
    data=struct.pack('<4sII',b'glTF',2,28+len(head)+len(blob))+struct.pack('<I4s',len(head),b'JSON')+head+struct.pack('<I4s',len(blob),b'BIN\0')+blob
    return data,dict(nodes=len(names),meshes=len(d['meshes']),triangles=triangles,units=units,bytes=len(data))

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('spec',type=Path);cli.add_argument('out',type=Path)
    a=cli.parse_args()
    if a.out.suffix.lower()!='.glb':cli.error('Choose a fresh .glb')
    binary,stats=build(json.loads(a.spec.read_text(encoding='utf-8-sig')))
    with a.out.open('xb') as fp:fp.write(binary)
    print(json.dumps(stats,indent=2))
