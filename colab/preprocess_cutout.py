#!/usr/bin/env python3
"""Turn a Nano Banana reference image into a centered 1024x1024 RGBA cutout.

Requires: `pip install rembg onnxruntime pillow numpy`.

Example:
  python3 colab/preprocess_cutout.py \
      --input work/sample_wayfarer/reference.jpg \
      --output work/sample_wayfarer/front.png \
      --preview work/sample_wayfarer/input-preview.jpg
"""
from __future__ import annotations

import argparse
import time


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--input", default="/content/nano_reference.jpg")
    p.add_argument("--output", default="/content/front.png")
    p.add_argument("--preview", default="/content/input-preview.jpg")
    p.add_argument("--model", default="isnet-general-use")
    args = p.parse_args()

    # Import optional dependencies lazily so --help works without installing them.
    from PIL import Image
    from rembg import new_session, remove
    import numpy as np

    src = Image.open(args.input).convert("RGB")
    print("src", src.size, flush=True)
    t = time.time()
    sess = new_session(args.model)
    cut = remove(
        src,
        session=sess,
        alpha_matting=True,
        alpha_matting_foreground_threshold=235,
        alpha_matting_background_threshold=12,
        alpha_matting_erode_size=6,
    )
    print("rembg done", round(time.time() - t, 1), cut.mode, flush=True)
    a = np.array(cut.getchannel("A"))
    ys, xs = np.where(a > 16)
    if len(xs) == 0:
        raise SystemExit("抠图结果为空：请检查主体是否与背景有足够对比度")
    box = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
    crop = cut.crop(box)
    print("bbox", box, "crop", crop.size, flush=True)
    side = int(max(crop.size) / 0.86)
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    canvas.paste(crop, ((side - crop.width) // 2, (side - crop.height) // 2))
    canvas = canvas.resize((1024, 1024), Image.LANCZOS)
    canvas.save(args.output)
    white = Image.new("RGB", canvas.size, (217, 217, 217))
    white.paste(canvas, (0, 0), canvas)
    white.save(args.preview, quality=92)
    print("saved", args.output, flush=True)


if __name__ == "__main__":
    main()
