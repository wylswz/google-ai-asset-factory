import argparse, bpy, math, sys, json
from pathlib import Path
from mathutils import Vector, Matrix
parser=argparse.ArgumentParser()
parser.add_argument('src',type=Path)
parser.add_argument('prefix',type=Path)
parser.add_argument('--pose',type=Path,required=True)
parser.add_argument('--height',type=float,required=True)
parser.add_argument('--joints',type=int,required=True)
parser.add_argument('--max-tris',type=int,required=True)
parser.add_argument('--max-tex',type=int,required=True)
parser.add_argument('--check-only',action='store_true')
args=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
src=args.src.resolve(); out_prefix=args.prefix.resolve()
out_prefix.parent.mkdir(exist_ok=True,parents=True)
pose=json.loads(args.pose.read_text())
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(src))
scene=bpy.context.scene
rig,=[o for o in scene.objects if o.type=='ARMATURE']
meshes=[o for o in scene.objects if o.type=='MESH' and o.find_armature()==rig]
triangles=sum(len(p.vertices)-2 for o in meshes for p in o.data.polygons)
if not 0 < triangles <= args.max_tris or len(rig.data.bones)!=args.joints:
    raise ValueError('Empty skin or unexpected triangle/joint count')
if any(max(im.size)>args.max_tex for im in bpy.data.images):
    raise ValueError('Oversize texture')
for o in meshes:
    for v in o.data.vertices:
        groups=[g for g in v.groups if g.weight!=0]
        if (not 1<=len(groups)<=4 or any(o.vertex_groups[g.group].name not in rig.data.bones
                or not 0<g.weight<=1 for g in groups) or abs(sum(g.weight for g in groups)-1)>.001):
            raise ValueError(f'Bad skin: {o.name} vertex {v.index}')
def eval_pts():
    dg=bpy.context.evaluated_depsgraph_get()
    pts=[]
    for o in meshes:
        eo=o.evaluated_get(dg); me=eo.to_mesh(); mw=o.matrix_world
        pts += [mw @ v.co for v in me.vertices]; eo.to_mesh_clear()
    return pts
rest=eval_pts()
height=max(p.z for p in rest)-min(p.z for p in rest)
if abs(height-args.height)>.002 or abs(min(p.z for p in rest))>.002:
    raise ValueError('Height or foot origin mismatch')
# pose: raise left arm, bend right elbow, lift left leg, bow spine, turn head
def rot(name, axis, deg):
    pb=rig.pose.bones.get(name)
    if not pb: raise ValueError('Missing bone '+name)
    pb.rotation_mode='XYZ'
    e=list(pb.rotation_euler); e['XYZ'.index(axis)] += math.radians(deg); pb.rotation_euler=e
print('rest bounds', [round(x,2) for x in [min(p.x for p in rest),max(p.x for p in rest),min(p.y for p in rest),max(p.y for p in rest),min(p.z for p in rest),max(p.z for p in rest)]])
def displacement():
    bpy.context.view_layer.update()
    distances=[(p-q).length for p,q in zip(rest,eval_pts(),strict=True)]
    if not all(map(math.isfinite,distances)) or not .001*height < max(distances) < 2*height:
        raise ValueError('Invalid or ineffective pose')
    return max(distances)

motion={}
for n,a,d in pose:
    rot(n,a,d)
    motion[n]=displacement()
    rig.pose.bones[n].matrix_basis.identity()
for n,a,d in pose:
    rot(n,a,d)
report=dict(triangles=triangles,joints=len(rig.data.bones),height=height,displacement=motion,combined=displacement())
Path(str(out_prefix)+'.pose.json').write_text(json.dumps(report,indent=2))
if args.check_only:
    print(report)
    sys.exit(0)
bpy.context.view_layer.update()
posed=eval_pts(); maxmove=max((p-q).length for p,q in zip(rest,posed)); moved=sum(1 for p,q in zip(rest,posed) if (p-q).length>0.01)
print('posed max displacement', round(maxmove,3), 'moved verts', moved, '/', len(rest))
# render rest and posed side by side-ish
scene.world=bpy.data.worlds.new('Studio'); scene.world.color=(.21,.23,.24)
scene.render.engine='CYCLES'; scene.cycles.samples=8; scene.cycles.use_denoising=True
scene.render.resolution_x=740; scene.render.resolution_y=960; scene.render.resolution_percentage=100
cam=bpy.data.objects.new('Lens',bpy.data.cameras.new('Lens')); scene.collection.objects.link(cam); scene.camera=cam
cam.data.type='ORTHO'; cam.data.ortho_scale=height*1.3
center=Vector((0,0,height/2))
for name,energy,offset in [('Key',65,(-.8,-1,.95)),('Fill',19,(.9,-.6,.4)),('Edge',46,(.4,.8,1.1))]:
    light=bpy.data.objects.new(name,bpy.data.lights.new(name,'AREA'))
    light.data.energy=energy*1.775**2; light.data.size=.85*1.775
    scene.collection.objects.link(light)
    d=Vector(offset); light.location=center+d*1.775; light.rotation_euler=(-d).to_track_quat('-Z','Y').to_euler()
d=Vector((0,-3,0.1)); cam.location=center+d; cam.rotation_euler=(-d).to_track_quat('-Z','Y').to_euler()
for pb in rig.pose.bones: pb.rotation_euler=(0,0,0)
bpy.context.view_layer.update()
scene.render.filepath=str(out_prefix)+'-rest.png'; bpy.ops.render.render(write_still=True)
for n,a,d_ in pose:
    rot(n,a,d_)
bpy.context.view_layer.update()
scene.render.filepath=str(out_prefix)+'-posed.png'; bpy.ops.render.render(write_still=True)
