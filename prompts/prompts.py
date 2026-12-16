#!/usr/bin/env python3
"""Prompt catalog reader and assembler for Google AI Asset Factory.

Usage:
  python3 prompts/prompts.py list
  python3 prompts/prompts.py prompt <id>
  python3 prompts/prompts.py catalog <id>      # full JSON for scripts
  python3 prompts/prompts.py style             # style suffix + negative prompt

Set ASSET_FACTORY_CATALOG=/path/to/catalog.json to use another catalog.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CATALOG_PATH = Path(os.environ.get("ASSET_FACTORY_CATALOG", ROOT / "catalog.json"))


def load_catalog() -> dict:
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def find_asset(catalog: dict, asset_id: str) -> dict:
    for asset in catalog["assets"]:
        if asset["id"] == asset_id:
            return asset
    raise SystemExit(f"未知资产 id：{asset_id}")


def resolved_asset(catalog: dict, asset_id: str) -> dict:
    asset = dict(find_asset(catalog, asset_id))
    defaults = catalog.get("categoryDefaults", {}).get(asset["category"], {})
    for key, value in defaults.items():
        asset.setdefault(key, value)
    asset["styleId"] = catalog["styleId"]
    return asset


def full_prompt(catalog: dict, asset_id: str) -> str:
    asset = find_asset(catalog, asset_id)
    return f"{asset['prompt'].strip()} {catalog['presentationSuffix'].strip()}"


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    catalog = load_catalog()
    cmd = sys.argv[1]
    if cmd == "list":
        for asset in catalog["assets"]:
            print(f"{asset['id']}\t{asset['category']}\t{asset['suite']}\t{asset['name']}")
    elif cmd == "prompt":
        if len(sys.argv) < 3:
            raise SystemExit("缺少资产 id")
        print(full_prompt(catalog, sys.argv[2]))
        print("\n--- NEGATIVE ---")
        print(catalog["negativePrompt"])
    elif cmd == "catalog":
        if len(sys.argv) < 3:
            raise SystemExit("缺少资产 id")
        allow_missing = "--allow-missing" in sys.argv[3:]
        asset_id = sys.argv[2]
        try:
            asset = resolved_asset(catalog, asset_id)
        except SystemExit:
            if not allow_missing:
                raise
            prop_defaults = catalog["categoryDefaults"]["prop"]
            asset = {
                "id": asset_id,
                "suite": "custom",
                "category": "prop",
                "name": asset_id,
                "outputName": f"{asset_id}.glb",
                "prompt": "",
                "notes": "未在目录中登记的临时资产",
                "heightM": prop_defaults["heightM"],
                "maxTris": prop_defaults["maxTris"],
                "textureSize": prop_defaults["textureSize"],
                "styleId": catalog["styleId"],
            }
        print(json.dumps(asset, ensure_ascii=False, indent=2))
    elif cmd == "style":
        print(json.dumps({k: catalog[k] for k in ("styleId", "styleName", "styleDoc", "presentationSuffix", "negativePrompt")}, ensure_ascii=False, indent=2))
    else:
        raise SystemExit(f"未知命令：{cmd}")


if __name__ == "__main__":
    main()
