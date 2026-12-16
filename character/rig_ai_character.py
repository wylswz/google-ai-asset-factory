"""Rig a static AI-generated character GLB to a CC0 KinemIQ humanoid rig.

The built-in `robe` profile is calibrated for the bundled 66-bone KinemIQ mannequin
at 1.82 m for a long-robed stylized character. Recalibrate its masks and landmarks
before reusing it for a different body type or costume.

- Normalizes to target height, feet on Z=0, front -Y (Blender) = +Z glTF.
- Rebuilds arm rest pose down to a relaxed A-pose; reuses all 66 bones.
- Binds with a deterministic distance-envelope skin (top 4 influences, normalized),
  because Blender bone-heat fails on AI meshes with split UV seams.
"""
import argparse, bpy, math, sys, collections
import numpy as np
from pathlib import Path
from mathutils import Vector, Matrix

parser = argparse.ArgumentParser()
parser.add_argument('raw', type=Path)
parser.add_argument('out', type=Path)
parser.add_argument('--rig', type=Path, required=True)
parser.add_argument('--profile', choices=['generic','robe'], default='generic')
parser.add_argument('--height', type=float, required=True)
parser.add_argument('--arm-deg', type=float)
parser.add_argument('--split-hands', action='store_true')
parser.add_argument('--max-tris', type=int, default=0)
parser.add_argument('--max-tex', type=int, default=0)
parser.add_argument('--blend', type=Path)
args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
RAW, OUT, MAN = args.raw.resolve(), args.out.resolve(), args.rig.resolve()
HEIGHT, MAX_TRIS, MAX_TEX = args.height, args.max_tris, args.max_tex
robe = args.profile == 'robe'
if args.split_hands and not robe:
    parser.error('--split-hands requires the fitted robe profile')
ARM_DOWN_DEG = args.arm_deg if args.arm_deg is not None else (76 if robe else 0)
if not (0 < HEIGHT < 1000 and -90 <= ARM_DOWN_DEG <= 90 and min(MAX_TRIS, MAX_TEX) >= 0):
    parser.error('Invalid height, arm angle or budget')
if OUT.suffix != '.glb' or OUT in (RAW, MAN) or (args.blend and args.blend.suffix != '.blend'):
    parser.error('Use separate .glb and .blend output paths')
if not robe and ARM_DOWN_DEG:
    parser.error('Generic rigs must already match the mesh rest pose')

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(RAW))
meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
if not meshes or any(o.type == 'ARMATURE' for o in bpy.context.scene.objects):
    raise ValueError('Expected static source mesh')
# join all meshes into one body, preserving materials/UVs
bpy.ops.object.select_all(action='DESELECT')
for o in meshes: o.select_set(True)
bpy.ops.object.parent_clear(type='CLEAR_KEEP_TRANSFORM')
body = meshes[0]
bpy.context.view_layer.objects.active = body
if len(meshes) > 1:
    bpy.ops.object.join()
body.name = 'Robe_Body' if robe else 'Body'
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
if MAX_TRIS > 0 and len(body.data.polygons) > MAX_TRIS:
    before_n = len(body.data.polygons)
    mod_d = body.modifiers.new('BudgetDecimate', 'DECIMATE')
    mod_d.decimate_type = 'COLLAPSE'
    mod_d.ratio = MAX_TRIS / before_n
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.modifier_apply(modifier=mod_d.name)
    print('[rig] decimated', before_n, '->', len(body.data.polygons))
if MAX_TEX > 0:
    for img in bpy.data.images:
        if img.size[0] > MAX_TEX or img.size[1] > MAX_TEX:
            w,h = img.size; k = MAX_TEX / max(w,h)
            img.scale(max(1,int(w*k)), max(1,int(h*k)))
            print('[rig] resized image', img.name, (w,h), '->', img.size[:])
pts = [v.co.copy() for v in body.data.vertices]
lo = Vector((min(p[i] for p in pts) for i in range(3)))
hi = Vector((max(p[i] for p in pts) for i in range(3)))
scale = HEIGHT / (hi.z - lo.z)
cx = (lo.x + hi.x) / 2
cy = (lo.y + hi.y) / 2
for v in body.data.vertices:
    v.co = Vector(((v.co.x - cx) * scale, (v.co.y - cy) * scale, (v.co.z - lo.z) * scale))
body.data.update()
print('[rig] normalized body', len(body.data.vertices), 'verts', len(body.data.polygons), 'faces')

if args.split_hands:
    # Cut only the two isolated cuffs. The scabbard behind the left hip
    # crosses the same height, so never slice the whole body horizontally.
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(body.data)
    unit = HEIGHT / 1.82
    for sign, suffix in ((1, 'l'), (-1, 'r')):
        def in_sleeve(v):
            x,y,z = v.co / unit
            return sign*x > .237 and -.16 < y < .095 and .67 < z < 1.01
        verts = {v for v in bm.verts if in_sleeve(v)}
        edges = {e for v in verts for e in v.link_edges}
        faces = {f for v in verts for f in v.link_faces}
        plane = .916 * unit
        cut = bmesh.ops.bisect_plane(bm, geom=[*verts,*edges,*faces],
            plane_co=(0,0,plane), plane_no=(0,0,1), dist=.00001)
        rim = [v.co for v in cut['geom_cut'] if isinstance(v,bmesh.types.BMVert)]
        if len(rim) < 8:
            raise ValueError('Could not locate cuff ' + suffix)
        center = (Vector(tuple(min(p[i] for p in rim) for i in range(3))) +
                  Vector(tuple(max(p[i] for p in rim) for i in range(3)))) * .5
        body['robe_cuff_'+suffix] = [center.x, center.z, -center.y]
        print('[rig] cuff', suffix, center)
        bmesh.ops.delete(bm, geom=[v for v in verts if v.co.z < plane - .00001], context='VERTS')
    bm.to_mesh(body.data)
    bm.free()
    body.data.update()

# import KinemIQ rig, keep armature only
before = set(bpy.context.scene.objects)
bpy.ops.import_scene.gltf(filepath=str(MAN))
new = [o for o in bpy.context.scene.objects if o not in before]
rig, = [o for o in new if o.type == 'ARMATURE']
rig.animation_data_clear()
for bone in rig.pose.bones:
    bone.matrix_basis.identity()
# clear parent keep world
bpy.ops.object.select_all(action='DESELECT')
rig.select_set(True); bpy.context.view_layer.objects.active = rig
bpy.ops.object.parent_clear(type='CLEAR_KEEP_TRANSFORM')
for o in list(bpy.data.objects):
    if o is not rig and o is not body:
        bpy.data.objects.remove(o, do_unlink=True)
assert all(o is rig or o is body for o in bpy.context.scene.objects), [o.name for o in bpy.context.scene.objects]
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
if robe:
    rig.data.transform(Matrix.Scale(HEIGHT / 1.82, 4))
bpy.context.view_layer.update()

# rotate arm chains down around global Y to match relaxed A-pose
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode='EDIT')
eb = rig.data.edit_bones
for side, sign in (('_l', 1), ('_r', -1)) if robe else ():
    chain = []
    for b in eb:
        p = b
        cur = b
        while cur.parent:
            if cur.parent.name == 'upperarm' + side:
                chain.append(b); break
            cur = cur.parent
        if b.name == 'upperarm' + side:
            chain.append(b)
    pivot = eb['upperarm' + side].head.copy()
    ang = math.radians(ARM_DOWN_DEG) * sign
    R = Matrix.Rotation(ang, 4, 'Y')
    transform = Matrix.Translation(pivot) @ R @ Matrix.Translation(-pivot)
    targets = [(b, transform @ b.matrix.copy()) for b in chain]
    for b, matrix in targets:
        b.matrix = matrix
bpy.ops.object.mode_set(mode='OBJECT')
for n in ('upperarm_l','lowerarm_l','hand_l','upperarm_r','hand_r','thigh_l','calf_l','foot_l','Head') if robe else ():
    b = rig.data.bones[n]
    print('[rig] bone', n, [round(x,3) for x in b.head_local], [round(x,3) for x in b.tail_local])

# distance-envelope weights (exclude root/helper bones)
deform = [b for b in rig.data.bones if b.use_deform and not (robe and b.name == 'root')]
TORSO = {'pelvis','spine_01','spine_02','spine_03','neck_01','Head'}
ARM_PREFIX = ('clavicle','upperarm','lowerarm','hand','index','middle','pinky','ring','thumb')
LEG_PREFIX = ('thigh','calf','foot','ball')
segs = []
for b in deform:
    if robe and 'leaf' in b.name:
        continue
    segs.append((b.name, b.head_local.copy(), b.tail_local.copy()))
def seg_dist(p, a, b):
    ab = b - a
    denom = ab.length_squared
    t = 0.0 if denom < 1e-12 else max(0.0, min(1.0, (p - a).dot(ab) / denom))
    return (p - (a + ab * t)).length
for vg in list(body.vertex_groups): body.vertex_groups.remove(vg)
groups = {b.name: body.vertex_groups.new(name=b.name) for b in deform}
POWER = 4.5
EPS = 0.015 * HEIGHT / 1.82
weights = np.zeros((len(body.data.vertices), len(groups)), dtype=np.float32)
names = list(groups)
indices = {name:i for i,name in enumerate(names)}
max_inf = 0
def smooth(x):
    t = max(0., min(1., x))
    return t*t*(3-2*t)

for v in body.data.vertices:
    p = v.co * (1.82 / HEIGHT)
    ax = abs(p.x)
    side = '_l' if p.x >= 0 else '_r'
    if robe and p.z < .24:
        # The calf and foot share an endpoint; distance alone binds the heel
        # to both. Blend up the boot shaft and flex only ahead of the instep.
        shaft = min(1., max(0., (p.z - .035) / .19))
        toe = smooth((-p.y - .015) / .115)
        weights[v.index, indices['calf'+side]] = shaft
        weights[v.index, indices['foot'+side]] = (1-shaft)*(1-toe)
        weights[v.index, indices['ball'+side]] = (1-shaft)*toe
        continue
    # back-protruding sword/scabbard/ribbon and back robe panel follow torso only
    boot = p.z < 0.50
    back_accessory = not boot and p.y > 0.135
    leg_cx, leg_cy = (0.114, 0.036)
    near_leg = math.hypot(ax - leg_cx, p.y - leg_cy) < 0.145
    arm_edge = max(.167, min(.245, .245 - .43 * (p.z - .92)))
    arm_ok = not back_accessory and ax > arm_edge and .65 < p.z < 1.53
    sleeve = arm_ok and p.z < 1.20
    leg_ok = boot or (not back_accessory and p.z < 1.04 and near_leg)
    allowed = []
    for name, a, b in segs:
        if not robe or (name in TORSO and not boot and not sleeve):
            allowed.append((name, a, b))
        elif name.endswith('_l') or name.endswith('_r'):
            base = name.rsplit('_', 1)[0]
            if sleeve and name.endswith(side) and base in ('upperarm','lowerarm','hand'):
                allowed.append((name, a, b))
            elif not sleeve and base.startswith(ARM_PREFIX) and name.endswith(side) and arm_ok:
                allowed.append((name, a, b))
            elif not sleeve and base.startswith(LEG_PREFIX) and name.endswith(side) and leg_ok:
                allowed.append((name, a, b))
    if not allowed:
        raise ValueError('No eligible bones; check rig profile')
    ds = [(seg_dist(v.co, a, b), name) for name, a, b in allowed]
    if robe and not sleeve and .40 <= p.z < 1.04:
        # Split the coat gradually between pelvis and thighs. A hard cylinder
        # cuts across the same cloth panel when the knee comes up.
        leg = smooth((1.04-p.z)/.32) * (1-smooth((p.y-.09)/.065))
        left = smooth((p.x+.075)/.15)
        knee = .70 * smooth((.61-p.z)/.21)
        weights[v.index, indices['pelvis']] = 1-leg
        for suffix, portion in [('_l',left),('_r',1-left)]:
            weights[v.index,indices['thigh'+suffix]] = leg*portion*(1-knee)
            weights[v.index,indices['calf'+suffix]] = leg*portion*knee
        continue
    if robe and sleeve and p.z < 1.06:
        # Fused fingers cannot follow independent digit tracks.
        hand = 0 if args.split_hands else min(1., max(0., (.94 - p.z) / .09))
        weights[v.index,indices['hand'+side]] = hand
        weights[v.index,indices['lowerarm'+side]] = 1-hand
        continue
    ds.sort(key=lambda x: x[0])
    top = ds[:4]
    ws = [(name, 1.0 / ((d + EPS) ** POWER)) for d, name in top]
    s = sum(w for _, w in ws)
    for name,w in ws:
        weights[v.index,indices[name]] = w/s

# Smooth across adjacent faces including split UV seams before pruning.
coords = np.array([v.co[:] for v in body.data.vertices])
_, ids = np.unique(coords, axis=0, return_inverse=True)
ids = ids.ravel()
edges = ids[np.array([e.vertices[:] for e in body.data.edges])]
src, dst = np.concatenate([edges,edges[:,::-1]]).T
counts = np.bincount(ids)
degree = np.maximum(1, np.bincount(dst, minlength=len(counts)))
field = np.zeros((len(counts),len(names)), dtype=np.float32)
np.add.at(field, ids, weights)
field /= counts[:,None]
for _ in range(10):
    neighbors = np.zeros_like(field)
    for j in range(len(names)):
        neighbors[:,j] = np.bincount(dst, field[src,j], minlength=len(field))
    field = .5 * (field + neighbors / degree[:,None])
for v in body.data.vertices:
    row = field[ids[v.index]]
    kept = [(names[j], float(row[j])) for j in row.argsort()[-4:] if row[j] > .005]
    if not kept:
        raise ValueError(f'No weights for vertex {v.index}')
    s2 = sum(w for _, w in kept)
    for n, w in kept:
        groups[n].add([v.index], w / s2, 'REPLACE')
    max_inf = max(max_inf, len(kept))
body.parent = rig
body.matrix_parent_inverse = rig.matrix_world.inverted()
mod = body.modifiers.new('Armature', 'ARMATURE'); mod.object = rig
print('[rig] envelope bound verts', len(body.data.vertices), 'max influences', max_inf)

# verify every vertex sum ~1
bad = 0; hist = collections.Counter()
for v in body.data.vertices:
    ws = [g.weight for g in v.groups if g.weight > 0]
    hist[len(ws)] += 1
    if not ws or abs(sum(ws) - 1) > 1e-3: bad += 1
print('[rig] weight check bad', bad, 'hist', dict(hist))
if bad or max_inf > 4:
    raise ValueError('Invalid binding')

OUT.parent.mkdir(parents=True, exist_ok=True)
bpy.ops.object.select_all(action='DESELECT')
body.select_set(True); rig.select_set(True); bpy.context.view_layer.objects.active = rig
if args.blend:
    args.blend.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(args.blend.resolve()))
bpy.ops.export_scene.gltf(filepath=str(OUT), export_format='GLB', use_selection=True,
                          export_skins=True, export_all_influences=False, export_animations=False,
                          export_extras=args.split_hands)
print('[rig] EXPORTED', OUT, OUT.stat().st_size)
