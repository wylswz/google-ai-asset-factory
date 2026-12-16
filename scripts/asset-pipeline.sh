#!/usr/bin/env bash
#
# Google AI Asset Factory · finalize a raw image-to-3D GLB with headless Blender
#
# Workflow:
#   Nano Banana prompt -> reference image -> Colab / TRELLIS.2 raw GLB
#   -> this script (normalize / decimate / resize textures / render previews)
#   -> (optional) --register into library/ with provenance.
#
# Typical usage:
#   # 1) Print the Nano Banana prompt for an asset id
#   scripts/asset-pipeline.sh sample_stone_lantern --prompt
#
#   # 2) Save the generated reference image to work/<id>/reference.png, run Colab
#   #    (see colab/README.md), then finalize the returned raw GLB:
#   scripts/asset-pipeline.sh sample_stone_lantern --from-raw work/sample_stone_lantern/sample_stone_lantern-raw.glb
#
#   # 3) Or import a whole Colab zip/directory at once
#   scripts/import-colab-raw.sh ~/Downloads/asset_factory_glb_batch.zip
#
#   # 4) Review previews + report.json, then copy into library/ and ASSET_SOURCES.md
#   scripts/asset-pipeline.sh sample_stone_lantern --from-raw raw.glb --register

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
PROMPTS_DIR="$ROOT_DIR/prompts"
FINALIZER="$SCRIPT_DIR/finalize_glb.py"
REGISTER="$SCRIPT_DIR/register_asset.py"
BLENDER_BIN="${BLENDER_BIN:-/Applications/Blender.app/Contents/MacOS/Blender}"
[ -x "$BLENDER_BIN" ] || BLENDER_BIN="$(command -v blender || true)"

die() { printf 'asset-pipeline: %s\n' "$*" >&2; exit 1; }
note() { printf '[asset-pipeline] %s\n' "$*"; }

usage() {
  cat <<'EOF'
Usage:
  scripts/asset-pipeline.sh <asset-id> --prompt
  scripts/asset-pipeline.sh <asset-id> [--from-raw <raw.glb>] [options]

Options:
  --prompt             Print the Nano Banana prompt and negative constraints, then exit
  --image <path>       Reference image (default: work/<id>/reference.png)
  --from-raw <path>    Raw GLB to finalize (default: work/<id>/<id>-raw.glb or work/<id>/raw.glb)
  --out-dir <path>     Working directory (default: work/<id>)
  --register           Copy the final GLB into library/ and update library/ASSET_SOURCES.md
  --texture <px>       Max texture edge (default: catalog budget)
  --tris <n>           Max triangle budget (default: catalog budget)
  --height <m>         Target height in meters (default: catalog budget)
  --yaw <deg>          Extra rotation around Blender Z
  --pitch <deg>        Extra rotation around Blender X
  --no-preview         Skip front/three-quarter/back preview renders
  --skip-image-check   Skip the reference-image resolution check

Environment:
  BLENDER_BIN          Blender executable (default: /Applications/Blender.app/... or `blender`)
  ASSET_FACTORY_CATALOG  Optional path to a custom prompts catalog.json
  LIBRARY_DIR          Output library for --register (default: <repo>/library)
EOF
}

ASSET_ID=""
IMAGE=""
FROM_RAW=""
OUT_DIR=""
REGISTER_ASSET=0
PRINT_PROMPT=0
TEXTURE=""
TRIS=""
HEIGHT=""
YAW=""
PITCH=""
NO_PREVIEW=0
SKIP_IMAGE_CHECK=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    -h|--help) usage; exit 0 ;;
    --prompt) PRINT_PROMPT=1; shift ;;
    --image) [[ $# -ge 2 ]] || die "--image 需要路径"; IMAGE="$2"; shift 2 ;;
    --from-raw) [[ $# -ge 2 ]] || die "--from-raw 需要路径"; FROM_RAW="$2"; shift 2 ;;
    --out-dir) [[ $# -ge 2 ]] || die "--out-dir 需要路径"; OUT_DIR="$2"; shift 2 ;;
    --register) REGISTER_ASSET=1; shift ;;
    --texture) [[ $# -ge 2 ]] || die "--texture 需要尺寸"; TEXTURE="$2"; shift 2 ;;
    --tris) [[ $# -ge 2 ]] || die "--tris 需要面数"; TRIS="$2"; shift 2 ;;
    --height) [[ $# -ge 2 ]] || die "--height 需要米数"; HEIGHT="$2"; shift 2 ;;
    --yaw) [[ $# -ge 2 ]] || die "--yaw 需要角度"; YAW="$2"; shift 2 ;;
    --pitch) [[ $# -ge 2 ]] || die "--pitch 需要角度"; PITCH="$2"; shift 2 ;;
    --no-preview) NO_PREVIEW=1; shift ;;
    --skip-image-check) SKIP_IMAGE_CHECK=1; shift ;;
    --) shift; break ;;
    -*) die "未知选项：$1（--help 查看用法）" ;;
    *) [[ -z "$ASSET_ID" ]] || die "多余参数：$1"; ASSET_ID="$1"; shift ;;
  esac
done

[[ -n "$ASSET_ID" ]] || { usage >&2; die "缺少资产 id（python3 prompts/prompts.py list 查看全部）"; }

CATALOG_JSON="$(python3 "$PROMPTS_DIR/prompts.py" catalog "$ASSET_ID" --allow-missing)"

if [[ "$PRINT_PROMPT" == "1" ]]; then
  python3 "$PROMPTS_DIR/prompts.py" prompt "$ASSET_ID"
  exit 0
fi

field() { python3 -c 'import json,sys; d=json.load(sys.stdin); v=d.get(sys.argv[1],""); print(v)' "$1" <<<"$CATALOG_JSON"; }

SUITE="$(field suite)"
OUTPUT_NAME="$(field outputName)"
CATEGORY="$(field category)"
STYLE_ID="$(field styleId)"
CATALOG_HEIGHT="$(field heightM)"
CATALOG_TRIS="$(field maxTris)"
CATALOG_TEXTURE="$(field textureSize)"
TARGET_HEIGHT="${HEIGHT:-$CATALOG_HEIGHT}"
TARGET_TRIS="${TRIS:-$CATALOG_TRIS}"
TARGET_TEXTURE="${TEXTURE:-$CATALOG_TEXTURE}"
YAW_DEG="${YAW:-0}"
PITCH_DEG="${PITCH:-0}"

WORK_DIR="${OUT_DIR:-$ROOT_DIR/work/$ASSET_ID}"
mkdir -p "$WORK_DIR"
WORK_DIR="$(cd "$WORK_DIR" && pwd)"
REF_IMAGE="${IMAGE:-$WORK_DIR/reference.png}"
if [[ -f "$REF_IMAGE" ]]; then
  REF_IMAGE="$(cd "$(dirname "$REF_IMAGE")" && pwd)/$(basename "$REF_IMAGE")"
else
  REF_IMAGE=""
fi

note "资产：${ASSET_ID}（${CATEGORY}，套件 ${SUITE}，输出 ${OUTPUT_NAME}）"
note "目标：高 ${TARGET_HEIGHT}m / ≤${TARGET_TRIS} 三角面 / 贴图 ≤${TARGET_TEXTURE}px"

# Reference image sanity check: dimensions and a reminder for manual review.
if [[ -n "$REF_IMAGE" && "$SKIP_IMAGE_CHECK" != "1" ]]; then
  python3 - "$REF_IMAGE" <<'PY'
import sys
from pathlib import Path
path = Path(sys.argv[1])
try:
    from PIL import Image
except Exception:
    print(f"[asset-pipeline] 参考图：{path}（未安装 Pillow，跳过尺寸检查）")
    raise SystemExit(0)
with Image.open(path) as img:
    w, h = img.size
    mode = img.mode
print(f"[asset-pipeline] 参考图：{path}（{w}x{h} {mode}）")
warnings = []
if min(w, h) < 512:
    warnings.append(f"分辨率过低（{w}x{h}），图生 3D 效果会明显下降，建议至少 1024x1024")
if abs(w - h) > max(w, h) * 0.25:
    warnings.append("参考图不是近似方形；主体可能被裁切或周围留白过多")
if mode in ("RGBA", "LA", "P"):
    print("[asset-pipeline] 检测到透明通道：请确认主体完整且透明边缘干净")
for warning in warnings:
    print(f"[asset-pipeline] 警告：{warning}")
PY
fi

RAW_GLB=""
if [[ -n "$FROM_RAW" ]]; then
  [[ -f "$FROM_RAW" ]] || die "找不到 --from-raw 文件：$FROM_RAW"
  RAW_GLB="$(cd "$(dirname "$FROM_RAW")" && pwd)/$(basename "$FROM_RAW")"
  note "使用 raw GLB：$RAW_GLB"
elif [[ -f "$WORK_DIR/${ASSET_ID}-raw.glb" ]]; then
  RAW_GLB="$WORK_DIR/${ASSET_ID}-raw.glb"
  note "使用 raw GLB：$RAW_GLB"
elif [[ -f "$WORK_DIR/raw.glb" ]]; then
  RAW_GLB="$WORK_DIR/raw.glb"
  note "使用 raw GLB：$RAW_GLB"
else
  die "找不到 raw GLB。请先按 docs/COLAB.md 在 Colab 生成，再用 --from-raw 指定，或放到 $WORK_DIR/${ASSET_ID}-raw.glb"
fi

[[ -x "$BLENDER_BIN" ]] || die "找不到 Blender（设置 BLENDER_BIN 或安装 /Applications/Blender.app）"

OUT_GLB="$WORK_DIR/out/$OUTPUT_NAME"
REPORT="$WORK_DIR/report.json"
PREVIEW_PREFIX="$WORK_DIR/preview/${ASSET_ID}"
note "Blender 无头精修（归一化 / 减面 / 贴图压缩 / 预览）..."
BLENDER_ARGS=(
  --background --factory-startup
  --python "$FINALIZER" --
  --input "$RAW_GLB"
  --out "$OUT_GLB"
  --report "$REPORT"
  --name "$ASSET_ID"
  --category "$CATEGORY"
  --height "$TARGET_HEIGHT"
  --tris "$TARGET_TRIS"
  --texture "$TARGET_TEXTURE"
  --yaw-deg "$YAW_DEG"
  --pitch-deg "$PITCH_DEG"
)
if [[ "$NO_PREVIEW" != "1" ]]; then
  BLENDER_ARGS+=(--preview-prefix "$PREVIEW_PREFIX")
fi
"$BLENDER_BIN" "${BLENDER_ARGS[@]}" 2>&1 | tee "$WORK_DIR/finalize.log"

# Write a pipeline summary for review and provenance.
python3 - "$WORK_DIR" "$ASSET_ID" "$REF_IMAGE" "$RAW_GLB" "$OUT_GLB" "$REPORT" "$STYLE_ID" <<'PY'
import json, sys
from pathlib import Path
work, asset_id, ref, raw, out, report_path, style_id = sys.argv[1:8]
def load(p):
    fp = Path(p)
    return json.loads(fp.read_text(encoding="utf-8")) if fp.is_file() else {}
summary = {
    "assetId": asset_id,
    "reference": ref,
    "rawGlb": raw,
    "finalGlb": out,
    "styleId": style_id,
    "report": load(report_path),
}
(Path(work) / "pipeline.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
PY

if [[ "$REGISTER_ASSET" == "1" ]]; then
  LIBRARY_DIR="${LIBRARY_DIR:-$ROOT_DIR/library}"
  note "入库：复制到 $LIBRARY_DIR/models/$SUITE/$OUTPUT_NAME 并登记 $LIBRARY_DIR/ASSET_SOURCES.md"
  REG_ARGS=(
    --glb "$OUT_GLB"
    --id "$ASSET_ID"
    --suite "$SUITE"
    --name "$OUTPUT_NAME"
    --report "$REPORT"
    --style-id "$STYLE_ID"
    --library-dir "$LIBRARY_DIR"
    --source-note "TRELLIS.2 + Blender finalize"
  )
  if [[ -n "$REF_IMAGE" ]]; then REG_ARGS+=(--reference "$REF_IMAGE"); fi
  python3 "$REGISTER" "${REG_ARGS[@]}"
fi

note "完成：$OUT_GLB"
note "预览：${PREVIEW_PREFIX}_front.png / ${PREVIEW_PREFIX}_threequarter.png / ${PREVIEW_PREFIX}_back.png"
note "验收报告：${REPORT}（请核对警告、朝向、面数、贴图，再决定是否 --register）"
