"""Google AI Asset Factory · Blender headless GLB finalizer.

Run in Blender background mode:
  blender --background --factory-startup \
      --python scripts/finalize_glb.py -- \
      --input raw.glb --out final.glb --report report.json \
      --height 1.8 --tris 20000 --texture 1024 --yaw-deg 0 \
      --preview-prefix work/lantern/preview/lantern --name lantern

What it does:
  1. Joins all meshes, applies transforms, welds duplicate vertices, fixes normals;
  2. Rotates yaw around Blender Z so the model faces Blender -Y (glTF +Z);
  3. Scales uniformly to the target height (or --max-dim) and puts the bottom center at origin;
  4. Collapse-decimates to the triangle budget, preserving UVs and materials;
  5. Resizes textures to the target edge length and packs them back into the GLB;
  6. Exports glTF 2.0 GLB (Y-up) plus a JSON report and optional multi-angle previews.

Coordinate convention:
  - Blender: Z up, front -Y.
  - glTF / Three.js: Y up, front +Z.
  - Origin at bottom center, units in meters.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector


def parse_args() -> argparse.Namespace:
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    p = argparse.ArgumentParser(description="Finalize an image-to-3D GLB for a game/engine asset library.")
    p.add_argument("--input", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--report", default="")
    p.add_argument("--name", default="")
    p.add_argument("--category", default="prop")
    p.add_argument("--height", type=float, default=2.0, help="Target height in meters (Z axis)")
    p.add_argument("--max-dim", action="store_true", help="Normalize by largest bounding-box edge instead of height")
    p.add_argument("--tris", type=int, default=20000, help="Target triangle budget")
    p.add_argument("--min-tris", type=int, default=0, help="Decimation floor (validation hint only)")
    p.add_argument("--texture", type=int, default=1024, help="Max texture edge length")
    p.add_argument("--yaw-deg", type=float, default=0.0, help="Extra rotation around Blender Z")
    p.add_argument("--pitch-deg", type=float, default=0.0, help="Extra rotation around Blender X")
    p.add_argument("--merge-dist", type=float, default=0.0005)
    p.add_argument("--no-merge", action="store_true")
    p.add_argument("--no-decimate", action="store_true")
    p.add_argument("--preview-prefix", default="")
    p.add_argument("--preview-size", type=int, default=512)
    p.add_argument("--preview-samples", type=int, default=24)
    p.add_argument("--no-preview", action="store_true")
    return p.parse_args(argv)


def log(msg: str) -> None:
    print(f"[finalize] {msg}", flush=True)


def clear_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def import_glb(path: Path) -> list:
    bpy.ops.import_scene.gltf(filepath=str(path))
    return [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]


def select_only(obj) -> None:
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def join_meshes(meshes: list):
    if not meshes:
        raise SystemExit("输入 GLB 中没有网格对象")
    for obj in meshes:
        select_only(obj)
        # Make multi-user mesh data single-user before join/transform_apply.
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    select_only(meshes[0])
    for obj in meshes[1:]:
        obj.select_set(True)
    if len(meshes) > 1:
        bpy.ops.object.join()
    return bpy.context.view_layer.objects.active


def clean_mesh(obj, merge_dist: float, do_merge: bool) -> None:
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    # Remove loose vertices and degenerate faces.
    loose = [v for v in bm.verts if not v.link_faces]
    if loose:
        bmesh.ops.delete(bm, geom=loose, context="VERTS")
    if do_merge:
        bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=merge_dist)
    deg_faces = [f for f in bm.faces if f.calc_area() < 1e-10]
    if deg_faces:
        bmesh.ops.delete(bm, geom=deg_faces, context="FACES")
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(me)
    bm.free()
    me.update()


def apply_rotation(obj, yaw_deg: float, pitch_deg: float) -> None:
    select_only(obj)
    obj.rotation_mode = "XYZ"
    obj.rotation_euler = (math.radians(pitch_deg), 0.0, math.radians(yaw_deg))
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)


def mesh_bounds(me) -> tuple[Vector, Vector]:
    coords = [v.co for v in me.vertices]
    if not coords:
        raise SystemExit("网格为空")
    xs = [c.x for c in coords]
    ys = [c.y for c in coords]
    zs = [c.z for c in coords]
    return Vector((min(xs), min(ys), min(zs))), Vector((max(xs), max(ys), max(zs)))


def normalize_transform(me, target: float, use_max_dim: bool) -> None:
    lo, hi = mesh_bounds(me)
    size = hi - lo
    if use_max_dim:
        src = max(size.x, size.y, size.z)
    else:
        src = size.z
    if src <= 1e-9:
        raise SystemExit("网格尺寸为零，无法归一化")
    s = target / src
    me.transform(Matrix.Scale(s, 4))
    lo2, hi2 = mesh_bounds(me)
    cx = (lo2.x + hi2.x) * 0.5
    cy = (lo2.y + hi2.y) * 0.5
    me.transform(Matrix.Translation((-cx, -cy, -lo2.z)))
    me.update()


def triangle_count(me) -> int:
    me.calc_loop_triangles()
    return len(me.loop_triangles)


def decimate_to_budget(obj, target_tris: int) -> None:
    me = obj.data
    current = triangle_count(me)
    if current <= target_tris:
        log(f"面数 {current} <= 预算 {target_tris}，不减面")
        return
    ratio = max(0.01, min(1.0, target_tris / float(current)))
    mod = obj.modifiers.new(name="AssetDecimate", type="DECIMATE")
    mod.decimate_type = "COLLAPSE"
    mod.ratio = ratio
    mod.use_collapse_triangulate = True
    select_only(obj)
    bpy.ops.object.modifier_apply(modifier=mod.name)
    after = triangle_count(obj.data)
    log(f"减面 {current} -> {after}（ratio={ratio:.4f}，目标 {target_tris}）")


def resize_textures(limit: int) -> list[dict]:
    images = []
    for img in bpy.data.images:
        if img.source not in {"FILE", "GENERATED"} or img.size[0] == 0:
            # Skip Render Result / Viewer and other non-image datablocks.
            if img.type != "IMAGE":
                continue
        w, h = int(img.size[0]), int(img.size[1])
        if w == 0 or h == 0:
            continue
        if max(w, h) > limit:
            scale = limit / float(max(w, h))
            nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
            try:
                img.scale(nw, nh)
                if not img.packed_file:
                    try:
                        img.pack()
                    except Exception:
                        pass
                log(f"贴图 {img.name}: {w}x{h} -> {nw}x{nh}")
            except Exception as exc:  # pragma: no cover - defensive
                log(f"警告：贴图 {img.name} 缩放失败：{exc}")
        images.append({"name": img.name, "width": int(img.size[0]), "height": int(img.size[1])})
    return images


def polish_materials() -> list[dict]:
    mats = []
    for mat in bpy.data.materials:
        if not mat.use_nodes or mat.node_tree is None:
            continue
        bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is not None:
            # Avoid over-glossy AI materials when no roughness texture is present.
            linked = {l.from_node for l in mat.node_tree.links if l.to_node == bsdf}
            if bsdf.inputs["Roughness"].is_linked is False and not any(n.type == "TEX_IMAGE" for n in linked):
                if bsdf.inputs["Roughness"].default_value < 0.35:
                    bsdf.inputs["Roughness"].default_value = 0.62
            if bsdf.inputs["Metallic"].is_linked is False and abs(bsdf.inputs["Metallic"].default_value) < 1e-4:
                bsdf.inputs["Metallic"].default_value = 0.0
        textures = []
        for node in mat.node_tree.nodes:
            if node.type == "TEX_IMAGE" and node.image is not None:
                textures.append({"image": node.image.name, "size": [int(node.image.size[0]), int(node.image.size[1])]})
        mats.append({"name": mat.name, "textures": textures})
    return mats


def mesh_metrics(obj) -> dict:
    me = obj.data
    me.calc_loop_triangles()
    bm = bmesh.new()
    bm.from_mesh(me)
    boundary = sum(1 for e in bm.edges if e.is_boundary)
    non_manifold = sum(1 for e in bm.edges if not e.is_manifold)
    verts = len(bm.verts)
    edges = len(bm.edges)
    faces = len(bm.faces)
    bm.free()
    lo, hi = mesh_bounds(me)
    size = hi - lo
    return {
        "vertices": verts,
        "edges": edges,
        "faces": faces,
        "triangles": len(me.loop_triangles),
        "boundaryEdges": boundary,
        "nonManifoldEdges": non_manifold,
        "watertight": boundary == 0 and non_manifold == 0,
        "uvLayers": [uv.name for uv in me.uv_layers],
        "hasUv": len(me.uv_layers) > 0,
        "dimensionsBlenderZUpMeters": {
            "widthX": round(size.x, 4),
            "depthY": round(size.y, 4),
            "heightZ": round(size.z, 4),
        },
        "dimensionsEngineYUpMeters": {
            "widthX": round(size.x, 4),
            "heightY": round(size.z, 4),
            "depthZ": round(size.y, 4),
        },
        "minZ": round(lo.z, 5),
    }


def export_glb(obj, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    select_only(obj)
    bpy.ops.export_scene.gltf(
        filepath=str(out_path),
        export_format="GLB",
        use_selection=True,
        export_apply=True,
        export_yup=True,
        export_animations=False,
        export_cameras=False,
        export_lights=False,
        export_materials="EXPORT",
    )


def setup_preview_scene(obj, size: int, samples: int) -> tuple:
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = False
    scene.render.resolution_x = size
    scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False

    world = bpy.data.worlds.new("PreviewWorld")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg is not None:
        bg.inputs[0].default_value = (0.62, 0.62, 0.64, 1.0)
        bg.inputs[1].default_value = 0.55
    scene.world = world

    lo, hi = mesh_bounds(obj.data)
    center = (lo + hi) * 0.5
    radius = max((hi - lo).length * 0.5, 0.1)

    cam_data = bpy.data.cameras.new("PreviewCam")
    cam_data.lens = 70
    cam = bpy.data.objects.new("PreviewCam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    def add_light(name: str, loc: Vector, energy: float, size_m: float, color=(1.0, 1.0, 1.0)):
        data = bpy.data.lights.new(name, type="AREA")
        data.energy = energy
        data.size = size_m
        data.color = color
        light = bpy.data.objects.new(name, data)
        light.location = loc
        scene.collection.objects.link(light)
        direction = center - light.location
        light.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        return light

    add_light("Key", center + Vector((-radius * 2.2, -radius * 2.2, radius * 2.4)), 110 * radius * radius, radius * 1.8, (1.0, 0.96, 0.9))
    add_light("Fill", center + Vector((radius * 2.4, -radius * 1.6, radius * 0.6)), 42 * radius * radius, radius * 2.2, (0.86, 0.92, 1.0))
    add_light("Rim", center + Vector((radius * 1.0, radius * 2.4, radius * 2.0)), 75 * radius * radius, radius * 1.6, (0.9, 0.96, 1.0))

    def aim(azimuth_deg: float, elevation_deg: float) -> None:
        az = math.radians(azimuth_deg)
        el = math.radians(elevation_deg)
        dist = radius * 4.6
        # Azimuth 0 looks from Blender -Y towards +Y (the model front).
        x = center.x + dist * math.sin(az) * math.cos(el)
        y = center.y - dist * math.cos(az) * math.cos(el)
        z = center.z + dist * math.sin(el)
        cam.location = Vector((x, y, z))
        cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()

    return cam, aim


def render_previews(obj, prefix: Path, size: int, samples: int) -> list[str]:
    cam, aim = setup_preview_scene(obj, size, samples)
    outputs = []
    prefix.parent.mkdir(parents=True, exist_ok=True)
    views = [("front", 0.0, 3.0), ("threequarter", 35.0, 12.0), ("back", 180.0, 8.0)]
    for label, az, el in views:
        aim(az, el)
        path = Path(f"{prefix}_{label}.png")
        bpy.context.scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        outputs.append(str(path))
        log(f"预览渲染：{path}")
    return outputs


def main() -> None:
    args = parse_args()
    t0 = time.time()
    raw_path = Path(args.input).expanduser().resolve()
    out_path = Path(args.out).expanduser().resolve()
    if not raw_path.is_file():
        raise SystemExit(f"找不到输入 GLB：{raw_path}")

    log(f"导入 {raw_path}")
    clear_scene()
    meshes = import_glb(raw_path)
    log(f"网格对象数：{len(meshes)}")
    obj = join_meshes(meshes)
    obj.name = args.name or out_path.stem
    obj.data.name = f"{obj.name}_mesh"

    clean_mesh(obj, args.merge_dist, not args.no_merge)
    if abs(args.yaw_deg) > 1e-6 or abs(args.pitch_deg) > 1e-6:
        apply_rotation(obj, args.yaw_deg, args.pitch_deg)
    normalize_transform(obj.data, args.height, args.max_dim)
    if not args.no_decimate:
        decimate_to_budget(obj, args.tris)
        normalize_transform(obj.data, args.height, args.max_dim)
    images = resize_textures(args.texture)
    materials = polish_materials()

    metrics = mesh_metrics(obj)
    export_glb(obj, out_path)
    previews: list[str] = []
    if not args.no_preview and args.preview_prefix:
        previews = render_previews(obj, Path(args.preview_prefix).expanduser().resolve(), args.preview_size, args.preview_samples)

    report = {
        "schemaVersion": 1,
        "name": obj.name,
        "category": args.category,
        "sourceRaw": str(raw_path),
        "outputGlb": str(out_path),
        "outputBytes": out_path.stat().st_size if out_path.is_file() else 0,
        "orientation": "glTF Y-up, front +Z, origin at bottom-center; Blender Z-up front -Y",
        "targets": {
            "heightM": args.height,
            "normalizeByMaxDim": args.max_dim,
            "maxTris": args.tris,
            "maxTexture": args.texture,
            "yawDeg": args.yaw_deg,
            "pitchDeg": args.pitch_deg,
        },
        "metrics": metrics,
        "materials": materials,
        "images": images,
        "previews": previews,
        "elapsedSec": round(time.time() - t0, 2),
    }
    warnings = []
    if metrics["triangles"] > args.tris * 1.08:
        warnings.append(f"三角面 {metrics['triangles']} 超出预算 {args.tris}")
    if not metrics["hasUv"]:
        warnings.append("缺少 UV 层，贴图无法正确显示")
    if not images:
        warnings.append("没有检测到贴图（仅几何体/顶点色）")
    if metrics["boundaryEdges"] > 0:
        warnings.append(f"存在 {metrics['boundaryEdges']} 条开放边界（需目检破洞）")
    report["warnings"] = warnings

    report_path = Path(args.report).expanduser().resolve() if args.report else out_path.with_suffix(".report.json")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"导出完成：{out_path}（{report['outputBytes'] / 1024:.1f} KB）")
    log(f"三角面 {metrics['triangles']} | 顶点 {metrics['vertices']} | 开放边界 {metrics['boundaryEdges']}")
    for w in warnings:
        log(f"警告：{w}")
    log(f"报告：{report_path}")


if __name__ == "__main__":
    main()
