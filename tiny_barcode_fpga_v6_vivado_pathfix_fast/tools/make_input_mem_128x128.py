#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Convert one image to the 128x128 signed-int8 .mem format used by the Vivado TB.

Default usage from the project root:
    python tools/make_input_mem_128x128.py

Optional usage:
    python tools/make_input_mem_128x128.py --image 01_test_images/test_qr.png
    python tools/make_input_mem_128x128.py --image your.png --out 02_mem/input_128x128_int8.mem
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from PIL import Image

IMG_W = 128
IMG_H = 128


def image_to_i8(gray_u8: np.ndarray) -> np.ndarray:
    # Keep this identical to 01_export_fpga_mem/export_int8_bnn_pathA_mem.py.
    q = np.rint((gray_u8.astype(np.float32) / 127.5 - 1.0) * 128.0)
    return np.clip(q, -128, 127).astype(np.int8).reshape(-1)


def int8_to_hex(v: int) -> str:
    return f"{v & 0xFF:02X}"


def parse_args() -> argparse.Namespace:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description="Create Vivado input_128x128_int8.mem from one image.")
    parser.add_argument(
        "--image",
        default=str(root / "01_test_images" / "test_qr.png"),
        help="Input PNG/JPG/BMP image. Default: 01_test_images/test_qr.png",
    )
    parser.add_argument(
        "--out",
        default=str(root / "02_mem" / "input_128x128_int8.mem"),
        help="Output .mem path. Default: 02_mem/input_128x128_int8.mem",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    image_path = Path(args.image).resolve()
    out_mem_path = Path(args.out).resolve()

    if not image_path.exists():
        raise FileNotFoundError(f"input image not found: {image_path}")

    out_mem_path.parent.mkdir(parents=True, exist_ok=True)

    img = Image.open(image_path).convert("L").resize((IMG_W, IMG_H), Image.BILINEAR)
    arr_u8 = np.asarray(img, dtype=np.uint8)
    arr_s8 = image_to_i8(arr_u8)

    with out_mem_path.open("w", encoding="ascii", newline="\n") as f:
        for v in arr_s8:
            f.write(int8_to_hex(int(v)) + "\n")

    print("Done.")
    print(f"Input image : {image_path}")
    print(f"Output mem  : {out_mem_path}")
    print(f"Lines       : {arr_s8.size}")
    print(f"Min / Max   : {arr_s8.min()} / {arr_s8.max()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
