from __future__ import annotations
from pathlib import Path
import argparse
import numpy as np

IMG_EXTS = {'.png', '.jpg', '.jpeg', '.bmp', '.webp', '.tif', '.tiff'}
INPUT_H = 128
INPUT_W = 128

def load_gray_128(path: Path) -> np.ndarray:
    try:
        from PIL import Image
        img = Image.open(path).convert('L').resize((INPUT_W, INPUT_H), Image.BILINEAR)
        return np.asarray(img, dtype=np.float32)
    except Exception as pil_err:
        try:
            import cv2
            img = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
            if img is None:
                raise RuntimeError(f'cv2 failed to read {path}')
            img = cv2.resize(img, (INPUT_W, INPUT_H), interpolation=cv2.INTER_LINEAR)
            return img.astype(np.float32)
        except Exception as cv_err:
            raise RuntimeError(f'failed to read {path}: PIL={pil_err}; cv2={cv_err}')

def image_to_i8(gray: np.ndarray) -> np.ndarray:
    # Native header formula:
    #   x = gray / 127.5 - 1.0
    #   q = clamp(round(x / (1/128)), -128, 127)
    q = np.rint((gray / 127.5 - 1.0) * 128.0)
    q = np.clip(q, -128, 127).astype(np.int8)
    return q.reshape(-1)

def convert_class(src_dir: Path, dst_dir: Path) -> int:
    if not src_dir.exists():
        print(f'Warning: missing {src_dir}')
        return 0
    dst_dir.mkdir(parents=True, exist_ok=True)
    n = 0
    for p in sorted(src_dir.rglob('*')):
        if not p.is_file() or p.suffix.lower() not in IMG_EXTS:
            continue
        rel = p.relative_to(src_dir)
        out = (dst_dir / rel).with_suffix('.bin')
        out.parent.mkdir(parents=True, exist_ok=True)
        arr = image_to_i8(load_gray_128(p))
        out.write_bytes(arr.tobytes())
        n += 1
    return n

def main() -> int:
    ap = argparse.ArgumentParser(description='Convert tiny_barcode test images to native int8 .bin inputs')
    ap.add_argument('--src', default='data/test')
    ap.add_argument('--dst', default='inputs_i8_test')
    args = ap.parse_args()
    src = Path(args.src)
    dst = Path(args.dst)
    total = 0
    total += convert_class(src / 'DM', dst / 'DM')
    total += convert_class(src / 'QR', dst / 'QR')
    print(f'Wrote {total} int8 bin files to {dst}')
    return 0 if total > 0 else 2

if __name__ == '__main__':
    raise SystemExit(main())
