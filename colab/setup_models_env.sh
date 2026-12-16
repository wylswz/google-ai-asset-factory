#!/usr/bin/env bash
# One-shot optional environment for TripoSG + Hunyuan3D-2.1 (shape + paint) + TRELLIS v1.
# Target: fresh Colab A100, uv-managed Python 3.11 virtualenv at /content/models.
# Run AFTER setup_cuda124.sh. The torch 2.6 upgrade needs a fresh GPU smoke test.
set -euo pipefail
CUDA=/content/cuda124/usr/local/cuda-12.4
export CUDA_HOME="$CUDA" PATH="$CUDA/bin:/content/models/bin:$PATH"
export FORCE_CUDA=1 TORCH_CUDA_ARCH_LIST="8.0" MAX_JOBS=8
PY=/content/models/bin/python
command -v uv >/dev/null || python3 -m pip install -q uv
[ -x "$PY" ] || uv venv --python 3.11 --seed /content/models
cat > /content/constraints_models.txt <<'EOF'
torch==2.6.0
torchvision==0.21.0
plyfile==1.1.3
numpy==1.26.4
transformers==4.57.1
diffusers==0.37.1
huggingface-hub==0.36.0
tokenizers==0.22.1
safetensors==0.4.5
xformers==0.0.29.post3
peft==0.22.0
pillow==11.3.0
EOF
C="-c /content/constraints_models.txt"
$PY -m pip install -q $C torch torchvision xformers --index-url https://download.pytorch.org/whl/cu124
$PY -m pip install -q $C transformers diffusers peft httpx setuptools wheel
$PY -m pip install -q $C ninja pybind11 nvidia-cuda-nvcc-cu12==12.4.131 'accelerate' einops timm omegaconf scikit-image scipy pyyaml trimesh rembg onnxruntime 'opencv-python-headless<4.12' imageio easydict xatlas pymeshlab pygltflib open3d configargparse psutil torchmetrics pytorch-lightning==1.9.5 realesrgan basicsr torchdiffeq fast-simplification bpy==4.2.0 spconv-cu120==2.3.6 pyvista pymeshfix igraph 'jaxtyping' typeguard
$PY -m pip install -q $C git+https://github.com/EasternJournalist/utils3d.git@9a4eb15e4021b67b12c460c7057d642626897ec8

# Repos pinned to the commits that were tested
cd /content
fetch() { local name="$1" url="$2" sha="$3"; [ -d "$name" ] || git clone -q --filter=blob:none --no-checkout "$url" "$name"; git -C "$name" checkout -q "$sha"; }
fetch TripoSG https://github.com/VAST-AI-Research/TripoSG fc5c40990181e2a756c4e0b1c2f4d6b5202faf8c
fetch TRELLIS https://github.com/microsoft/TRELLIS 193e0502b5cb3eb5997ec457d5340e95d09b158e
fetch Hunyuan3D-2.1 https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1 82920d643c0dc2f7bfd7255f45f62d386edfe60c
for d in TRELLIS; do git -C "$d" submodule update --init --recursive -q; done
# If a future Hunyuan3D-2.1 checkout has a different layout, verify the import paths in run_hy21.py.

# nvcc headers for cu124 wheel: copy crt/ etc into the deb toolkit
SP=/content/models/lib/python3.11/site-packages/nvidia
cp -rn "$SP/cuda_nvcc/include/"* "$CUDA/include/" 2>/dev/null || true
cp -rn "$SP/cuda_runtime/include/"* "$CUDA/include/" 2>/dev/null || true
for f in "$SP"/cuda_runtime/lib/libcudart*; do [ -e "$f" ] && ln -sf "$f" "$CUDA/lib64/$(basename "$f")" || true; done

# --- build diso (TripoSG) ---
mkdir -p /content/ext && cd /content/ext
if [ ! -d diso-0.1.4 ]; then
  $PY -m pip download -q --no-deps --no-build-isolation diso==0.1.4 -d /tmp/diso_dl
  tar xzf /tmp/diso_dl/diso-0.1.4.tar.gz -C /content/ext
fi
cd /content/ext/diso-0.1.4 && $PY setup.py build_ext --inplace > /content/diso.build.log 2>&1 || { tail -30 /content/diso.build.log; exit 1; }
echo /content/ext/diso-0.1.4 > /content/models/lib/python3.11/site-packages/diso_inplace.pth

# --- build nvdiffrast + diffoctreerast (TRELLIS v1) ---
cd /content/ext
[ -d nvdiffrast ] || git clone -q -b v0.4.0 https://github.com/NVlabs/nvdiffrast.git nvdiffrast
[ -d diffoctreerast ] || git clone -q --recurse-submodules https://github.com/JeffreyXiang/diffoctreerast.git diffoctreerast
for name in nvdiffrast diffoctreerast; do
  cd /content/ext/$name
  $PY setup.py build_ext --inplace > /content/${name}.build.log 2>&1 || { tail -25 /content/${name}.build.log; exit 1; }
  $PY setup.py egg_info
  echo /content/ext/$name > /content/models/lib/python3.11/site-packages/${name}_inplace.pth
done

# --- build diff_gaussian_rasterization (TRELLIS v1 texture bake) ---
cd /content/ext
[ -d diff-gaussian-rasterization ] || { git clone -q --recursive https://github.com/autonomousvision/mip-splatting.git mip-splatting; cp -r mip-splatting/submodules/diff-gaussian-rasterization ./diff-gaussian-rasterization; }
cd /content/ext/diff-gaussian-rasterization
[ -d third_party/glm ] || git clone -q --recursive https://github.com/g-truc/glm.git third_party/glm
$PY setup.py build_ext --inplace > /content/dgr.build.log 2>&1 || { tail -25 /content/dgr.build.log; exit 1; }
echo /content/ext/diff-gaussian-rasterization > /content/models/lib/python3.11/site-packages/dgr_inplace.pth

# --- Hunyuan3D-2.1 paint native pieces ---
cd /content/Hunyuan3D-2.1/hy3dpaint/custom_rasterizer
$PY -m pip install -q $C --no-build-isolation . || true
if ! $PY -c 'import torch, sys; sys.path.insert(0,"/content/Hunyuan3D-2.1/hy3dpaint/custom_rasterizer"); import custom_rasterizer' 2>/dev/null; then
  $PY setup.py build_ext --inplace > /content/custom_rasterizer.build.log 2>&1 || { tail -25 /content/custom_rasterizer.build.log; exit 1; }
  echo /content/Hunyuan3D-2.1/hy3dpaint/custom_rasterizer > /content/models/lib/python3.11/site-packages/custom_rasterizer.pth
fi
cd /content/Hunyuan3D-2.1/hy3dpaint/DifferentiableRenderer
EXT_SUFFIX=$($PY -c "import sysconfig; print(sysconfig.get_config_var('EXT_SUFFIX'))")
c++ -O3 -Wall -shared -std=c++11 -fPIC $($PY -m pybind11 --includes) mesh_inpaint_processor.cpp -o mesh_inpaint_processor${EXT_SUFFIX}
mkdir -p /content/Hunyuan3D-2.1/hy3dpaint/ckpt /content/Hunyuan3D-2.1/ckpt
curl -fsSL --retry 3 --remove-on-error -o /content/Hunyuan3D-2.1/hy3dpaint/ckpt/RealESRGAN_x4plus.pth https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.0/RealESRGAN_x4plus.pth
cp -n /content/Hunyuan3D-2.1/hy3dpaint/ckpt/RealESRGAN_x4plus.pth /content/Hunyuan3D-2.1/ckpt/
cd /content
$PY -m pip check
$PY -c 'import torch, transformers, diffusers, peft, diso, nvdiffrast.torch, diffoctreerast, diff_gaussian_rasterization, custom_rasterizer; torch.cuda.init()'
echo MODELS_ENV_READY
