#!/usr/bin/env bash
#
# Google AI Asset Factory · import Colab batch results and finalize each raw GLB
#
# Usage:
#   scripts/import-colab-raw.sh <asset_factory_glb_batch.zip | directory | single.glb> [options] [-- extra asset-pipeline args]
#
# Conventions:
#   - Each `<asset-id>.glb` maps to prompts/catalog.json; unregistered ids use
#     the prop defaults and the `custom` suite.
#   - Multi-seed files `<asset-id>_s42.glb` are skipped by default (pick one and
#     rename it to `<asset-id>.glb`). Pass --all-seeds to finalize every seed to
#     work/variants/<id>/s<seed>/.
#   - This script only finalizes and renders previews. To copy into library/:
#       scripts/asset-pipeline.sh <id> --from-raw <raw> --register

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
RAW_ROOT="$ROOT_DIR/work/colab_raw"

die() { printf 'import-colab-raw: %s\n' "$*" >&2; exit 1; }
note() { printf '[import-colab-raw] %s\n' "$*"; }

usage() {
  cat <<'EOF'
Usage:
  scripts/import-colab-raw.sh <zip | directory | single.glb> [options] [-- pipeline args]

Options:
  --all-seeds       Finalize every <id>_s<seed>.glb variant
  --only <id>       Only process one asset id
  --                Forward remaining arguments to scripts/asset-pipeline.sh
EOF
}

INPUT_PATH=""
ALL_SEEDS=0
ONLY_ID=""
FORWARD_ARGS=()

while [[ $# -gt 0 ]]; do
  case "$1" in
    -h|--help) usage; exit 0 ;;
    --all-seeds) ALL_SEEDS=1; shift ;;
    --only) [[ $# -ge 2 ]] || die "--only 需要资产 id"; ONLY_ID="$2"; shift 2 ;;
    --) shift; FORWARD_ARGS+=("$@"); break ;;
    -*) die "未知选项：$1（--help 查看用法）" ;;
    *) [[ -z "$INPUT_PATH" ]] || die "多余参数：$1"; INPUT_PATH="$1"; shift ;;
  esac
done

[[ -n "$INPUT_PATH" ]] || { usage >&2; die "缺少输入路径"; }
[[ -e "$INPUT_PATH" ]] || die "找不到输入：$INPUT_PATH"

SRC="$(cd "$(dirname "$INPUT_PATH")" && pwd)/$(basename "$INPUT_PATH")"
mkdir -p "$RAW_ROOT"

RAW_FILES=()
if [[ -d "$SRC" ]]; then
  while IFS= read -r -d '' f; do RAW_FILES+=("$f"); done < <(find "$SRC" -maxdepth 3 -type f -name '*.glb' -print0 | sort -z)
elif [[ "$SRC" == *.zip || "$SRC" == *.ZIP ]]; then
  DEST="$RAW_ROOT/$(basename "${SRC%.*}")"
  rm -rf "$DEST"
  mkdir -p "$DEST"
  unzip -q -o "$SRC" -d "$DEST"
  while IFS= read -r -d '' f; do RAW_FILES+=("$f"); done < <(find "$DEST" -maxdepth 4 -type f -name '*.glb' -print0 | sort -z)
elif [[ "$SRC" == *.glb || "$SRC" == *.GLB ]]; then
  RAW_FILES=("$SRC")
else
  die "不支持的文件类型：${SRC}（需要 .zip / 目录 / .glb）"
fi

[[ ${#RAW_FILES[@]} -gt 0 ]] || die "未找到任何 .glb 文件"

note "找到 ${#RAW_FILES[@]} 个 GLB"
DONE=0
SKIPPED=0

for raw in "${RAW_FILES[@]}"; do
  base="$(basename "$raw")"
  stem="${base%.*}"
  id="$stem"
  variant=""
  if [[ "$stem" =~ ^(.+)_s([0-9]+)$ ]]; then
    id="${BASH_REMATCH[1]}"
    variant="${BASH_REMATCH[2]}"
    if [[ "$ALL_SEEDS" != "1" ]]; then
      note "跳过多种子文件 ${base}（选定后重命名为 ${id}.glb，或加 --all-seeds）"
      SKIPPED=$((SKIPPED + 1))
      continue
    fi
  fi
  if [[ -n "$ONLY_ID" && "$id" != "$ONLY_ID" ]]; then
    continue
  fi
  note "精修 ${base}（id=${id}${variant:+，seed=$variant}）..."
  if [[ -n "$variant" ]]; then
    EXTRA=(--out-dir "$ROOT_DIR/work/variants/$id/s$variant")
  else
    EXTRA=()
  fi
  "$SCRIPT_DIR/asset-pipeline.sh" "$id" --from-raw "$raw" "${EXTRA[@]}" "${FORWARD_ARGS[@]}"
  DONE=$((DONE + 1))
done

note "完成：精修 $DONE 个，跳过 $SKIPPED 个。"
note "预览与报告位于 work/<id>/（或 work/variants/<id>/s<seed>/）；验收后对目标资产追加 --register 入库。"
