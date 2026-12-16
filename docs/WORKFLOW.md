# 端到端工作流

本流水线把一次资产制作拆成五个可检查阶段：

```text
提示词目录 → Nano Banana 参考图 → 抠图预处理 → Colab 图生 3D (raw GLB)
          → 本地 Blender 精修 / 绑定 → 预览与报告人工复核 → library/ 入库登记
```

每个阶段都会写文件，不依赖隐藏状态。所有中间产物都在被 Git 忽略的 `work/` 目录，最终入库资产在 `library/`。

## 0. 环境准备

| 组件 | 用途 | 说明 |
| --- | --- | --- |
| Python 3.10+ | 提示词、入库登记、Blender 脚本 | 标准库即可；`Pillow` 可选，用于参考图尺寸检查 |
| Nano Banana（Gemini 图像生成） | 生成参考图 | 在浏览器中按提示词出图，保存原图与提示词 |
| `rembg onnxruntime pillow numpy` | 参考图抠图 | 建议放在独立虚拟环境 |
| Google Colab GPU | 图生 3D | 推荐 A100 / H100（≥ 24 GB 显存），见 [COLAB.md](COLAB.md) |
| Blender 5.3 | 无头精修、绑定、渲染 | 用 `BLENDER_BIN` 指定可执行文件，默认查找 `/Applications/Blender.app/...` 或 `blender` |

```bash
git clone https://github.com/wylswz/google-ai-asset-factory.git
cd google-ai-asset-factory

export BLENDER_BIN=/Applications/Blender.app/Contents/MacOS/Blender   # 按本机路径修改
```

## 1. 提示词与参考图

### 1.1 选择资产并打印提示词

```bash
python3 prompts/prompts.py list
python3 prompts/prompts.py prompt sample_stone_lantern
```

输出包含两段：

- 正向提示词：资产描述 + `presentationSuffix`（单主体、12% 留白、三分之四视角、中性浅灰背景、1024² 等）；
- `--- NEGATIVE ---` 负向约束：追加到对话中作为 “Negative constraints: ...”。

正式项目请先维护 `prompts/catalog.json`（或通过 `ASSET_FACTORY_CATALOG` 指向自定义目录文件），把风格、分类预算和资产清单数据化。

### 1.2 在 Nano Banana 出图

1. 新建对话，粘贴完整正向提示词与负向约束。
2. 每个资产至少生成 2–3 张候选，优先选择：
   - 单主体、完整入框、四周至少约 10% 留白；
   - 中性干净背景，主体与背景明度差足够；
   - 无明显地面投影、复杂场景或文字水印；
   - 手臂/配件不遮挡躯干，细长悬浮件尽量少；
   - 正面或四分之三视角，光照均匀、没有把强色光烘进底色。
3. 保存原图到 `work/<asset-id>/reference.png`（或 `.jpg`），并保留最终使用的提示词文本。

### 1.3 抠图（可选但推荐）

已有透明底 RGBA 图可直接使用。否则用 `preprocess_cutout.py` 生成居中的 1024×1024 RGBA 输入：

```bash
python3 -m venv .venv-cutout
.venv-cutout/bin/pip install rembg onnxruntime pillow numpy

.venv-cutout/bin/python colab/preprocess_cutout.py \
  --input work/sample_stone_lantern/reference.png \
  --output work/sample_stone_lantern/front.png \
  --preview work/sample_stone_lantern/input-preview.jpg
```

检查 `input-preview.jpg`：主体是否完整、指缝/发梢/鞋底/细长配件是否被误删、边缘是否干净。比较不同图生 3D 模型时务必使用同一张 `front.png`。

## 2. 在 Google Colab 生成 raw GLB

两条路线任选其一，详细步骤见 [COLAB.md](COLAB.md)：

- **批量 Notebook**（推荐用于多个资产）：打开 `colab/google_ai_asset_factory_batch.ipynb`，选择 H100/A100 运行时，依次运行 4 个 Cell；参考图以 `<asset-id>.png` 命名，下载 `asset_factory_glb_batch.zip`。
- **单图 CLI**（推荐用于单张透明 PNG 或高精度档）：通过 `google-colab-cli` 上传 `front.png` 与 `colab/setup_*.sh`、`colab/run_*.py`，用 `colab exec` 在独立会话中运行；完成后必须 `colab stop` 回收会话。

默认路线为 **TRELLIS.2-4B**（`1024_cascade` / 2048 贴图 / 200k 输出面预算）。需要轻量版本或模型对比时，可用 `setup_models_env.sh` 路线运行 TRELLIS v1、TripoSG、Hunyuan3D-2.1；实测数据见 [BENCHMARKS.md](BENCHMARKS.md)。

把得到的 raw GLB 放到：

```text
work/<asset-id>/<asset-id>-raw.glb
```

或保留下载 zip，用批量导入脚本自动解压并逐个精修：

```bash
scripts/import-colab-raw.sh ~/Downloads/asset_factory_glb_batch.zip
```

约定：

- `<asset-id>.glb` 对应 catalog 条目；未登记 id 回退到 `prop` 默认预算与 `custom` 套件。
- 多种子文件名 `<asset-id>_s42.glb` 默认跳过，选定一个重命名为 `<asset-id>.glb` 后再处理；加 `--all-seeds` 会逐个输出到 `work/variants/<id>/s<seed>/`。
- 只传入单个 GLB 也可以：`scripts/import-colab-raw.sh path/to/raw.glb`。

## 3. 本地 Blender 精修

```bash
scripts/asset-pipeline.sh sample_stone_lantern \
  --from-raw work/sample_stone_lantern/sample_stone_lantern-raw.glb
```

脚本按以下顺序执行：

1. 读取 catalog 中该资产的分类、高度、面数、贴图预算和风格 `styleId`；
2. 对参考图做尺寸与宽高比提示（可用 `--skip-image-check` 跳过）；
3. 调用 `scripts/finalize_glb.py`（Blender 后台模式）：
   - 合并所有网格、应用变换；
   - 删除孤立顶点、焊接重复顶点、清理退化面、重算法线；
   - 按 `--yaw-deg` / `--pitch-deg` 校正朝向（规范为 Blender 正面朝 -Y，即 glTF +Z）；
   - 等比缩放到目标高度（或 `--max-dim`），底面中心放到原点；
   - Collapse 减面到三角面预算；
   - 缩放超限贴图并打包；
   - 导出 glTF 2.0 GLB（Y 向上）；
   - 输出 `report.json` 与正面 / 四分之三 / 背面三张 Cycles 预览；
4. 写入 `work/<asset-id>/pipeline.json` 摘要。

常用覆盖参数：

```bash
scripts/asset-pipeline.sh sample_stone_lantern \
  --from-raw work/sample_stone_lantern/sample_stone_lantern-raw.glb \
  --height 1.8 --tris 18000 --texture 1024 --yaw 15 --pitch 0 \
  --out-dir work/sample_stone_lantern-v2
```

### 验收 `report.json`

- `metrics.triangles` 是否在预算内（超过 `maxTris × 1.08` 会写入 `warnings`）；
- `metrics.hasUv` 与 `materials` / `images`：贴图是否成功导出、是否已缩到上限；
- `metrics.dimensionsBlenderZUpMeters` / `dimensionsEngineYUpMeters` 与 `minZ`：高度、长宽、是否落地；
- `boundaryEdges` 是否异常大（提示破洞或分片）；
- 三视角预览中是否有明显破面、粘连、背面缺失、贴图错位或朝向错误。

`report.json` 是自动体检，不替代人工目检。

## 4. 入库与来源登记

自动检查通过且人工目检确认后追加 `--register`：

```bash
scripts/asset-pipeline.sh sample_stone_lantern \
  --from-raw work/sample_stone_lantern/sample_stone_lantern-raw.glb \
  --register
```

效果：

- 复制到 `library/models/<suite>/<outputName>`；
- 在 `library/ASSET_SOURCES.md` 对应小节写入一行（已存在同一相对路径时原地替换）：
  - 文件相对路径；
  - 生成方式、三角面数、体积、风格 id；
  - 参考图文件名；
  - 日期与 GLB 的 SHA-256。

`library/`、`work/` 和 `review/` 默认被 `.gitignore` 忽略，适合放本地产物；可用 `LIBRARY_DIR=/path/to/library` 改写入库目录。如需版本化发布，请按项目自己的资产仓库策略处理，并在提交前核对第三方许可。

## 5. 角色资产：从静态 GLB 到可验收蒙皮

图生 3D 的输出是静态网格，不含骨骼与动画。`character/` 提供一条独立、可复现的角色构建路径：

```bash
python3 character/build_character.py work/sample_wayfarer/raw.glb review/wayfarer-01 \
  --rig character/rigs/kinemiq/KinemIQ_Mannequin.glb \
  --pose character/sample-pose.json \
  --profile robe --arm-deg 76 \
  --height 1.82 --joints 66 --max-tris 40000 --max-tex 1024 --render
```

详细参数、`generic` / `robe` 两种 profile 的适用范围、逐骨形变报告解释与引擎侧验收清单见 [character/README.md](../character/README.md)。

## 6. 质量门清单

- [ ] 参考图是单主体、干净背景、完整入框，最终提示词与来源已留存；
- [ ] 比较模型时使用同一张 `front.png` 与相同 seed；
- [ ] `finalize.log` 无未解释错误，`report.json` 的 `warnings` 已逐条确认；
- [ ] 三视角预览已人工检查正背面、UV、贴图、比例与落地；
- [ ] 目标引擎实际导入后检查材质、朝向、尺度、碰撞与性能预算；
- [ ] 角色额外通过逐骨/组合姿态位移、脚底高度与循环动作检查；
- [ ] 已核对模型权重、服务条款与生成内容的许可/标识要求，并完成 `library/ASSET_SOURCES.md` 登记；
- [ ] Colab 会话已 `colab stop` 回收，未遗留后台会话。

## 7. 常见问题

| 现象 | 处理 |
| --- | --- |
| `找不到 Blender` | 设置 `export BLENDER_BIN=...`，确认 `blender --version` 可执行 |
| `找不到 raw GLB` | 把 raw GLB 放到 `work/<id>/<id>-raw.glb`，或用 `--from-raw` 指定 |
| 参考图尺寸警告 | 至少准备 1024×1024 左右、近似方形的参考图，或确认不影响主体后加 `--skip-image-check` |
| Colab 显存不足 | 改用 H100/A100，降低 `PIPELINE_TYPE` 到 `512` / `1024`、贴图到 1024，或换轻量模型 |
| 模型权重 401/403 | 检查 Hugging Face 访问权限；TRELLIS.2 对 DINOv3 有额外访问要求，未获授权时换 TRELLIS v1 或 TripoSG |
| 角色绑定后衣摆/背件被拉飞 | 说明通用包络权重不适合该造型，调整 `rig_ai_character.py` 的分区掩码或改用手工刷权重 |
| 入库重复行 | `register_asset.py` 会按 `models/<suite>/<name>` 覆盖旧行，不会产生重复行 |
