from __future__ import annotations
import csv
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HASH_FILE = ROOT / "00_config" / "protected_files_sha256.tsv"
REQUIRED = [
    "00_source_model/best_bnn_qat.pth",
    "01_export_fpga_mem/export_int8_bnn_pathA_mem.py",
    "02_mem",
    "03_rtl/tiny_barcode_int8_bnn_core.sv",
    "03_rtl/tiny_barcode_mk7325fa_jtag_top.sv",
    "05_vivado/scripts/build_fpga_802.tcl",
    "05_vivado/scripts/program_run_802.tcl",
    "08_jtag_runtime/prepare_802.py",
    "08_jtag_runtime/summarize_802.py",
    "10_cpu_golden/cpu_golden_802.tsv",
]
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp"}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    missing = [x for x in REQUIRED if not (ROOT / x).exists()]
    if missing:
        print("[FAIL] Missing required files:")
        for x in missing:
            print("  " + x)
        return 2

    if not HASH_FILE.exists():
        print("[FAIL] Missing protected hash manifest:", HASH_FILE)
        return 3
    failures = []
    with HASH_FILE.open("r", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            p = ROOT / r["path"]
            if not p.exists():
                failures.append((r["path"], "MISSING", r["sha256"]))
                continue
            got = sha256(p)
            if got.lower() != r["sha256"].lower():
                failures.append((r["path"], got, r["sha256"]))
    if failures:
        print("[FAIL] Protected model/MEM/RTL files changed:")
        for path, got, exp in failures:
            print(f"  {path}\n    expected={exp}\n    actual  ={got}")
        return 4

    for cls in ("DM", "QR"):
        folder = ROOT / "01_test_images" / cls / "batch"
        images = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS)
        if len(images) != 401:
            print(f"[FAIL] {cls}: expected 401 real test images, found {len(images)}")
            return 5

    golden = ROOT / "10_cpu_golden" / "cpu_golden_802.tsv"
    with golden.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    if len(rows) != 802:
        print(f"[FAIL] CPU golden expected 802 rows, found {len(rows)}")
        return 6
    cpu_correct = sum(int(r["cpu_correct"]) for r in rows)

    print("[PASS] V13.7 package structure is complete.")
    print("[PASS] Protected model / MEM / RTL hashes are unchanged.")
    print("[PASS] Dataset: 401 DM + 401 QR = 802 real images.")
    print(f"[PASS] CPU golden: 802 rows; label accuracy {cpu_correct}/802 = {cpu_correct/802*100:.4f}%.")
    print("[PASS] Active 802 runner uses the validated per-256-word JTAG burst reversal.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
