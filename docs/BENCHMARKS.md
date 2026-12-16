# 基准与踩坑记录：Nano Banana → Colab 图生 3D

本文记录本流水线在 2026-12-15 / 16 的实测数据、模型对比与可复现的环境修复。硬件与版本会变，请把结论当成起点而不是保证。

## 1. 目标与结论

- 目标：不依赖人工绘制参考图，由 **Nano Banana** 生成参考图，在 **Google Colab** 上比较多个图生 3D 模型，最终产出带骨骼、可验收的角色资产，并把流程沉淀为脚本。
- 结论摘要：
  - **TRELLIS.2-4B**：视觉与材质质量最佳，PBR 贴图（baseColor + metallicRoughness）、细节最完整；适合作为默认路线。缺点是首次加载/编译慢，对显存与 DINOv3 访问有要求。
  - **TRELLIS v1**（`microsoft/TRELLIS-image-large`）：最轻，颜色最贴近参考图，16.5k 面最省，适合作为轻量蒙皮版本或低配候选。
  - **Hunyuan3D-2.1**：几何/衣褶好，但 paint 贴图整体发灰、块状涂抹明显；适用 Tencent Hunyuan Community License，商用前需单独核对。
  - **TripoSG**：轮廓非常干净、对称、水密，但纯几何、无 UV/贴图，适合做重拓扑或投影底模。

## 2. 测试环境

- 工具：Nano Banana（Gemini 图像生成）→ rembg 抠图 → Google Colab CLI。
- 参考图示例：一张 1024×1024 透明底、完整人形、长袍/披肩/背后斜挎件的风格化角色参考图；所有模型使用同一张 `/content/front.png` 与 seed 42。
- 抠图：`rembg 2.0.91` 的 `isnet-general-use`，alpha matting（foreground 235 / background 12 / erode 6），裁到 alpha bbox 后按最长边 86% 居中补正方形，LANCZOS 缩到 1024×1024 RGBA。
- CLI：`google-colab-cli 0.8.1`，OAuth 已登录；`colab usage` 当时可用 H100 / G4 / A100 / L4 / T4。
- 会话：`NVIDIA A100-SXM4-40GB`（约 39.5 GB 显存、12 CPU、83 GB RAM、235 GB 空闲盘），系统 Python 3.13 + torch 2.14.1+cu130 + nvcc 13.0。一次完整四模型对比约消耗 9.5 compute units（约从 1052.9 降到 1043.5，仅作量级参考）。会话已用 `colab stop` 回收，无活跃会话。
- L4 申请曾返回 HTTP 503（容量/TOS 提示）；T4 可开但 16 GB 显存不够 TRELLIS.2 / Hunyuan paint（约 21 GB 峰值），不建议用于本文模型。

## 3. 四模型对比

| 模型 | 权重/依赖耗时 | 推理耗时 | VRAM 峰值 | 输出 | 观感 |
| --- | --- | --- | --- | --- | --- |
| TripoSG | 首次装 diso/依赖后 | 35.0 s | 5.21 GiB | 328,358 verts / 656,716 tris，无 UV/贴图 | 轮廓非常干净、对称、水密；适合重拓扑或投影底模 |
| TRELLIS v1 image-large | 首次扩展编译后 | 生成 48.5 s（采样 12 步约 1.5 s + 解码）+ 烘焙约 20 s | 9.77 GiB | 原始网格 136,338 verts / 272,716 faces → GLB 16,482 tris，1×1024 PNG | 靛青饱和，细节与参考图贴合；低模首选备选 |
| Hunyuan3D-2.1 | shape 8.65 GiB / paint 约 21 GB | shape 116.0 s + paint 约 82 s（另加载 13 s+ 与模型下载） | shape 8.65 GiB | shape 355,768 verts / 711,574 faces；paint 前自减面到 40k，最终 39,994 tris、2×2048（albedo + MR） | 几何衣褶好；贴图明显发灰、块状涂抹，不如 TRELLIS.2 |
| TRELLIS.2-4B | 16 GB 权重，首次加载数分钟 | 总 336.5 s（含加载/采样/解码/o-voxel 导出；shape/texture SLat 采样各约 2–3 s） | 未单独记录；A100 40 GB 足够 | 144,150 tris、2×2048 WebP（baseColor + metallicRoughness），PBR | 材质/衣褶/配件细节最完整；色调整体偏灰，减面到 40k 后仍最佳 |

绑定到随仓库附带的 66 骨 KinemIQ 人体后（本地 Blender 精修 + 距离包络蒙皮）：

- TRELLIS.2 路线：40,000 tris、约 41,456 导出顶点、1.82 m 高（宽 0.718 m / 深 0.428 m）、2×1024 WebP、66 骨、权重错误 0、每顶点最多 4 影响、约 2.5 MB。
- TRELLIS v1 路线：16,482 tris、约 49,430 导出顶点、1.82 m、1×1024 PNG、66 骨、约 3.8 MB。

这些数字来自一次特定参考图与固定 seed 的实验；换图、换 seed、换硬件都会有波动。重要的是**同一输入下比较模型**，以及把预算（面数、贴图、体积）写进验收报告。

### 如何选择

| 需求 | 推荐 |
| --- | --- |
| 默认高质量 PBR 角色/物件 | TRELLIS.2-4B |
| 显存/耗时敏感、需要最轻低模 | TRELLIS v1 |
| 需要干净底模再做重拓扑/投影烘焙 | TripoSG |
| 想比较另一种几何/贴图路线 | Hunyuan3D-2.1（先核对许可） |

## 4. 关键错误与修复时间线

1. **Colab kernel Python 与 venv 混用**：`colab exec -f script.py` 跑在系统 Python 3.13，`import spconv` 等扩展全部失败。改为在 kernel 内用 `subprocess` 调用 venv 解释器并逐行打印日志。
2. **一次性 pip 安装升级 torch**：未加 constraints 时，安装大包会把 `torch 2.5.1+cu124` 升级到 2.15，导致 `xformers` / `spconv` / 自编译扩展全部损坏。后续统一用 constraints 文件锁定版本，并在安装后验证 `torch.__version__` 与 CUDA 版本。
3. **CUDA 12.4 工具链**：系统只有 nvcc 13，torch cu124 无法用它编译扩展。从 NVIDIA ubuntu2204 仓库下载 9 个 `.deb` 解压到 `/content/cuda124`（约 400 MB）；还缺 `crt/host_config.h`、`cusparse.h`、`cublas_v2.h`、`cusolverDn.h`（nvdiffrast 需要）与 `cicc`（cuda-nvvm deb），补齐后 `diso`、`nvdiffrast`、`diffoctreerast`、`diff-gaussian-rasterization`、`custom_rasterizer` 才能编译成功。对应脚本：`colab/setup_cuda124.sh`。
4. **pip 构建 torch 扩展失败（No available output）**：改用 `python setup.py build_ext --inplace` + `egg_info` + `.pth` 指向源码目录；加载扩展前必须先 `import torch`，否则 `libc10.so` 报缺失。
5. **TRELLIS.2**：o-voxel / FlexGEMM / CuMesh 编译需要 venv 的 `ninja` 在 PATH 中；`plyfile` 要求 `numpy>=2`，不能 pin `numpy<2`；官方 DINOv3 为 gated 权重，无权限时需换镜像并 patch 特征提取器，或在批量脚本的单图高精度模式下使用本地 DINO 目录 `/content/dinov3_local`；RGBA 输入时 patch 掉 `rembg.BiRefNet` 避免无意义的背景模型加载；12 核 CPU 上 o-voxel 编译需要数分钟，看起来“无输出”时先检查进程与目标文件。
6. **TRELLIS v1**：`spconv-cu120`、`diffoctreerast`、`nvdiffrast`、`diff-gaussian-rasterization` 缺一不可；`diff-gaussian-rasterization` 在 texture bake 阶段才暴露缺失。`kaolin` stub 的 `check_tensor` 必须返回 `True`。
7. **TripoSG**：需先源码编译 `diso`；`diffusers` 不识别自定义 scheduler 组件，改为手动加载 5 个组件构造 `TripoSGPipeline`；升级 `transformers` / `peft` / `httpx` 到兼容版本。
8. **Hunyuan3D-2.1**：`bpy==4.0` 不存在，改 `bpy==4.2.0`；`bpy` 必须在 `hy3dshape` 之前导入（否则 `rtcIsSYCLDeviceSupported` undefined）；`basicsr` 缺 `torchvision.transforms.functional_tensor`，用假模块兜底；`transformers 4.57` 对 torch<2.6 的 `.bin` 加载安全检查需要 patch；paint 内置 remesh 与 `fast-simplification` 位置参数冲突/700k 面 xatlas UV 卡死，改为脚本先减面到 40k 并 `use_remesh=False`；补齐 `custom_rasterizer`、`mesh_painter`、`RealESRGAN` 权重。结束时 `bpy` 可能导致 exit -11，但文件完整。
9. **本地产出目录被清空**：中途整个本地工作目录变空，导致一次 `colab download` 报目标目录不存在。之后先 `mkdir -p` 再下载，并立即核对文件大小/哈希。
10. **骨骼绑定**：Blender `ARMATURE_AUTO` 在 339 个 UV 岛的网格上 Bone Heat 失败且所有顶点 0 权重（算子仍返回 FINISHED）。改为确定性距离包络权重；第一版没有区域掩码，抬腿/抬臂时背后斜挎件与衣摆被拉飞；加入背面突出物/衣摆渐变掩码后姿态图恢复正常。TRELLIS.2 与 TRELLIS v1 产出在抬臂/抬腿测试中的最大顶点位移分别约 0.77 m 与 0.805 m。
11. **Blender 重新导入蒙皮 GLB 会多出辅助对象**：可能多出 `Icosphere` 等不在 GLB 内的辅助对象，导致自动取景把角色拍小；预览/统计脚本需过滤 `<100` 顶点的对象（`render_final.py` 已处理）。

## 5. 文本直出路线记录（未采用）

- `microsoft/TRELLIS-text-xlarge` 在 T4 上主存/显存不足（加载时进程 exit -9），且 `pipeline.json` 指向的 `JeffreyXiang/TRELLIS-image-large` 路径 404，需要把 decoder 改到 `microsoft/TRELLIS-image-large`，没有继续投入。
- Hunyuan3D 的 Hugging Face 权重主要是 image-to-3D；带 text-to-3D 标签的权重通常仍需文生图模型中转。Hunyuan3D-2.1 之后的若干版本在 Hugging Face 上没有直接可用权重，只能走云 API。
- Hugging Face Space 的 TRELLIS.2 Text-to-3D 可以跑通，但免费 ZeroGPU 额度容易耗尽，不适合批量，且内部仍是“文生图 → 图生 3D”，不如直接用 Nano Banana 控图。

## 6. 许可与商用提醒

- TRELLIS v1 / TRELLIS.2 模型与代码：MIT。
- TripoSG：MIT。
- Hunyuan3D-2.1：Tencent Hunyuan Community License（区域/商用条款需单独复核）。
- Nano Banana / Gemini 生成内容按 Google 条款；Google Colab 按 Google 服务条款。
- AI 生成角色入库前需人工复核内容、版权链、商标与目标市场法规（含 AIGC 标识要求），并登记来源与哈希。
- 工具代码许可不自动覆盖模型权重与生成内容；不要把“脚本能跑”当成“可直接商用”。

## 7. 复现路径

- 批量：直接运行 `colab/google_ai_asset_factory_batch.ipynb`（默认 TRELLIS.2），或参考 [COLAB.md](COLAB.md) 的 CLI 步骤。
- 角色绑定：参考 [character/README.md](../character/README.md)。
- 静态物件精修与入库：参考 [WORKFLOW.md](WORKFLOW.md)。
