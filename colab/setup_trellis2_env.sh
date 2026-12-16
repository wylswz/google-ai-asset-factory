#!/usr/bin/env bash
# One-shot TRELLIS.2 (image-to-3D, 4B, MIT) environment on Colab A100, after setup_cuda124.sh.
# Uses its own venv /content/t2 because TRELLIS.2 wants torch 2.6.0.
set -euo pipefail
CUDA=/content/cuda124/usr/local/cuda-12.4
export CUDA_HOME="$CUDA"
export FORCE_CUDA=1 TORCH_CUDA_ARCH_LIST="8.0" MAX_JOBS=8
export UV_LINK_MODE=copy
PY=/content/t2/bin/python
command -v uv >/dev/null || python3 -m pip install -q uv
[ -x "$PY" ] || uv venv --python 3.11 --seed /content/t2
export PATH="/content/t2/bin:$CUDA/bin:$PATH"   # CRITICAL: put venv bin (ninja!) on PATH for torch cpp_extension
$PY -m pip install -q torch==2.6.0 torchvision==0.21.0 xformers==0.0.29.post3 --index-url https://download.pytorch.org/whl/cu124
# Do NOT pin numpy<2 here: utils3d->plyfile 1.1.5 needs numpy>=2 and pip exits on the conflict.
export PIP_CONSTRAINT=/content/t2/constraints.txt
printf '%s\n' torch==2.6.0 torchvision==0.21.0 xformers==0.0.29.post3 > "$PIP_CONSTRAINT"
$PY -m pip install -q transformers==4.57.1 huggingface-hub==0.36.0 imageio imageio-ffmpeg tqdm easydict opencv-python-headless ninja trimesh tensorboard pandas lpips zstandard kornia timm pillow rembg onnxruntime scipy setuptools wheel
$PY -m pip install -q git+https://github.com/EasternJournalist/utils3d.git@9a4eb15e4021b67b12c460c7057d642626897ec8
[ -d /content/TRELLIS.2/.git ] || git clone -q -b main --recursive https://github.com/microsoft/TRELLIS.2.git /content/TRELLIS.2
$PY -m pip install -q /content/TRELLIS.2/o-voxel --no-build-isolation
$PY -m pip install -q git+https://github.com/JeffreyXiang/FlexGEMM.git --no-build-isolation
$PY -m pip install -q git+https://github.com/JeffreyXiang/CuMesh.git --no-build-isolation
$PY -m pip install -q git+https://github.com/NVlabs/nvdiffrast.git@v0.4.0 --no-build-isolation
$PY -m pip check
$PY -c "import torch, o_voxel, flex_gemm, cumesh, nvdiffrast.torch; torch.cuda.init(); print('T2_ENV_OK', torch.__version__)"
