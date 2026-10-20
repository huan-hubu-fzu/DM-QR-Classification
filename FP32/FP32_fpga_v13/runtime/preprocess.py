from __future__ import annotations
from pathlib import Path
import numpy as np
from PIL import Image
from config import INPUT_H, INPUT_W, INPUT_BYTES


def image_to_fpga_u8(path: Path) -> bytes:
    """Resize exactly as the FP32 ONNX path; normalization is done in FP32 hardware."""
    with Image.open(path) as img:
        gray = img.convert("L").resize((INPUT_W, INPUT_H), Image.Resampling.BILINEAR)
        arr = np.asarray(gray, dtype=np.uint8).reshape(-1)
    if arr.size != INPUT_BYTES:
        raise RuntimeError(f"Unexpected input size after preprocessing: {arr.size}")
    return arr.tobytes(order="C")


def bytes_to_u32_hex_words(payload: bytes) -> list[str]:
    if len(payload) != INPUT_BYTES or len(payload) % 4:
        raise ValueError(f"Expected {INPUT_BYTES} bytes, got {len(payload)}")
    words: list[str] = []
    for i in range(0, len(payload), 4):
        b0, b1, b2, b3 = payload[i:i+4]
        word = b0 | (b1 << 8) | (b2 << 16) | (b3 << 24)
        words.append(f"{word:08X}")
    return words
