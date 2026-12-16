#!/usr/bin/env python3
"""Copy an approved image-to-3D GLB into library/ and record its provenance.

Usage:
  python3 scripts/register_asset.py \
      --glb work/sample_stone_lantern/out/sample_stone_lantern.glb \
      --id sample_stone_lantern --suite samples-props --name sample_stone_lantern.glb \
      --report work/sample_stone_lantern/report.json \
      --reference work/sample_stone_lantern/reference.png \
      --source-note "TRELLIS.2 + Blender finalize"

Output layout:
  library/models/<suite>/<name>
  library/ASSET_SOURCES.md
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from datetime import date
from pathlib import Path

SECTION_TITLE = "## AI 辅助图生 3D 资产（TRELLIS.2 + Blender 精修，待人工复核）"
TABLE_HEADER = [
    "| file | source | author | license | url | modified | attribution | date | sha256 |",
    "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--glb", required=True)
    p.add_argument("--id", required=True)
    p.add_argument("--suite", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--report", default="")
    p.add_argument("--reference", default="")
    p.add_argument("--library-dir", default="library", help="Asset library root (default: library)")
    p.add_argument("--style-id", default="", help="Optional style id recorded in the source note")
    p.add_argument("--source-note", default="TRELLIS.2 图生 3D + Blender 精修")
    p.add_argument("--license-note", default="AI 辅助生成（待人工复核）")
    p.add_argument("--asset-date", default=date.today().isoformat())
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()

    glb = Path(args.glb).expanduser().resolve()
    if not glb.is_file():
        raise SystemExit(f"找不到 GLB：{glb}")
    library_dir = Path(args.library_dir).expanduser().resolve()
    sources_md = library_dir / "ASSET_SOURCES.md"
    suite_dir = library_dir / "models" / args.suite
    target = suite_dir / args.name
    rel_path = f"models/{args.suite}/{args.name}"
    digest = sha256(glb)
    size_kb = glb.stat().st_size / 1024.0

    report = {}
    if args.report:
        rp = Path(args.report).expanduser().resolve()
        if rp.is_file():
            report = json.loads(rp.read_text(encoding="utf-8"))
    metrics = report.get("metrics", {})
    tris = metrics.get("triangles", "?")
    parts = [args.source_note, f"{tris} 三角面", f"{size_kb:.0f} KB"]
    if args.style_id:
        parts.append(f"风格 {args.style_id}")
    summary = "；".join(parts)
    ref_name = Path(args.reference).name if args.reference else f"{args.id}_reference.png"

    if args.dry_run:
        print(f"[dry-run] 将复制到 {target}")
        print(f"[dry-run] 登记到 {sources_md}（sha256={digest}）")
        return

    suite_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(glb, target)

    row = (
        f"| `{rel_path}` | {summary} | 项目自制（AI 辅助） | {args.license_note} | — | "
        f"输入参考图 `{ref_name}`；Blender 归一化/减面/贴图压缩 | "
        f"需人工复核条款与内容 | {args.asset_date} | sha256 `{digest}` |"
    )

    md = sources_md.read_text(encoding="utf-8") if sources_md.is_file() else ""
    lines = md.splitlines()
    replaced = False
    for i, line in enumerate(lines):
        if line.startswith(f"| `{rel_path}` |"):
            lines[i] = row
            replaced = True
            break
    if not replaced:
        if SECTION_TITLE not in md:
            lines.extend([
                "",
                SECTION_TITLE,
                "",
                "> 规则：AI 参考图 + 图生 3D + Blender 脚本精修的资产。",
                "> 入库前必须通过验收报告与预览图人工复核，并核对模型、服务和生成内容的许可与本地法规。",
                "",
            ])
            lines.extend(TABLE_HEADER)
        sec_idx = lines.index(SECTION_TITLE)
        insert_at = len(lines)
        for i in range(sec_idx + 1, len(lines)):
            if lines[i].startswith("## "):
                insert_at = i
                break
        last_table = sec_idx
        for i in range(sec_idx, insert_at):
            if lines[i].startswith("|"):
                last_table = i
        lines.insert(last_table + 1, row)
    sources_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[register] 已复制 {target}")
    print(f"[register] 已更新 {sources_md}（sha256 {digest[:12]}…）")


if __name__ == "__main__":
    main()
