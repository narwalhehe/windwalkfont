#!/usr/bin/env python3
"""Convert mapped character JPGs to SVGs using genwwnkt0.py's preprocessing + potrace."""

import json
import os
import subprocess
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

CHARMAP_FILE = Path("/tmp/nstm_charmap.json")
BMP_DIR = Path("/tmp/nstm_bmp")
SVG_DIR = Path("/tmp/nstm_svg")


def convert_one(item: tuple[str, str]) -> tuple[str, bool, str]:
    cp, jpg_path = item
    bmp_path = BMP_DIR / f"{cp}.bmp"
    svg_path = SVG_DIR / f"{cp}.svg"
    if svg_path.exists() and svg_path.stat().st_size > 0:
        return cp, True, "cached"
    try:
        img = Image.open(jpg_path).convert("L")
        median = img.filter(ImageFilter.MedianFilter(size=3))
        arr = np.asarray(median)
        thresh = np.where(arr > 150, 255, 0).astype(np.uint8)
        blurred = Image.fromarray(thresh, mode="L").filter(ImageFilter.BoxBlur(2))
        blurred.save(bmp_path, format="BMP")
        subprocess.run(
            ["/usr/bin/potrace", "-s", str(bmp_path), "-o", str(svg_path)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        bmp_path.unlink(missing_ok=True)
        return cp, True, "ok"
    except Exception as e:
        bmp_path.unlink(missing_ok=True)
        return cp, False, str(e)


def main() -> None:
    BMP_DIR.mkdir(parents=True, exist_ok=True)
    SVG_DIR.mkdir(parents=True, exist_ok=True)

    charmap = json.loads(CHARMAP_FILE.read_text())
    items = [(cp, info["path"]) for cp, info in charmap.items()]
    print(f"Converting {len(items)} character images to SVG...", flush=True)

    ok_count = 0
    fail_count = 0
    workers = min(8, os.cpu_count() or 4)
    with ProcessPoolExecutor(max_workers=workers) as ex:
        futures = [ex.submit(convert_one, it) for it in items]
        for i, fut in enumerate(as_completed(futures), 1):
            cp, ok, msg = fut.result()
            if ok:
                ok_count += 1
            else:
                fail_count += 1
                print(f"FAIL {cp}: {msg}", flush=True)
            if i % 500 == 0:
                print(f"  Progress: {i}/{len(items)} (ok={ok_count}, fail={fail_count})", flush=True)

    print(f"Done: ok={ok_count}, fail={fail_count}", flush=True)


if __name__ == "__main__":
    main()
