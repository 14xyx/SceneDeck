"""Blender 4.x studio orbit for a static, self-contained GLB; pass arguments after --."""
import argparse, math, sys, json, struct
from pathlib import Path
import bpy
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import strokes
from mathutils import Matrix,Vector

p=argparse.ArgumentParser()
p.add_argument('model',type=Path)
p.add_argument('directory',type=Path)
p.add_argument('--size',type=int,default=800)
p.add_argument('--samples',type=int,default=5)
p.add_argument('--frames',type=int,default=1)
p.add_argument('--elevation',type=float,default=20)
p.add_argument('--lift',type=float,default=10)
p.add_argument('--angle',type=float,default=-15)
p.add_argument('--sweep',type=float,default=30)
p.add_argument('--zoom',type=float,default=1.0)
p.add_argument('--clear',action='store_true')
p.add_argument('--tracks',type=Path,help='timeline.py tracks.json, 16:9 output, size is width')
p.add_argument('--denoise',action='store_true',help='Use a Cycles denoiser when available')
p.add_argument('--clip',help='Restrict rendering to a single track id')
p.add_argument('--proof',action='store_true',help='Render three keyframes per track')
p.add_argument('--watch',action='append',default=[],help='Named mesh that must stay inside the frame, repeat per mesh')
p.add_argument('--bounds-only',action='store_true',help='Check every animated frame without rendering')
a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
if not (64<=a.size<=4096 and a.size%2==0 and 1<=a.frames<=3600 and a.samples>0 and a.zoom>0):
    p.error('Choose an even size (64–4096), 1–3600 frames, positive samples and zoom')
if (a.watch or a.bounds_only) and not a.tracks:p.error('--watch and --bounds-only require --tracks')
raw=a.model.read_bytes()
if raw[:4]!=b'glTF':p.error('Expected GLB')
m=json.loads(raw[20:20+struct.unpack_from('<I',raw,12)[0]])
if any('uri' in v for k in ['buffers','images'] for v in m.get(k,[])):p.error('Pack all assets inside the GLB')
a.directory.mkdir(parents=True,exist_ok=False)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(a.model.resolve()))
s=bpy.context.scene
for obj in list(s.objects):
    if obj.type in {'CAMERA','LIGHT'}:bpy.data.objects.remove(obj,do_unlink=True)
    elif obj.animation_data:obj.animation_data_clear()
bpy.context.view_layer.update()
pts=[o.matrix_world@Vector(c) for o in s.objects if o.type=='MESH' for c in o.bound_box]
lo,hi=[Vector([f(t) for t in zip(*pts)]) for f in (min,max)]
scale=2/max(hi-lo)
center=(lo+hi)/2
for o in s.objects:
    if not o.parent:
        o.location=(o.location-center)*scale
        o.scale*=scale
s.render.engine='CYCLES'
s.cycles.samples=a.samples
s.cycles.max_bounces=2
s.cycles.use_denoising=False
if a.denoise:
    import _cycles
    supported=getattr(_cycles,'with_openimagedenoise',False)
    if callable(supported):supported=supported()
    if supported:
        s.cycles.denoiser='OPENIMAGEDENOISE'
        s.cycles.use_denoising=True
    else:print('Denoiser unavailable. Rendering without denoising.',flush=True)
s.cycles.use_adaptive_sampling=False
s.render.use_persistent_data=True
s.render.resolution_x=s.render.resolution_y=a.size
s.render.resolution_percentage=100
s.render.film_transparent=a.clear
s.render.image_settings.file_format='PNG'
s.render.image_settings.color_mode='RGBA' if a.clear else 'RGB'
s.render.image_settings.compression=12
s.world=bpy.data.worlds.new('Studio')
s.world.color=(.17,.115,.092)
s.view_settings.view_transform='AgX'
s.view_settings.look='AgX - Medium High Contrast'
def aim(obj,xyz):
    obj.location=xyz
    obj.rotation_euler=(-obj.location).to_track_quat('-Z','Y').to_euler()
lights=[]
for xyz,power,col,w,h in [((-3,-3,4),480,(1,.83,.64),3.5,1.1),((3,-2,1.8),190,(.74,.8,1),1,3.5),((1,3,3),520,(1,.59,.27),3,.55),((0,-4,.1),48,(1,.7,.56),3,.45)]:
    bpy.ops.object.light_add(type='AREA')
    l=bpy.context.object
    aim(l,xyz)
    lights.append((l,power))
    l.data.energy=power
    l.data.color=col
    l.data.shape='RECTANGLE'
    l.data.size=w
    l.data.size_y=h
if not a.clear:
    bpy.ops.mesh.primitive_plane_add(size=200,location=(0,0,(lo.z-center.z)*scale-.002))
    mat=bpy.data.materials.new('Oxide')
    mat.use_nodes=True
    surf=mat.node_tree.nodes.get('Principled BSDF')
    surf.inputs['Base Color'].default_value=(.13,.018,.012,1)
    surf.inputs['Roughness'].default_value=.57
    bpy.context.object.data.materials.append(mat)
bpy.ops.object.camera_add()
cam=s.camera=bpy.context.object
cam.data.lens=60
if a.tracks:
    import re
    tracks=json.loads(a.tracks.read_text(encoding='utf8'))
    if a.clip:tracks=[r for r in tracks if r['id']==a.clip]
    if not tracks or a.size%32:p.error('Select an existing clip and a width divisible by 32')
    s.render.resolution_y=a.size*9//16
    cam.data.sensor_fit='VERTICAL'
    cam.data.dof.use_dof=True
    from cinema import RIGS
    look=tracks[0].get('look',{})
    if any(tr.get('look',{})!=look for tr in tracks):raise ValueError('Use one lighting setup per take')
    cam.data.dof.aperture_fstop=look.get('fstop',4)
    rig_name=look.get('rig','studio')
    factors=RIGS[rig_name]
    lights=[(obj,power*mult) for (obj,power),mult in zip(lights,factors)]
    if rig_name in ('daylight','bright'):
        lights[0][0].data.color=(1.,.96,.90)
        lights[2][0].data.color=(.88,.94,1.)
        s.world.color=(.16,.18,.21)
    if rig_name in ('amber','night'):
        lights[0][0].data.color=(1.,.59,.29) if rig_name=='amber' else (.38,.59,1.)
        s.world.color=(.035,.025,.04)
    if rig_name in ('portrait','shafts'):
        lights[0][0].data.size=1.8 if rig_name=='portrait' else .65
    if not a.clear and 'ground' in look:
        def linear(v):
            x=v/255.
            return x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4
        surf.inputs['Base Color'].default_value=tuple(linear(c) for c in bytes.fromhex(look['ground'][1:]))+(1.,)
    # Scale and recenter the complete assembly before capturing local rest matrices.
    bpy.context.view_layer.update()
    rig={}
    trails=strokes.setup(tracks[0].get("trails",[]))
    from bpy_extras.object_utils import world_to_camera_view
    bounds=[]
    for name in a.watch:
        if name not in s.objects or s.objects[name].type!='MESH':raise ValueError('Watch a mesh name in the imported GLB: '+name)
    if a.bounds_only and not a.watch:raise ValueError('--bounds-only requires --watch')
    for tr in tracks:
        for binding in tr.get('bindings',[]):
            name=binding['node']
            if name not in s.objects or s.objects[name].type not in ('MESH','EMPTY'):
                raise ValueError('No mesh or empty named '+name+' in this asset')
            obj=s.objects[name]
            rig[name]=(obj,obj.matrix_basis.copy())
    for tr in tracks:
        if not re.fullmatch('[a-zA-Z0-9_-]+',tr['id']):p.error('Bad clip ID')
        directory=a.directory/tr['id']
        directory.mkdir()
        frames=tr['frames']
        proof_indices={0,len(frames)//2,len(frames)-1,*tr.get('cue_frames',[])}
        for j,f in enumerate(frames):
            if not a.bounds_only and a.proof and j not in proof_indices:continue
            strokes.update(trails,f)
            for obj,base in rig.values():obj.matrix_basis=base
            if rig:bpy.context.view_layer.update()
            for binding in tr.get('bindings',[]):
                obj=rig[binding['node']][0]
                axis={'x':Vector((1,0,0)),'y':Vector((0,0,1)),'z':Vector((0,-1,0))}[binding['axis']]
                value=f[binding['channel']]
                prop=binding['property']
                if prop=='move':
                    # Distances in the normalized scene, along a parent-relative axis.
                    length=(obj.parent.matrix_world.to_3x3()@axis).length if obj.parent else 1.
                    obj.matrix_basis=Matrix.Translation(axis*(value/max(length,1e-8)))@obj.matrix_basis
                elif prop=='rotate':obj.matrix_basis=obj.matrix_basis@Matrix.Rotation(math.radians(value),4,axis)
                elif prop=='scale':obj.matrix_basis=obj.matrix_basis@Matrix.Scale(value,4,axis)
                else:raise ValueError('Unknown binding property')
                bpy.context.view_layer.update()
            def world(v):return Vector((v[0],-v[2],v[1]))
            cam.location=world(f['eye'])
            cam.rotation_euler=(world(f['target'])-cam.location).to_track_quat('-Z','Y').to_euler()
            cam.data.lens=cam.data.sensor_height/(2*math.tan(math.radians(f['fov'])*.5))
            cam.data.shift_x=-f['shift']*16/9
            cam.data.dof.focus_distance=f['focus']
            phase=math.tau*f['phase']
            for k,(lamp,energy) in enumerate(lights):
                lamp.data.energy=energy*f.get('key',1.)*f.get('exposure',1.)*(1+.045*f.get('ambient_motion',1)*math.sin(phase+k))
            aim(lights[0][0],(-3+.25*f.get('ambient_motion',1)*math.sin(phase)+1.55*f.get('sweep',0),-3,4))
            if a.watch:
                bpy.context.view_layer.update()
                for name in a.watch:
                    obj=s.objects[name]
                    pts=[world_to_camera_view(s,cam,obj.matrix_world@Vector(pt)) for pt in obj.bound_box]
                    extents=[min(v.x for v in pts),min(v.y for v in pts),max(v.x for v in pts),max(v.y for v in pts)]
                    bounds.append(dict(clip=tr['id'],frame=j,node=name,box=extents,
                                       center=[.5+f['shift'],.5],depth=min(v.z for v in pts)))
            if a.bounds_only:continue
            s.render.filepath=str((directory/f'{j:04d}.png').resolve())
            bpy.ops.render.render(write_still=True)
    if bounds:(a.directory/'bounds.json').write_text(json.dumps(bounds),encoding='utf8')
    print('SceneDeck sequence complete')
for f in range(0 if a.tracks else a.frames):
    phase=math.tau*f/a.frames
    az=math.radians(a.angle+a.sweep*math.sin(phase))
    el=math.radians(a.elevation+a.lift*(1-math.cos(phase)))
    dist=4.6/a.zoom
    aim(cam,(dist*math.cos(el)*math.sin(az),-dist*math.cos(el)*math.cos(az),dist*math.sin(el)))
    s.render.filepath=str((a.directory/f'{f:04d}.png').resolve())
    bpy.ops.render.render(write_still=True)
