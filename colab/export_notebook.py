#!/usr/bin/env python3
"""Convert the percent-format script colab_batch.py into a Jupyter notebook.

Usage:
  python3 colab/export_notebook.py
  python3 colab/export_notebook.py --input colab/colab_batch.py --output colab/google_ai_asset_factory_batch.ipynb
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def split_cells(source: str) -> list[dict]:
    cells: list[dict] = []
    kind = "code"
    lines: list[str] = []

    def flush() -> None:
        if kind == "markdown":
            while lines and not lines[0].strip():
                lines.pop(0)
            while lines and not lines[-1].strip():
                lines.pop()
            if not lines:
                return
            text = "\n".join(line[2:] if line.startswith("# ") else (line[1:] if line == "#" else line) for line in lines)
            src = [part + "\n" for part in text.split("\n")]
            cells.append({"cell_type": "markdown", "metadata": {}, "source": src})
        else:
            body = list(lines)
            while body and not body[0].strip():
                body.pop(0)
            while body and not body[-1].strip():
                body.pop()
            if not body:
                return
            cells.append({
                "cell_type": "code",
                "execution_count": None,
                "metadata": {},
                "outputs": [],
                "source": [line + "\n" for line in body[:-1]] + [body[-1]],
            })

    for raw_line in source.splitlines():
        if raw_line.startswith("# %%"):
            flush()
            kind = "markdown" if "[markdown]" in raw_line else "code"
            lines = []
        else:
            lines.append(raw_line)
    flush()
    return cells


def build_notebook(source: str) -> dict:
    return {
        "cells": split_cells(source),
        "metadata": {
            "colab": {"provenance": [], "gpuType": "A100"},
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python", "version": "3.11"},
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }


def main() -> None:
    here = Path(__file__).resolve().parent
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--input", type=Path, default=here / "colab_batch.py")
    p.add_argument("--output", type=Path, default=here / "google_ai_asset_factory_batch.ipynb")
    args = p.parse_args()
    notebook = build_notebook(args.input.read_text(encoding="utf-8"))
    args.output.write_text(json.dumps(notebook, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {args.output} ({len(notebook['cells'])} cells)")


if __name__ == "__main__":
    main()
