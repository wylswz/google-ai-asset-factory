import os, sys, time, json
from pathlib import Path
from contextlib import ExitStack
from unittest.mock import patch
os.environ['OPENCV_IO_ENABLE_OPENEXR']='1'
os.environ['PYTORCH_CUDA_ALLOC_CONF']='expandable_segments:True'
os.environ.setdefault('ATTN_BACKEND','xformers')
os.environ.setdefault('SPARSE_ATTN_BACKEND','xformers')
os.environ.setdefault('SPARSE_CONV_BACKEND','flex_gemm')
sys.path.insert(0,'/content/TRELLIS.2')
import torch
from PIL import Image
from trellis2.pipelines import Trellis2ImageTo3DPipeline
from trellis2.pipelines import rembg
import o_voxel
t0=time.time()
img = Image.open('/content/front.png').convert('RGBA')
if img.getchannel('A').getextrema()[0] == 255:
    raise ValueError('Expected transparent front.png')
print('loading TRELLIS.2-4B', flush=True)
with ExitStack() as loading:
    loading.enter_context(patch.object(rembg, 'BiRefNet', return_value=None))
    pipeline = Trellis2ImageTo3DPipeline.from_pretrained('microsoft/TRELLIS.2-4B')
pipeline.cuda()
print('loaded', round(time.time()-t0,1), 'peak', round(torch.cuda.max_memory_allocated()/2**30,2), flush=True)
mesh = pipeline.run(img, seed=42, preprocess_image=True, pipeline_type='1024_cascade')[0]
if len(mesh.faces) > 16_777_216:
    mesh.simplify(16_777_216)
print('generated', len(mesh.vertices), len(mesh.faces), round(time.time()-t0,1), flush=True)
glb = o_voxel.postprocess.to_glb(
    vertices=mesh.vertices, faces=mesh.faces, attr_volume=mesh.attrs, coords=mesh.coords,
    attr_layout=mesh.layout, aabb=[[-0.5,-0.5,-0.5],[0.5,0.5,0.5]], voxel_size=mesh.voxel_size,
    decimation_target=150000, texture_size=2048, remesh=True, remesh_band=1, remesh_project=0, use_tqdm=True)
out = Path('/content/trellis2.glb')
glb.export(str(out), extension_webp=True)
print('TRELLIS2_DONE', out.stat().st_size, round(time.time()-t0,1), flush=True)
Path('/content/trellis2.json').write_text(json.dumps(dict(model='TRELLIS.2-4B', elapsed=round(time.time()-t0,1), bytes=out.stat().st_size, peakGiB=round(torch.cuda.max_memory_allocated()/2**30,2)), indent=2))
