import sys, os, time, json, traceback
from pathlib import Path
sys.path[:0] = ['/content/Hunyuan3D-2.1/hy3dshape', '/content/Hunyuan3D-2.1/hy3dpaint']
import torch, trimesh
import custom_rasterizer
import bpy
import types
import torchvision.transforms.functional as _tF
_ft = types.ModuleType('torchvision.transforms.functional_tensor')
for _n in dir(_tF):
    if not _n.startswith('__'): setattr(_ft, _n, getattr(_tF, _n))
sys.modules['torchvision.transforms.functional_tensor'] = _ft
from PIL import Image
t0=time.time()
print('import hy3dshape...', flush=True)
from hy3dshape.pipelines import Hunyuan3DDiTFlowMatchingPipeline
from textureGenPipeline import Hunyuan3DPaintPipeline, Hunyuan3DPaintConfig
print('imports ok', round(time.time()-t0,1), flush=True)
image = Image.open('/content/front.png').convert('RGBA')
out_dir=Path('/content/hy21_out'); out_dir.mkdir()
shape_obj = out_dir/'hy21_shape.obj'; shape_glb = out_dir/'hy21_shape.glb'
shape_verts = shape_faces = 0
if shape_obj.exists() and shape_obj.stat().st_size > 1024:
    print('reusing existing shape', shape_obj, flush=True)
else:
    print('loading shape pipeline', flush=True)
    shape_pipe = Hunyuan3DDiTFlowMatchingPipeline.from_pretrained('tencent/Hunyuan3D-2.1')
    print('shape loaded', round(time.time()-t0,1), 'peak', round(torch.cuda.max_memory_allocated()/2**30,2), flush=True)
    g = torch.Generator(device='cuda').manual_seed(42)
    mesh = shape_pipe(image=image, generator=g, num_inference_steps=50, octree_resolution=512, num_chunks=20000, output_type='trimesh')[0]
    shape_verts, shape_faces = len(mesh.vertices), len(mesh.faces)
    print('shape done', shape_verts, shape_faces, round(time.time()-t0,1), 'peak', round(torch.cuda.max_memory_allocated()/2**30,2), flush=True)
    mesh.export(str(shape_obj)); mesh.export(str(shape_glb))
    print('shape exported', shape_obj.stat().st_size, flush=True)
    del shape_pipe
torch.cuda.empty_cache()
print('loading paint pipeline', round(time.time()-t0,1), flush=True)
cfg = Hunyuan3DPaintConfig(max_num_view=6, resolution=512)
paint_pipe = Hunyuan3DPaintPipeline(cfg)
print('paint loaded', round(time.time()-t0,1), 'peak', round(torch.cuda.max_memory_allocated()/2**30,2), flush=True)
out_obj = out_dir/'hy21_textured.obj'
paint_mesh = out_dir/'hy21_shape_40k.obj'
if not paint_mesh.exists() or paint_mesh.stat().st_size < 1024:
    # Paint's built-in remesh calls trimesh.simplify_quadric_decimation positional, which fails with
    # current fast-simplification; and xatlas UV wrap on 700k faces hangs. Decimate to 40k ourselves.
    import fast_simplification, numpy as np
    m = trimesh.load(str(shape_obj), force='mesh')
    v, f = fast_simplification.simplify(m.vertices.astype(np.float32), m.faces, target_reduction=1.0 - 40000.0/len(m.faces))
    trimesh.Trimesh(vertices=v, faces=f, process=False).export(str(paint_mesh))
    print('decimated for paint', len(v), len(f), flush=True)
res = paint_pipe(mesh_path=str(paint_mesh), image_path=image, output_mesh_path=str(out_obj), use_remesh=False, save_glb=True)
print('paint result', res, round(time.time()-t0,1), flush=True)
out_glb = Path(str(res).replace('.obj','.glb'))
if not out_glb.is_file() or out_glb.stat().st_size < 1024:
    raise RuntimeError(f'Missing paint output: {out_glb}')
Path('/content/hy21.json').write_text(json.dumps(dict(model='Hunyuan3D-2.1', shapeVerts=shape_verts, shapeFaces=shape_faces, elapsed=round(time.time()-t0,1), output=str(out_glb)), indent=2))
print('HY21_DONE', round(time.time()-t0,1), flush=True)
