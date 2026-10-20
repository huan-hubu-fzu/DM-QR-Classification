from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INPUT_H = 128
INPUT_W = 128
INPUT_BYTES = INPUT_H * INPUT_W
DATASET_ROOT = ROOT / "01_test_images"
CLASS_TO_ID = {"DM": 0, "QR": 1}
ID_TO_CLASS = {0: "DM", 1: "QR"}
EXPECTED_PER_CLASS = {"DM": 401, "QR": 401}
EXPECTED_TOTAL = 802
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp"}
FPGA_CORE_CLOCK_HZ = 40_000_000
LOGIT_TOLERANCE = 1e-4

# Host-generated staging data. This folder is temporary and may be deleted at any time.
TMP_ROOT = ROOT / "06_results" / "temporary_802"
HEX_ROOT = TMP_ROOT / "image_hex"
MANIFEST = TMP_ROOT / "manifest.tsv"
LAST_RESULT_DIR_FILE = TMP_ROOT / "LAST_RESULT_DIR.txt"

# Permanent FPGA test outputs. Every run gets its own timestamped subfolder.
RESULT_ROOT = ROOT / "06_results" / "fpga_802"
LATEST_SUMMARY = RESULT_ROOT / "LATEST_802_SUMMARY.txt"
LATEST_RESULT_POINTER = RESULT_ROOT / "LATEST_802_RESULT.txt"
COPY_WRONG_SAMPLES = True

# CPU golden generated from the unchanged native C++ reference and the exact 802 images in this package.
CPU_GOLDEN = ROOT / "10_cpu_golden" / "cpu_golden_802.tsv"
