import numpy as np
from PIL import Image


def encode_rgb(rgb):
    """Match the locked V25 Pillow grayscale/resize and INT8 rounding."""
    gray = Image.fromarray(rgb).convert('L').resize((128, 128), Image.Resampling.BILINEAR)
    arr = np.asarray(gray, dtype=np.float32)
    q = np.clip(np.rint((arr / 127.5 - 1.0) * 128.0), -128, 127).astype(np.int8)
    return [f'{w:08X}' for w in np.frombuffer(q.tobytes(), dtype='<u4')]


def encode_full_frame_rgb(rgb):
    """Pack a 128x128 raw grayscale frame for the FPGA locator.

    This temporary PC-camera adapter makes no candidate decision and performs
    no ROI crop. The future OV5640 adapter will provide the same gray stream.
    """
    gray = Image.fromarray(rgb).convert('L').resize((128, 128), Image.Resampling.BILINEAR)
    raw = np.asarray(gray, dtype=np.uint8)
    return [f'{w:08X}' for w in np.frombuffer(raw.tobytes(), dtype='<u4')]
