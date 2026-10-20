from __future__ import annotations
import csv
import zlib
from pathlib import Path
import config
from preprocess import image_to_fpga_u8
from prepare_802 import collect_dataset

SOURCE = config.ROOT / "cpu_golden" / "fp32_onnx_predictions.csv"

def main() -> int:
    preds = list(csv.DictReader(SOURCE.open("r", encoding="utf-8", newline="")))
    items = collect_dataset()
    if len(preds) != len(items):
        raise RuntimeError(f"CPU predictions={len(preds)}, dataset={len(items)}")
    lines = ["index\ttrue_name\ttrue_id\trelpath\tinput_crc32\tcpu_class\tcpu_logit0\tcpu_logit1"]
    for idx, ((path, true_name, true_id), pred) in enumerate(zip(items, preds), 1):
        if int(pred["target"]) != true_id:
            raise RuntimeError(f"Class/order mismatch at row {idx}")
        payload = image_to_fpga_u8(path)
        crc = zlib.crc32(payload) & 0xffffffff
        rel = path.relative_to(config.ROOT).as_posix()
        lines.append(f"{idx}\t{true_name}\t{true_id}\t{rel}\t{crc:08X}\t{pred['pred']}\t{pred['logit_DM']}\t{pred['logit_QR']}")
    config.CPU_GOLDEN.write_text("\n".join(lines)+"\n", encoding="utf-8")
    print(f"[PASS] Built FP32 ONNX golden: {config.CPU_GOLDEN}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
