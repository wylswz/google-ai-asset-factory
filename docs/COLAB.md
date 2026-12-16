# Google Colab 指南

本仓库提供两种 Colab 使用方式：

1. **批量 Notebook**：`colab/google_ai_asset_factory_batch.ipynb`，适合一次处理多张参考图；
2. **单图 CLI**：通过 `google-colab-cli` 调度 `colab/run_trellis2.py`（默认）或 `run_trellis1.py` / `run_triposg.py` / `run_hy21.py`。

两者最终都输出 raw GLB，回到本地由 `scripts/asset-pipeline.sh` / `scripts/import-colab-raw.sh` 精修。

> 费用与资源：Colab GPU 消耗账号额度（实测 A100 参考值见 [BENCHMARKS.md](BENCHMARKS.md)）。仅在本次新建、独占、空白的 GPU 会话中运行，任务结束（含失败/取消）必须回收会话。不要打印或提交任何 Token、Cookie 或账号凭据。

## 1. 批量 Notebook（TRELLIS.2）

文件：`colab/google_ai_asset_factory_batch.ipynb`
源文件：`colab/colab_batch.py`（`# %%` 分单元；改动后运行 `python3 colab/export_notebook.py` 重新生成 ipynb）

1. 上传到 Google Colab 或将 `.ipynb` 作为新笔记本打开。
2. 运行时选择 GPU：推荐 A100 / H100（≥ 24 GB 显存）。T4 16 GB 运行 TRELLIS.2 可能 OOM。
3. 依次运行 4 个 Cell：
   - **CELL 1 · Environment**：检查 GPU，克隆 `microsoft/TRELLIS.2`，运行官方 `setup.sh --basic --nvdiffrast --cumesh --o-voxel --flexgemm`，写安装标记 `/content/.trellis2_colab_ready`，检查 xformers（失败时回退 flash-attn）。
   - **CELL 2 · Reference images and batch settings**：从 `/content/asset_factory_refs` 读取参考图；目录为空时弹出上传控件（可上传多张图片或 `.zip`）。
     - 参考图文件名决定资产 id：`sample_wayfarer.png` → `sample_wayfarer.glb`；
     - 可选 `USE_DRIVE = True` 把输入输出映射到 Google Drive 的 `asset_factory_pipeline/{refs,outputs}`；
     - 可调参数：`PIPELINE_TYPE`（默认 `1024_cascade`）、`TEXTURE_SIZE`（默认 2048）、`DECIMATION_TARGET`（默认 200000）、`SEEDS`（默认 `[42]`）、`OVERWRITE`、`REMOVE_BG`。
   - **CELL 3 · Load the pipeline and generate GLBs**：加载 `microsoft/TRELLIS.2-4B`，逐张逐 seed 生成；已含透明通道的输入会跳过 BiRefNet 载入；每次写入 `OUTPUT_DIR/batch_report.json`（成功/跳过/失败、生成耗时、导出耗时、字节数）。
   - **CELL 4 · Zip and download**：打包所有 GLB 与 `batch_report.json` 为 `/content/asset_factory_glb_batch.zip` 并尝试自动下载。

单图高精度模式：先在 CELL 1 之前运行一小段代码 `import os; os.environ["FACTORY_HERO"] = "1"`，再依次运行同一 notebook 的 4 个 Cell：

- 输入目录变为 `/content/asset_factory_hero_refs`，必须恰好一张带透明背景的 PNG；
- `1536_cascade` / 4096 贴图 / 1,000,000 面输出预算；
- 结果打包为 `/content/asset_factory_hero.zip`，不自动触发浏览器下载，可用 `colab download` 获取；
- 如使用本地 DINOv3 镜像目录 `/content/dinov3_local`（需含 `config.json` 与 `model.safetensors`），会 patch 特征提取器使用该目录；否则会在编译 CUDA 扩展前检查当前运行时的 Hugging Face 访问权限。

下载 zip 后在本地执行：

```bash
scripts/import-colab-raw.sh ~/Downloads/asset_factory_glb_batch.zip
```

本地脚本对每个 `<asset-id>.glb` 调用 `scripts/asset-pipeline.sh <id> --from-raw ...`，完成归一化、减面、贴图压缩、三视角预览和报告。多种子输出 `<id>_s42.glb` 默认跳过，加 `--all-seeds` 全部精修。

## 2. 单图 CLI

### 2.1 准备

- 安装并登录 `google-colab-cli`（验证版本 `0.8.1`），确认 `colab usage` 可用及 `colab --help` 与本文命令一致。
- 准备一张透明底、居中的 1024×1024 PNG。通常由 `colab/preprocess_cutout.py` 从 Nano Banana 原图生成（见 [WORKFLOW.md](WORKFLOW.md) §1.3）。
- 为会话取唯一名字，例如 `af-trellis2-$(date +%s)`。

### 2.2 默认路线：TRELLIS.2-4B（PBR）

本仓库的 `colab/run_trellis2.py` 约定输入 `/content/front.png`、输出 `/content/trellis2.glb` 与 `/content/trellis2.json`。

```bash
SESSION="af-trellis2-$(date +%s)"
cleanup() { colab stop -s "$SESSION" >/dev/null 2>&1 || true; }
trap cleanup EXIT

colab new -s "$SESSION" --gpu A100

colab upload -s "$SESSION" work/sample_wayfarer/front.png /content/front.png
colab upload -s "$SESSION" colab/setup_cuda124.sh /content/setup_cuda124.sh
colab upload -s "$SESSION" colab/setup_trellis2_env.sh /content/setup_trellis2_env.sh
colab upload -s "$SESSION" colab/run_trellis2.py /content/run_trellis2.py

cat > work/sample_wayfarer/colab_cell.py <<'PY'
import subprocess
for script in ("setup_cuda124.sh", "setup_trellis2_env.sh"):
    subprocess.run(["bash", "/content/" + script], cwd="/content", check=True)
subprocess.run(["/content/t2/bin/python", "-u", "/content/run_trellis2.py"],
               cwd="/content/TRELLIS.2", check=True)
PY

colab exec -s "$SESSION" --timeout 0 -f work/sample_wayfarer/colab_cell.py

mkdir -p work/sample_wayfarer
colab download -s "$SESSION" /content/trellis2.glb work/sample_wayfarer/sample_wayfarer-raw.glb
colab download -s "$SESSION" /content/trellis2.json work/sample_wayfarer/trellis2.json

colab stop -s "$SESSION"
trap - EXIT
colab sessions
colab usage
```

要点：

- `colab exec -f cell.py` 运行在 kernel 的系统 Python 中，**只用它调度子进程**；不要把模型直接 `import` 到 kernel。Cell 内通过 `/content/t2/bin/python` 调用 `run_trellis2.py`，并在脚本内部设置 `CUDA_HOME`、`PATH`（venv 的 `ninja` 必须在 PATH 中）以及固定 `TORCH_CUDA_ARCH_LIST="8.0"`。
- `setup_cuda124.sh` 从 NVIDIA ubuntu2204 仓库拉取 9 个 `.deb` 解压到 `/content/cuda124`，为 torch 2.5/2.6+cu124 编译扩展提供 12.4 工具链（Colab 系统 CUDA 可能是 13.x）。
- `setup_trellis2_env.sh` 创建 `/content/t2` Python 3.11 虚拟环境，安装 `torch==2.6.0 torchvision==0.21.0 xformers==0.0.29.post3`（cu124），并使用 `constraints.txt` 防止后续 `pip install` 升级 torch；不要额外 pin `numpy<2`（`plyfile` 1.1.5 需要 numpy≥2）。
- `run_trellis2.py` 使用 `microsoft/TRELLIS.2-4B`、`1024_cascade`、seed 42、150k 面输出预算、2048 贴图，RGBA WebP 贴图；脚本会检查输入确实含透明通道并 patch 掉不需要的 BiRefNet 加载。
- 官方 `facebook/dinov3-vitl16-pretrain-lvd1689m` 是 gated 权重，当前账号需有访问权限；没有权限时改用 TRELLIS v1 或 TripoSG 路线（见下表）。

### 2.3 可选模型路线

先运行 `setup_models_env.sh`（同样位于 `colab/`），它创建 `/content/models` Python 3.11 venv，并源码编译/安装 TripoSG、TRELLIS v1 与 Hunyuan3D-2.1 所需依赖，仓库固定到已测试的 commit。各路线在 Cell 中先运行 `setup_cuda124.sh` 再运行 `setup_models_env.sh`，然后用 `/content/models/bin/python` 执行对应脚本：

| 路线 | 脚本、运行目录 → 产物 | 说明 |
| --- | --- | --- |
| TRELLIS.2，PBR | `run_trellis2.py`，`/content/TRELLIS.2` → `/content/trellis2.glb` + `trellis2.json` | 默认路线，需 `setup_trellis2_env.sh`（`/content/t2`） |
| TRELLIS v1，轻量 | `run_trellis1.py`，`/content/TRELLIS` → `/content/trellis1.glb` + `trellis1.json` | 固定 1024 贴图，常驻显存更低；产物颜色较贴近参考图 |
| TripoSG，纯几何 | `run_triposg.py`，`/content/TripoSG` → `/content/triposg.glb` + `triposg.json` | 手动加载自定义 scheduler 组件；无 UV/贴图，适合做重拓扑或投影底模 |
| Hunyuan3D-2.1，社区许可 | `run_hy21.py`，`/content/Hunyuan3D-2.1` → `/content/hy21_out/hy21_textured.glb` + `/content/hy21.json` | shape + paint；paint 前脚本先减面到 40k，`use_remesh=False`；需全新 `/content/hy21_out` 目录 |

运行前把对应脚本上传为 `/content/run_<model>.py`，将 Cell 中的 Python 路径改为 `/content/models/bin/python`、脚本名与输出文件名对应修改即可。`run_hy21.py` 的 `sys.path` 期望 `/content/Hunyuan3D-2.1/hy3dshape` 与 `/content/Hunyuan3D-2.1/hy3dpaint` 布局；如果上游仓库更新导致路径变化，请先调整脚本内路径和 import。

### 2.4 下载与复核

下载后核对文件大小与可重载性（本地用 Blender 或 `render_raw_glb.py` 打开）：

```bash
colab download -s "$SESSION" /content/<model>.glb work/<id>/<id>-raw.glb
ls -lh work/<id>/<id>-raw.glb
blender -b --factory-startup -P character/render_raw_glb.py -- \
  work/<id>/<id>-raw.glb 0 work/<id>/raw-preview/<id>
```

先看三面素模/彩色预览，剔除带地台、粘连、背面缺失或不符合预算的候选，再进入本地精修或角色绑定。

## 3. 已验证的踩坑摘要

完整时间线见 [BENCHMARKS.md](BENCHMARKS.md)，这里列出最影响成功率的问题：

1. **kernel Python 与 venv 混用**：`colab exec -f cell.py` 跑在系统 Python，直接 import 会缺扩展；用 `subprocess` 调用 venv 内的解释器。
2. **pip 升级 torch**：必须带 `constraints.txt` 或在安装后验证 `torch.__version__` 与 CUDA 版本，否则 `xformers` / `spconv` / 自编译扩展失效。
3. **CUDA 12.4 工具链**：系统只有 nvcc 13 时，用 `setup_cuda124.sh` 提供 12.4 头文件与 nvcc；编译扩展前先 `import torch` 再导入扩展，避免 `libc10.so` 找不到。
4. **ninja 不在 PATH**：`setup_trellis2_env.sh` 把 `/content/t2/bin` 放在 PATH 最前。
5. **DINOv3 gated**：TRELLIS.2 需要对应 Hugging Face 权限；无权限时不要卡在重试上，切 TRELLIS v1 / TripoSG。
6. **TRELLIS v1 缺扩展**：`spconv-cu120`、`diffoctreerast`、`nvdiffrast`、`diff-gaussian-rasterization` 都要就绪，最后者在贴图烘焙阶段才会暴露；`kaolin` stub 的 `check_tensor` 必须返回 `True`。
7. **Hunyuan3D-2.1 兼容性**：`bpy==4.2.0` 且在 `hy3dshape` 之前导入；`basicsr` 缺 `torchvision.transforms.functional_tensor` 用假模块兜底；`transformers` 4.57 的 `torch.load` 安全检查需要 patch；paint 自减面到 40k 并设置 `use_remesh=False`。
8. **磁盘与产物丢失**：下载前先 `mkdir -p` 目标目录；Colab 临时盘断开即清空，批量任务建议 `USE_DRIVE=True` 或及时 `colab download`。结束时用 `colab sessions` 与 `colab usage` 确认自己的会话已回收，不要停止其他任务。

## 4. 许可提醒

`setup_*.sh` 会下载第三方代码与模型权重，它们不随本仓库分发：

- TRELLIS v1、TRELLIS.2、TripoSG：MIT（模型卡与依赖仍需逐一阅读）；
- Hunyuan3D-2.1：Tencent Hunyuan Community License，可能有区域/商用限制，使用前自行核对；
- 其他依赖（NVIDIA 工具链、torch、xformers、rembg 及模型等）遵循各自许可；
- Colab 计算与 Google 账号受 Google 服务条款约束；Nano Banana / Gemini 输入输出受 Google 生成式 AI 条款约束。

商业项目落地前，请完成人工内容与法律复核，并把最终选择的模型、seed、版本与来源记录到资产来源清单。
