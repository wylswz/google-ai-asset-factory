import sys, time, json
from pathlib import Path
sys.path.insert(0, '/content/TripoSG')
import numpy as np, torch, trimesh
from PIL import Image
from transformers import Dinov2Model, BitImageProcessor
from triposg.models.transformers.triposg_transformer import TripoSGDiTModel
from triposg.models.autoencoders.autoencoder_kl_triposg import TripoSGVAEModel
from triposg.schedulers.scheduling_rectified_flow import RectifiedFlowScheduler
from triposg.pipelines.pipeline_triposg import TripoSGPipeline
t0=time.time(); repo='VAST-AI/TripoSG'
print('loading TripoSG (manual components)', flush=True)
scheduler = RectifiedFlowScheduler.from_pretrained(repo, subfolder='scheduler')
transformer = TripoSGDiTModel.from_pretrained(repo, subfolder='transformer')
vae = TripoSGVAEModel.from_pretrained(repo, subfolder='vae')
image_encoder = Dinov2Model.from_pretrained(repo, subfolder='image_encoder_dinov2')
feature_extractor = BitImageProcessor.from_pretrained(repo, subfolder='feature_extractor_dinov2')
print('components loaded', round(time.time()-t0,1), flush=True)
pipe = TripoSGPipeline(vae=vae, transformer=transformer, scheduler=scheduler, image_encoder_dinov2=image_encoder, feature_extractor_dinov2=feature_extractor).to('cuda', torch.float16)
print('pipeline on cuda', round(time.time()-t0,1), 'peak', round(torch.cuda.max_memory_allocated()/2**30,2), flush=True)
front = Image.open('/content/front.png').convert('RGBA')
image = front.crop(front.getbbox())
size = int(max(image.size)/0.9)
canvas = Image.new('RGB', (size,size), 'white')
canvas.paste(image, ((size-image.width)//2, (size-image.height)//2), image)
g = torch.Generator(device='cuda').manual_seed(42)
out = pipe(image=canvas, generator=g, num_inference_steps=50, guidance_scale=7.0, use_flash_decoder=False)
v, f = out.samples[0]
mesh = trimesh.Trimesh(vertices=v.astype(np.float32), faces=np.ascontiguousarray(f), process=False)
mesh.export('/content/triposg.glb')
print('EXPORTED', len(v), len(f), round(time.time()-t0,1), flush=True)
Path('/content/triposg.json').write_text(json.dumps(dict(model='TripoSG', verts=len(v), faces=len(f), elapsed=round(time.time()-t0,1), peakGiB=round(torch.cuda.max_memory_allocated()/2**30,2))))
