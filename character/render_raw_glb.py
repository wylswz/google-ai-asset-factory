"""Render front/55/back clay+color previews of a GLB. blender -b --python render_glb.py -- x.glb [yaw]"""
import json, math, sys
from pathlib import Path
import bpy
from mathutils import Matrix, Vector
args = sys.argv[sys.argv.index("--")+1:]
path = Path(args[0]).resolve(); yaw = float(args[1]) if len(args)>1 else 0.0
out_prefix = Path(args[2]).resolve() if len(args)>2 else path.with_suffix("")
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(path))
scene = bpy.context.scene
objects = [o for o in scene.objects if o.type == "MESH"]
rigs = [o for o in scene.objects if o.type == "ARMATURE"]
corners = [o.matrix_world @ Vector(c) for o in objects for c in o.bound_box]
low, high = [Vector(fun(axis) for axis in zip(*corners)) for fun in (min, max)]
center = (low + high) / 2; height = max((high-low).z, (high-low).y, (high-low).x)
info = dict(name=path.name, triangles=sum(len(p.vertices)-2 for o in objects for p in o.data.polygons),
            bounds=list(high-low), bones=[b.name for r in rigs for b in r.data.bones],
            images=[list(i.size) for i in bpy.data.images if i.size[0]], actions=[a.name for a in bpy.data.actions])
Path(str(out_prefix)+".inspect.json").write_text(json.dumps(info, indent=2))
scene.world = bpy.data.worlds.new("Studio"); scene.world.color = (.21,.23,.24)
scene.render.engine = "CYCLES"; scene.cycles.samples = 8; scene.cycles.use_denoising = True
scene.render.resolution_x = 740; scene.render.resolution_y = 960; scene.render.resolution_percentage = 100
cam = bpy.data.objects.new("Lens", bpy.data.cameras.new("Lens")); scene.collection.objects.link(cam); scene.camera = cam
cam.data.type = "ORTHO"; cam.data.ortho_scale = height * 1.15
clay = bpy.data.materials.new("Untextured"); clay.use_nodes = True
clay.node_tree.nodes["Principled BSDF"].inputs[0].default_value = (.46,.44,.39,1)
lights = []
for name, energy, offset in [("Key",65,(-.8,-1,.95)),("Fill",19,(.9,-.6,.4)),("Edge",46,(.4,.8,1.1))]:
    light = bpy.data.objects.new(name, bpy.data.lights.new(name,"AREA"))
    light.data.energy = energy * height**2; light.data.size = .85 * height
    scene.collection.objects.link(light); lights.append((light, offset))
for angle in (0,55,180):
    for obj, offset in [(cam,(0,-3,0)), *lights]:
        direction = Vector(offset); direction = Matrix.Rotation(math.radians(angle+yaw), 3, 'Z') @ direction
        obj.location = center + direction * height
        obj.rotation_euler = (-direction).to_track_quat('-Z','Y').to_euler()
    modes = ["clay","color"] if (info["images"] or any(o.data.color_attributes for o in objects)) else ["clay"]
    for mode in modes:
        bpy.context.view_layer.material_override = clay if mode=="clay" else None
        scene.render.filepath = f"{out_prefix}-{mode}-{angle}.png"
        bpy.ops.render.render(write_still=True)
