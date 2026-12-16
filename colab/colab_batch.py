# %% [markdown]
# # Google AI Asset Factory · TRELLIS.2 Batch Image-to-3D (Google Colab)
#
# Use a fresh Google Colab Pro+ GPU runtime (H100 / A100, >= 24 GB VRAM). T4 16 GB may run out of memory.
#
# Flow:
# 1. Run CELL 1 (environment), CELL 2 (inputs and settings), CELL 3 (batch generation), CELL 4 (zip and download).
# 2. Name each reference image after its asset id (for example `sample_wayfarer.png`).
# 3. Download `asset_factory_glb_batch.zip`, then run locally:
#    `scripts/import-colab-raw.sh ~/Downloads/asset_factory_glb_batch.zip`
#    to finalize every GLB with headless Blender (normalize, decimate, resize textures, preview).
#
# Notes:
# - The first run downloads roughly 15 GB of model weights to temporary Colab storage.
#   For larger batches set `USE_DRIVE = True` in CELL 2 to keep inputs/outputs on Google Drive.
# - Single-image high-quality mode: run a cell with `import os; os.environ["FACTORY_HERO"] = "1"` before
#   CELL 1, upload one transparent PNG, use the 1536 cascade and 4K textures, then download via `colab download`.

# %% [markdown]
# ## CELL 1 · Environment (run once)

# %%
import os, sys, subprocess, pathlib, time, json, zipfile, shutil, gc, re, traceback
from contextlib import ExitStack
from unittest.mock import patch

os.environ["OPENCV_IO_ENABLE_OPENEXR"] = "1"
os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"

REPO = pathlib.Path("/content/TRELLIS.2")
SETUP_MARKER = pathlib.Path("/content/.trellis2_colab_ready")
HERO = os.environ.get("FACTORY_HERO") == "1"

LOCAL_DINO = pathlib.Path("/content/dinov3_local")
if HERO and LOCAL_DINO.is_dir():
    for filename in ("config.json", "model.safetensors"):
        if not (LOCAL_DINO / filename).is_file():
            raise FileNotFoundError(LOCAL_DINO / filename)
elif HERO:
    from huggingface_hub import get_hf_file_metadata, hf_hub_url

    # Verify the runtime's own access before compiling any CUDA extensions.
    get_hf_file_metadata(hf_hub_url("facebook/dinov3-vitl16-pretrain-lvd1689m", "model.safetensors"))


def run(cmd, cwd=None, check=True, env=None):
    print(f"\n$ {cmd}", flush=True)
    return subprocess.run(cmd, shell=True, cwd=cwd, check=check, env=env)


try:
    import torch
    assert torch.cuda.is_available(), "请在 Colab 菜单「运行时 → 更改运行时类型」选择 GPU（推荐 H100 / A100）"
    gpu_name = torch.cuda.get_device_name(0)
    vram_gb = torch.cuda.get_device_properties(0).total_memory / 1024**3
    print(f"GPU: {gpu_name} | VRAM: {vram_gb:.1f} GB | torch {torch.__version__} | cuda {torch.version.cuda}")
    if vram_gb < 22:
        print("⚠️ 显存 < 22GB：TRELLIS.2 可能 OOM，建议切换 H100 / A100；至少使用 512 档位并关闭其他进程")
except Exception as exc:
    raise SystemExit(f"环境检查失败：{exc}")

if not (REPO / "trellis2").exists():
    print("克隆 TRELLIS.2 ...")
    run("git clone -b main --recursive https://github.com/microsoft/TRELLIS.2.git /content/TRELLIS.2")
else:
    print("TRELLIS.2 已存在，跳过克隆")

if not SETUP_MARKER.exists():
    print("首次安装依赖与 CUDA 扩展（cumesh / o-voxel / flexgemm / nvdiffrast），约 5–15 分钟...")
    run("bash setup.sh --basic --nvdiffrast --cumesh --o-voxel --flexgemm", cwd=str(REPO))
    SETUP_MARKER.write_text(time.strftime("%Y-%m-%d %H:%M:%S"))
else:
    print("已检测到安装标记，跳过 setup.sh（如需重装：删除 /content/.trellis2_colab_ready 后重跑本单元）")

# Attention backend: prefer xformers; try to install it if missing, otherwise fall back to flash-attn.
attn_backend = "xformers"
xformers_ok = False
try:
    import xformers  # noqa: F401
    xformers_ok = True
except Exception:
    pass
if not xformers_ok:
    print("未检测到 xformers，尝试安装与当前 torch 匹配的版本 ...")
    run(f'"{sys.executable}" -m pip install -q xformers', check=False)
    try:
        import xformers  # noqa: F401
        xformers_ok = True
    except Exception as exc:
        print(f"⚠️ xformers 仍不可用（{exc}），尝试 flash-attn ...")
        run(f'"{sys.executable}" -m pip install -q flash-attn --no-build-isolation', check=False)
        attn_backend = "flash_attn"
else:
    print("检测到 xformers ✓")

os.environ["ATTN_BACKEND"] = attn_backend
os.environ["SPARSE_ATTN_BACKEND"] = attn_backend
os.environ["SPARSE_CONV_BACKEND"] = "flex_gemm"
print(f"ATTN_BACKEND = {attn_backend}")

sys.path.insert(0, str(REPO))
import importlib
for mod in ("flex_gemm", "cumesh", "o_voxel", "trellis2"):
    try:
        importlib.import_module(mod)
        print(f"✓ import {mod}")
    except Exception as exc:
        print(f"✗ import {mod} 失败：{exc!r}")
print(f"✓ attention backend: {attn_backend}")

# %% [markdown]
# ## CELL 2 · Reference images and batch settings

# %%
from pathlib import Path

INPUT_DIR = Path("/content/asset_factory_hero_refs" if HERO else "/content/asset_factory_refs")
OUTPUT_DIR = Path("/content/asset_factory_hero_outputs" if HERO else "/content/asset_factory_outputs")
INPUT_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# --- Optional: Google Drive (recommended for larger batches; survives runtime disconnects) ---
USE_DRIVE = False
if USE_DRIVE:
    from google.colab import drive
    drive.mount("/content/drive")
    DRIVE_ROOT = Path("/content/drive/MyDrive/asset_factory_pipeline")
    (DRIVE_ROOT / "refs").mkdir(parents=True, exist_ok=True)
    (DRIVE_ROOT / "outputs").mkdir(parents=True, exist_ok=True)
    INPUT_DIR = DRIVE_ROOT / "refs"
    OUTPUT_DIR = DRIVE_ROOT / "outputs"

# --- Batch generation settings ---
PIPELINE_TYPE = "1024_cascade"   # 512 (fastest) / 1024 / 1024_cascade (recommended) / 1536_cascade
TEXTURE_SIZE = 2048              # GLB texture edge: 1024 / 2048 / 4096 (Blender can shrink later)
DECIMATION_TARGET = 200000       # TRELLIS mesh budget; Blender finalization applies the catalog budget
SEEDS = [42]                     # multiple seeds = more candidates, e.g. [42, 123]
OVERWRITE = False                # True re-runs existing <id>.glb files
REMOVE_BG = True                 # run BiRefNet background removal (skipped when input already has alpha)
if HERO:
    PIPELINE_TYPE = "1536_cascade"
    TEXTURE_SIZE = 4096
    DECIMATION_TARGET = 1_000_000

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def find_images():
    return sorted(p for p in INPUT_DIR.rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_EXTS)


if HERO and len(find_images()) != 1:
    raise SystemExit(f"请在 {INPUT_DIR} 放入一张透明底 PNG（单图高精度模式）")
if not find_images():
    try:
        from google.colab import files
        print("请选择参考图（可多选图片，或上传一个 .zip 压缩包）...")
        uploaded = files.upload()
        for name, data in uploaded.items():
            p = Path("/content") / name
            if name.lower().endswith(".zip"):
                with zipfile.ZipFile(p) as z:
                    for member in z.infolist():
                        if member.is_dir():
                            continue
                        sub = Path(member.filename)
                        if sub.suffix.lower() in IMAGE_EXTS:
                            (INPUT_DIR / sub.name).write_bytes(z.read(member))
            elif Path(name).suffix.lower() in IMAGE_EXTS:
                shutil.copy(p, INPUT_DIR / Path(name).name)
    except Exception as exc:
        print(f"上传被跳过/失败：{exc}；请手动把参考图上传到 {INPUT_DIR}（左侧 Files 面板）")

images = find_images()
print(f"输入目录：{INPUT_DIR}（找到 {len(images)} 张）")
for p in images:
    print(" -", p.name)
print(f"输出目录：{OUTPUT_DIR}")

# %% [markdown]
# ## CELL 3 · Load the pipeline and generate GLBs

# %%
os.chdir("/content/TRELLIS.2")
if "/content/TRELLIS.2" not in sys.path:
    sys.path.insert(0, "/content/TRELLIS.2")
os.environ["OPENCV_IO_ENABLE_OPENEXR"] = "1"
os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"
os.environ.setdefault("ATTN_BACKEND", "xformers")
os.environ.setdefault("SPARSE_ATTN_BACKEND", os.environ["ATTN_BACKEND"])
os.environ.setdefault("SPARSE_CONV_BACKEND", "flex_gemm")

import torch
from PIL import Image
from trellis2.modules import image_feature_extractor
from trellis2.pipelines import Trellis2ImageTo3DPipeline
from trellis2.pipelines import rembg
import o_voxel

if "INPUT_DIR" not in globals():
    raise SystemExit("请先运行 CELL 2")
images = find_images()
if not images:
    raise SystemExit(f"{INPUT_DIR} 中没有找到图片（png/jpg/jpeg/webp）")


def has_cutout(path):
    with Image.open(path) as image:
        return image.mode == "RGBA" and image.getchannel("A").getextrema() == (0, 255)


cutouts = all(has_cutout(path) for path in images)
if HERO and not cutouts:
    raise SystemExit("单图高精度模式需要含透明背景和不透明主体的 PNG")

print(f"加载 TRELLIS.2-4B 管线（首次下载约 15GB 权重，较慢）... GPU: {torch.cuda.get_device_name(0)}")
# Upstream constructs the optional background model even for pre-masked inputs.
with ExitStack() as loading:
    if cutouts:
        loading.enter_context(patch.object(rembg, "BiRefNet", return_value=None))
    if HERO and LOCAL_DINO.is_dir():
        extractor = image_feature_extractor.DinoV3FeatureExtractor
        loading.enter_context(patch.object(
            image_feature_extractor, "DinoV3FeatureExtractor",
            side_effect=lambda model_name: extractor(model_name=str(LOCAL_DINO)),
        ))
    pipeline = Trellis2ImageTo3DPipeline.from_pretrained("microsoft/TRELLIS.2-4B")
pipeline.cuda()
print("管线就绪。")


def safe_id(name: str) -> str:
    stem = Path(name).stem
    stem = re.sub(r"[^a-zA-Z0-9_\-]+", "_", stem).strip("_-").lower()
    return stem or "asset"


def generate_one(img_path: Path, seed: int, out_path: Path):
    with Image.open(img_path) as source:
        img = source.convert("RGBA" if REMOVE_BG and has_cutout(img_path) else "RGB")
    t0 = time.time()
    outputs = pipeline.run(
        img,
        seed=seed,
        preprocess_image=REMOVE_BG,
        pipeline_type=PIPELINE_TYPE,
    )
    mesh = outputs[0]
    if len(mesh.faces) > 16_777_216:
        mesh.simplify(16_777_216)
    t1 = time.time()
    glb = o_voxel.postprocess.to_glb(
        vertices=mesh.vertices,
        faces=mesh.faces,
        attr_volume=mesh.attrs,
        coords=mesh.coords,
        attr_layout=mesh.layout,
        aabb=[[-0.5, -0.5, -0.5], [0.5, 0.5, 0.5]],
        voxel_size=mesh.voxel_size,
        decimation_target=DECIMATION_TARGET,
        texture_size=TEXTURE_SIZE,
        remesh=True,
        remesh_band=1,
        remesh_project=0,
        use_tqdm=True,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    glb.export(str(out_path), extension_webp=True)
    t2 = time.time()
    return {
        "genSec": round(t1 - t0, 1),
        "exportSec": round(t2 - t1, 1),
        "bytes": out_path.stat().st_size,
    }


report_path = OUTPUT_DIR / "batch_report.json"
report = json.loads(report_path.read_text()) if report_path.exists() else {"settings": {}, "items": []}
report["settings"] = {
    "pipelineType": PIPELINE_TYPE,
    "textureSize": TEXTURE_SIZE,
    "decimationTarget": DECIMATION_TARGET,
    "seeds": SEEDS,
    "removeBg": REMOVE_BG,
}
# Keys produced by this run replace prior records for the same (id, seed).
run_keys = {(safe_id(p.name), seed) for p in images for seed in SEEDS}
report["items"] = [it for it in report.get("items", []) if (it.get("id"), it.get("seed")) not in run_keys]

multi_seed = len(SEEDS) > 1
done = 0
for idx, img_path in enumerate(images, 1):
    asset_id = safe_id(img_path.name)
    for seed in SEEDS:
        fname = f"{asset_id}_s{seed}.glb" if multi_seed else f"{asset_id}.glb"
        out_path = OUTPUT_DIR / fname
        if out_path.exists() and out_path.stat().st_size > 1024 and not OVERWRITE:
            print(f"[{idx}/{len(images)}] 跳过已存在：{fname}")
            report["items"].append({
                "id": asset_id, "seed": seed, "file": fname,
                "status": "skipped", "sourceImage": img_path.name,
            })
            report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2))
            continue
        print(f"\n[{idx}/{len(images)}] {img_path.name} -> {fname} (seed={seed})")
        try:
            info = generate_one(img_path, seed, out_path)
            report["items"].append({
                "id": asset_id, "seed": seed, "file": fname,
                "status": "ok", "sourceImage": img_path.name, **info,
            })
            print(f"  ✓ {fname} | 生成 {info['genSec']}s | 导出 {info['exportSec']}s | {info['bytes']/1024/1024:.1f} MB")
            done += 1
        except Exception as exc:
            err = f"{type(exc).__name__}: {exc}"
            print(f"  ✗ 失败：{err}")
            traceback.print_exc()
            report["items"].append({
                "id": asset_id, "seed": seed, "file": fname,
                "status": "error", "error": err, "sourceImage": img_path.name,
            })
        finally:
            report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2))
            try:
                torch.cuda.empty_cache()
            except Exception:
                pass
            gc.collect()

print(f"\n批量完成：新生成 {done} 个，共 {len(images)} 张参考图。报告：{report_path}")

# %% [markdown]
# ## CELL 4 · Zip and download

# %%
if HERO and any(item["status"] == "error" for item in report["items"]):
    raise RuntimeError(f"重建失败，详见 {report_path}")
bundle = Path("/content/asset_factory_hero.zip" if HERO else "/content/asset_factory_glb_batch.zip")
glb_files = sorted(OUTPUT_DIR.glob("*.glb"))
with zipfile.ZipFile(bundle, "w", compression=zipfile.ZIP_DEFLATED) as z:
    for p in glb_files:
        z.write(p, p.name)
    if (OUTPUT_DIR / "batch_report.json").exists():
        z.write(OUTPUT_DIR / "batch_report.json", "batch_report.json")
print(f"已打包 {len(glb_files)} 个 GLB -> {bundle}（{bundle.stat().st_size / 1024 / 1024:.1f} MB）")
try:
    from google.colab import files
    if not HERO:
        files.download(str(bundle))
except Exception as exc:
    print(f"自动下载不可用（{exc}）；请在左侧 Files 面板右键 {bundle} 选择下载。")

# %% [markdown]
# ## Next step on your machine
#
# ```bash
# scripts/import-colab-raw.sh ~/Downloads/asset_factory_glb_batch.zip
# ```
#
# The script sends every `<id>.glb` through `scripts/asset-pipeline.sh <id> --from-raw ...`,
# producing a normalized / decimated / texture-budgeted GLB, three preview angles and a report.
# Review them before adding `--register` to copy the asset into `library/`.
