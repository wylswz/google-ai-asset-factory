"""Remove floor/backdrop geometry produced by text-to-3D generators."""
import sys
from pathlib import Path
import bpy, bmesh
argv = sys.argv[sys.argv.index("--")+1:]
src, dst = Path(argv[0]), Path(argv[1])
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(src))
total_removed = 0
for obj in [o for o in bpy.context.scene.objects if o.type == "MESH"]:
    bm = bmesh.new(); bm.from_mesh(obj.data); bm.verts.ensure_lookup_table()
    def bounds(verts):
        if not verts: return None
        vals=[[v.co.x for v in verts],[v.co.y for v in verts],[v.co.z for v in verts]]
        lo=[min(a) for a in vals]; hi=[max(a) for a in vals]
        return lo, hi, [hi[i]-lo[i] for i in range(3)]
    def components(verts):
        seen=set(); out=[]
        for v in verts:
            if v.index in seen: continue
            stack=[v]; comp=[]; seen.add(v.index)
            while stack:
                x=stack.pop(); comp.append(x)
                for e in x.link_edges:
                    y=e.other_vert(x)
                    if y.index not in seen:
                        seen.add(y.index); stack.append(y)
            out.append(comp)
        return out
    allv = bm.verts[:]
    lo0, hi0, dims0 = bounds(allv); S=max(dims0)
    comps = components(allv)
    drop=set()
    # 1) large flat horizontal sheets (floor/backdrop); their thin axis is vertical here
    vaxis = 2
    for idx, comp in enumerate(comps):
        if len(comp) < 16: continue
        lo, hi, d = bounds(comp)
        ds=sorted(d)
        if ds[0] <= 0.04*S and ds[1] >= 0.25*S and ds[2] >= 0.25*S:
            drop.add(idx)
            vaxis = min(range(3), key=lambda i: d[i])
    # 2) flat fragments lying in the bottom slab (floor is often split into many UV islands)
    keep=[v for i,c in enumerate(comps) if i not in drop for v in c]
    lo1, hi1, dims1 = bounds(keep or allv)
    H=max(dims1); bottom=min(lo1[vaxis], min(v.co for v in [])) if False else lo1[vaxis]
    # anchor bottom to the dominant flat slab if the first pass removed sheets
    flat_new=[c for idx,c in enumerate(comps) if idx in drop]
    if flat_new:
        bottom=min(bounds(c)[0][vaxis] for c in flat_new)
    for idx, comp in enumerate(comps):
        if idx in drop: continue
        lo, hi, d = bounds(comp)
        if lo[vaxis] <= bottom + 0.03*H and d[vaxis] <= 0.02*H:
            drop.add(idx)
    if drop:
        dv=[v for idx in drop for v in comps[idx]]
        total_removed += len(dv)
        print(f"[strip-ground] {obj.name}: drop {len(drop)} components ({len(dv)} verts) of {len(comps)}")
        bmesh.ops.delete(bm, geom=dv, context="VERTS")
        bm.to_mesh(obj.data); obj.data.update()
    bm.free()
print(f"[strip-ground] removed {total_removed} verts")
dst.parent.mkdir(parents=True, exist_ok=True)
bpy.ops.export_scene.gltf(filepath=str(dst), export_format="GLB", export_materials="EXPORT", export_image_format="AUTO")
