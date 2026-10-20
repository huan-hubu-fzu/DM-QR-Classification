from __future__ import annotations
import shutil
import zlib
from pathlib import Path
import config
from preprocess import image_to_fpga_i8, bytes_to_u32_hex_words


def collect_dataset() -> list[tuple[Path, str, int]]:
    items: list[tuple[Path, str, int]] = []
    for class_name in ("DM", "QR"):
        folder = config.DATASET_ROOT / class_name / "batch"
        if not folder.exists():
            raise RuntimeError(f"Dataset folder missing: {folder}")
        images = sorted(
            p for p in folder.iterdir()
            if p.is_file() and p.suffix.lower() in config.IMAGE_EXTENSIONS
        )
        expected = config.EXPECTED_PER_CLASS[class_name]
        if len(images) != expected:
            raise RuntimeError(f"{class_name}: expected {expected}, found {len(images)} in {folder}")
        items.extend((p, class_name, config.CLASS_TO_ID[class_name]) for p in images)
    if len(items) != config.EXPECTED_TOTAL:
        raise RuntimeError(f"Expected {config.EXPECTED_TOTAL} images, found {len(items)}")
    return items


def main() -> int:
    items = collect_dataset()
    if config.TMP_ROOT.exists():
        shutil.rmtree(config.TMP_ROOT)
    config.HEX_ROOT.mkdir(parents=True, exist_ok=True)

    lines = ["index\ttrue_name\ttrue_id\trelpath\thexfile\tinput_crc32"]
    print(f"Preparing {len(items)} real test images for FPGA JTAG...")
    for index, (path, true_name, true_id) in enumerate(items, start=1):
        payload = image_to_fpga_i8(path)
        words = bytes_to_u32_hex_words(payload)
        if len(words) != 4096:
            raise RuntimeError(f"{path}: expected 4096 packed words, got {len(words)}")
        crc = zlib.crc32(payload) & 0xFFFFFFFF
        hex_name = f"{index:04d}.hex"
        (config.HEX_ROOT / hex_name).write_text("\n".join(words) + "\n", encoding="ascii")
        relpath = path.relative_to(config.ROOT).as_posix()
        lines.append(f"{index}\t{true_name}\t{true_id}\t{relpath}\t{hex_name}\t{crc:08X}")
        if index % 50 == 0 or index == len(items):
            print(f"  {index}/{len(items)}")

    config.MANIFEST.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[PASS] Prepared {len(items)} images.")
    print(f"Temporary files: {config.TMP_ROOT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
