import numpy as np
from PIL import Image


def encode_rgb(rgb):
    """Match the locked V25 Pillow grayscale/resize and INT8 rounding."""
    gray = Image.fromarray(rgb).convert('L').resize((128, 128), Image.Resampling.BILINEAR)
    arr = np.asarray(gray, dtype=np.float32)
    q = np.clip(np.rint((arr / 127.5 - 1.0) * 128.0), -128, 127).astype(np.int8)
    return [f'{w:08X}' for w in np.frombuffer(q.tobytes(), dtype='<u4')]

