import bpy, math, sys, json
from pathlib import Path
from mathutils import Vector, Matrix
args=sys.argv[sys.argv.index('--')+1:]; src=Path(args[0]); out_prefix=Path(args[1])
bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=str(src))
scene=bpy.context.scene
meshes=[o for o in scene.objects if o.type=='MESH' and len(o.data.vertices)>100]
rigs=[o for o in scene.objects if o.type=='ARMATURE']
corners=[o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
lo=[min(c[i] for c in corners) for i in range(3)]; hi=[max(c[i] for c in corners) for i in range(3)]
center=Vector(((lo[i]+hi[i])/2 for i in range(3))); height=hi[2]-lo[2]
info=dict(name=src.name, triangles=sum(len(p.vertices)-2 for o in meshes for p in o.data.polygons),
          vertices=sum(len(o.data.vertices) for o in meshes), bounds=dict(min=[round(x,3) for x in lo], max=[round(x,3) for x in hi]),
          bones=[b.name for r in rigs for b in r.data.bones], skinned_meshes=[o.name for o in meshes if any(m.type=='ARMATURE' for m in o.modifiers)],
          images=[list(i.size) for i in bpy.data.images if i.size[0]>0])
Path(str(out_prefix)+'.report.json').write_text(json.dumps(info, ensure_ascii=False, indent=2))
scene.world=bpy.data.worlds.new('Studio'); scene.world.color=(.21,.23,.24)
scene.render.engine='CYCLES'; scene.cycles.samples=16; scene.cycles.use_denoising=True
scene.render.resolution_x=740; scene.render.resolution_y=960; scene.render.resolution_percentage=100
cam=bpy.data.objects.new('Lens',bpy.data.cameras.new('Lens')); scene.collection.objects.link(cam); scene.camera=cam
cam.data.type='ORTHO'; cam.data.ortho_scale=height*1.12
lights=[]
for name,energy,offset in [('Key',65,(-.8,-1,.95)),('Fill',19,(.9,-.6,.4)),('Edge',46,(.4,.8,1.1))]:
    light=bpy.data.objects.new(name,bpy.data.lights.new(name,'AREA')); light.data.energy=energy*height**2; light.data.size=.85*height
    scene.collection.objects.link(light); lights.append((light,offset))
for angle in (0,55,180):
    for obj,offset in [(cam,(0,-3,0)),*lights]:
        d=Vector(offset); d=Matrix.Rotation(math.radians(angle),3,'Z')@d
        obj.location=center+d*height; obj.rotation_euler=(-d).to_track_quat('-Z','Y').to_euler()
    scene.render.filepath=str(out_prefix)+f'-{angle}.png'; bpy.ops.render.render(write_still=True)
