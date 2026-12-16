# Colab 目录

| 文件 | 用途 |
| --- | --- |
| `google_ai_asset_factory_batch.ipynb` | 可直接在 Google Colab 打开的批量 TRELLIS.2 Notebook |
| `colab_batch.py` | Notebook 的 `# %%` 源文件，便于版本管理与 review |
| `export_notebook.py` | 从 `colab_batch.py` 重新生成 `.ipynb` |
| `preprocess_cutout.py` | rembg 抠图、居中、输出 1024×1024 RGBA `front.png` |
| `setup_cuda124.sh` | 在 Colab VM 解压安装独立的 CUDA 12.4 工具链到 `/content/cuda124` |
| `setup_trellis2_env.sh` | 创建 `/content/t2`（torch 2.6 cu124）并编译 TRELLIS.2 扩展 |
| `setup_models_env.sh` | 创建 `/content/models` 并安装 TRELLIS v1 / TripoSG / Hunyuan3D-2.1 依赖 |
| `run_trellis2.py` | TRELLIS.2-4B 单图 → `/content/trellis2.glb` + `.json` |
| `run_trellis1.py` | TRELLIS image-large 单图 → `/content/trellis1.glb` + `.json` |
| `run_triposg.py` | TripoSG 单图 → `/content/triposg.glb` + `.json` |
| `run_hy21.py` | Hunyuan3D-2.1 shape + paint 单图 → `/content/hy21_out/hy21_textured.glb` + `/content/hy21.json` |

## 修改 Notebook

```bash
# 编辑 colab/colab_batch.py（用 `# %% [markdown]` 与 `# %%` 分单元）
python3 colab/export_notebook.py
python3 -m unittest discover -s tests -v
```

## 本地命令约定

- 批量下载 zip 后：`scripts/import-colab-raw.sh ~/Downloads/asset_factory_glb_batch.zip`
- 单图部署与下载：见 [docs/COLAB.md](../docs/COLAB.md)
- 四模型耗时、显存与已知兼容问题：见 [docs/BENCHMARKS.md](../docs/BENCHMARKS.md)

所有模型权重均在 Colab 运行时按上游许可下载，不会提交进本仓库。
