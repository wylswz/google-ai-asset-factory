import sys, os, time, json, types
from pathlib import Path
os.environ.setdefault('ATTN_BACKEND','xformers')
os.environ.setdefault('SPCONV_ALGO','native')
sys.path[:0] = ['/content/TRELLIS', '/content/ext/nvdiffrast', '/content/ext/diffoctreerast']
k = types.ModuleType('kaolin'); ku = types.ModuleType('kaolin.utils'); kt = types.ModuleType('kaolin.utils.testing')
kt.check_tensor = lambda t, *a, **kw: True
sys.modules.update({'kaolin': k, 'kaolin.utils': ku, 'kaolin.utils.testing': kt})
import torch
from PIL import Image
from trellis.pipelines import TrellisImageTo3DPipeline
from trellis.utils import postprocessing_utils
t0=time.time()
print('loading TRELLIS image-large', flush=True)
pipeline = TrellisImageTo3DPipeline.from_pretrained('microsoft/TRELLIS-image-large')
pipeline.cuda()
print('loaded', round(time.time()-t0,1), 'peak', round(torch.cuda.max_memory_allocated()/2**30,2), flush=True)
image = Image.open('/content/front.png').convert('RGBA')
outputs = pipeline.run(image, seed=42, formats=['gaussian','mesh'],
    sparse_structure_sampler_params={'steps':12,'cfg_strength':7.5},
    slat_sampler_params={'steps':12,'cfg_strength':7.5})
print('generated', round(time.time()-t0,1), 'peak', round(torch.cuda.max_memory_allocated()/2**30,2), flush=True)
mesh = outputs['mesh'][0]
print('mesh', len(mesh.vertices), len(mesh.faces), flush=True)
glb = postprocessing_utils.to_glb(outputs['gaussian'][0], outputs['mesh'][0], simplify=0.9, texture_size=1024)
glb.export('/content/trellis1.glb')
print('TRELLIS1_DONE', round(time.time()-t0,1), flush=True)
Path('/content/trellis1.json').write_text(json.dumps(dict(model='TRELLIS-image-large', verts=len(mesh.vertices), faces=len(mesh.faces), elapsed=round(time.time()-t0,1), peakGiB=round(torch.cuda.max_memory_allocated()/2**30,2)), indent=2))
