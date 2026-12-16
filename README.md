# Google AI Asset Factory

**Nano Banana → Google Colab → Blender：把参考图变成可交付 3D 资产的开源流水线。**

> **English:** An open-source, end-to-end pipeline that turns Nano Banana (Gemini image generation) reference images into game-ready 3D assets using Google Colab GPU image-to-3D models (TRELLIS.2 default, plus TRELLIS v1 / TripoSG / Hunyuan3D-2.1 alternatives) and headless Blender. It includes a prompt catalog, cutout preprocessing, a Colab batch notebook and CLI workflow, Blender finalization with previews and reports, provenance registration, and a deterministic 66-bone character rig workflow. Start with [docs/WORKFLOW.md](docs/WORKFLOW.md).

![Pipeline](docs/assets/pipeline.svg)

## 特性

- **提示词即数据**：`prompts/catalog.json` 统一管理风格锁定、构图后缀、负向约束、分类预算和每个资产的 Nano Banana 提示词。
- **Nano Banana 参考图预处理**：`colab/preprocess_cutout.py` 用 rembg alpha matting 抠图、裁切居中并输出 1024×1024 RGBA 输入。
- **Google Colab 两种用法**：
  - 批量 Notebook：`colab/google_ai_asset_factory_batch.ipynb`，上传多张参考图，一次打包下载全部 GLB 与批次报告；
  - 单图 CLI：`colab/setup_*.sh` + `colab/run_*.py`，经 `google-colab-cli` 在独立 A100 会话中运行，并给出可选模型对比环境。
- **本地 Blender 无头精修**：合并网格、焊接、统一朝向、等比缩放与落地、Collapse 减面、贴图缩放、三视角预览和 JSON 验收报告。
- **入库与来源登记**：`--register` 把 GLB 复制到 `library/models/<suite>/`，并写入 `library/ASSET_SOURCES.md`（含 SHA-256、三角面数、风格与日期）。
- **可复用角色绑定**：附带 CC0 66 骨 KinemIQ 人形骨架；提供确定性的距离包络蒙皮（避免 AI 网格 Bone Heat 失败）、逐骨/组合姿态形变验收、三视角与姿态渲染，以及 `in_place.py` 原地动作辅助脚本。
- **真实基准记录**：四个图生 3D 模型在同一 A100、同一输入上的耗时、显存、面数与观感对比，以及踩坑和修复记录，见 [docs/BENCHMARKS.md](docs/BENCHMARKS.md)。

## 快速开始：静态物件 / 通用资产

环境要求：

- Python 3.10+（`prompts.py`、`register_asset.py` 等只用标准库；可选 `Pillow` 做参考图尺寸检查）
- Blender 5.3（已验证版本；通过 `BLENDER_BIN` 指定可执行文件）
- 可选：`google-colab-cli`、已登录的 Google 账号和可用 GPU 额度（见 [docs/COLAB.md](docs/COLAB.md)）
- 可选：独立 Python 环境安装 `rembg onnxruntime pillow numpy` 用于抠图

```bash
git clone https://github.com/wylswz/google-ai-asset-factory.git
cd google-ai-asset-factory

# 1) 查看示例资产并生成 Nano Banana 提示词
python3 prompts/prompts.py list
python3 prompts/prompts.py prompt sample_stone_lantern

# 2) 按提示词在 Gemini / Nano Banana 生成参考图，保存到：
#    work/sample_stone_lantern/reference.png
#    在 Colab 生成 raw GLB（open colab/google_ai_asset_factory_batch.ipynb，
#    或按 docs/COLAB.md 用 CLI 跑 run_trellis2.py），然后本地精修：

scripts/asset-pipeline.sh sample_stone_lantern \
  --from-raw work/sample_stone_lantern/sample_stone_lantern-raw.glb

# 3) 检查 work/sample_stone_lantern/preview/*.png 与 report.json 后入库：
scripts/asset-pipeline.sh sample_stone_lantern \
  --from-raw work/sample_stone_lantern/sample_stone_lantern-raw.glb \
  --register
```

批量导入 Colab 下载的 zip：

```bash
scripts/import-colab-raw.sh ~/Downloads/asset_factory_glb_batch.zip
# 确认某个资产后，对单个 raw 文件追加 --register：
scripts/asset-pipeline.sh sample_wayfarer --from-raw work/colab_raw/asset_factory_glb_batch/sample_wayfarer.glb --register
```

产物：

```text
work/<asset-id>/
├── out/<outputName>.glb       # 精修后的 GLB
├── preview/<id>_front.png     # 正面 / 四分之三 / 背面预览
├── preview/<id>_threequarter.png
├── preview/<id>_back.png
├── report.json                # 面数、UV、包围盒、贴图、警告
├── pipeline.json              # 流水线摘要
└── finalize.log

library/
├── models/<suite>/<name>.glb
└── ASSET_SOURCES.md           # 来源登记表（SHA-256、预算、日期）
```

默认约定：Blender 内 Z 向上、正面朝 -Y；导出 glTF 后 Y 向上、正面朝 +Z；原点位于底面中心；单位米。

## 角色绑定：静态 GLB → 可验收蒙皮角色

```bash
export BLENDER_BIN=/Applications/Blender.app/Contents/MacOS/Blender

python3 character/build_character.py work/sample_wayfarer/raw.glb review/wayfarer-01 \
  --rig character/rigs/kinemiq/KinemIQ_Mannequin.glb \
  --pose character/sample-pose.json \
  --profile robe --arm-deg 76 \
  --height 1.82 --joints 66 --max-tris 40000 --max-tex 1024 --render
```

- 每次使用新的输出目录；只有全部校验通过才会写入 `candidate.json`。
- `review/wayfarer-01/` 会保存 `character.blend`、`character.glb`、逐骨/组合姿态形变报告与三视角/姿态渲染。
- 首次使用 `generic` profile 时，骨架 rest pose 必须已与网格匹配；`robe` profile 是针对随仓库附带的 66 骨 KinemIQ 人体和长袍造型标定的示例配置，换体型或服装前需重新标定分区与阈值。
- 完整流程、参数、验收口径与引擎验收清单见 [character/README.md](character/README.md)。

## 仓库结构

```text
.
├── prompts/
│   ├── catalog.json              # 提示词、风格、负向约束、分类预算（4 个中性示例条目）
│   ├── prompts.py                # list / prompt / catalog / style
│   └── README.md
├── colab/
│   ├── google_ai_asset_factory_batch.ipynb
│   ├── colab_batch.py            # Notebook 的 percent-format 源文件
│   ├── export_notebook.py        # 从 colab_batch.py 重新生成 ipynb
│   ├── preprocess_cutout.py      # Nano Banana 参考图抠图与居中
│   ├── setup_cuda124.sh          # Colab 独立 CUDA 12.4 工具链
│   ├── setup_trellis2_env.sh     # TRELLIS.2 专用 venv（/content/t2）
│   ├── setup_models_env.sh       # TRELLIS v1 / TripoSG / Hunyuan3D-2.1 共用 venv（/content/models）
│   ├── run_trellis2.py / run_trellis1.py / run_triposg.py / run_hy21.py
│   └── README.md
├── scripts/
│   ├── asset-pipeline.sh         # 精修 + 可选入库
│   ├── import-colab-raw.sh       # 批量导入 zip / 目录 / 单 GLB
│   ├── finalize_glb.py           # Blender 无头精修
│   └── register_asset.py         # 复制到 library/ 并登记来源
├── character/
│   ├── build_character.py        # 一键构建 + 验收 + 渲染
│   ├── rig_ai_character.py       # 距离包络蒙皮
│   ├── pose_test.py              # 预算 / 权重 / 逐骨与组合姿态形变校验
│   ├── render_final.py / render_raw_glb.py
│   ├── strip_ground.py / in_place.py
│   ├── sample-pose.json
│   └── rigs/kinemiq/             # CC0 66 骨人形与原始许可说明
├── docs/
│   ├── WORKFLOW.md               # 端到端操作指南
│   ├── COLAB.md                  # Colab Notebook / CLI 与四模型路线
│   ├── STYLE_GUIDE.md            # 示例风格档案（可替换）
│   ├── BENCHMARKS.md             # 四模型基准、踩坑与许可记录
│   └── assets/
├── tests/test_repo.py            # 目录、catalog、脚本语法与 Notebook 一致性检查
└── .github/workflows/check.yml
```

## 运行检查

```bash
python3 -m unittest discover -s tests -v
bash -n scripts/*.sh colab/*.sh
python3 -m py_compile prompts/prompts.py scripts/register_asset.py colab/*.py character/*.py
```

`tests/test_repo.py` 会检查 catalog schema、提示词辅助脚本、Shell 语法、Python 语法，以及 `google_ai_asset_factory_batch.ipynb` 是否与 `colab_batch.py` 同步。

## 示例目录与自定义

仓库自带 4 个中性示例资产（`sample_wayfarer`、`sample_stone_lantern`、`sample_watchtower`、`sample_ritual_blade`），用来演示不同分类的预算与流程。正式使用时：

1. 编辑 `prompts/catalog.json`（或复制一份并通过 `ASSET_FACTORY_CATALOG=/path/to/catalog.json` 指向它）；
2. 替换 `styleId`、`presentationSuffix`、`negativePrompt`、`categoryDefaults` 与 `assets`；
3. 参考图按 `<asset-id>.<ext>` 命名并交给 Colab 批量脚本；
4. 精修验收后加 `--register` 入库。

## 许可、条款与负责任使用

- 本仓库代码与文档以 [MIT License](LICENSE) 开源；第三方组件见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
- 随附的 `character/rigs/kinemiq/KinemIQ_Mannequin.glb` 来自 KinemIQ / Quaternius，采用 CC0 1.0，原始说明见同目录 `README.txt`。
- 图生 3D 模型权重、推理代码和依赖在 Colab 运行时按各自许可下载，不随本仓库分发：TRELLIS v1 / TRELLIS.2 与 TripoSG 为 MIT；Hunyuan3D-2.1 适用 Tencent Hunyuan Community License（使用前请自行核对区域与商用条款）。
- Nano Banana / Gemini 生成内容与 Google Colab 计算资源受 Google 相应条款约束。本项目是非官方社区工作流，与 Google、Microsoft、Tencent 等无隶属或背书关系。
- AI 生成的模型与贴图在进入商业项目或发布前，应人工复核内容、版权链、商标、肖像与本地法规要求（包括适用的 AI 生成内容标识要求），并在 `library/ASSET_SOURCES.md` 中保留来源与哈希。工具代码的许可不等于模型权重或输出内容的许可。

## 文档

- [端到端工作流](docs/WORKFLOW.md)
- [Google Colab 指南](docs/COLAB.md)
- [角色绑定与验收](character/README.md)
- [示例风格档案](docs/STYLE_GUIDE.md)
- [模型基准与踩坑记录](docs/BENCHMARKS.md)
- [提示词目录说明](prompts/README.md)
