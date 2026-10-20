from pathlib import Path

VERSION_ROOT = Path(__file__).resolve().parents[1]
ROOT = VERSION_ROOT.parents[1]
INPUT_H = 128
INPUT_W = 128
INPUT_BYTES = INPUT_H * INPUT_W
DATASET_ROOT = ROOT / "01_test_images"
CLASS_TO_ID = {"DM": 0, "QR": 1}
ID_TO_CLASS = {0: "DM", 1: "QR"}
EXPECTED_PER_CLASS = {"DM": 401, "QR": 401}
EXPECTED_TOTAL = 802
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp"}
FPGA_CORE_CLOCK_HZ = 67_500_000
LOGIT_TOLERANCE = 1e-4

TMP_ROOT = VERSION_ROOT / "results" / "temporary"
HEX_ROOT = TMP_ROOT / "image_hex"
MANIFEST = TMP_ROOT / "manifest.tsv"
LAST_RESULT_DIR_FILE = TMP_ROOT / "LAST_RESULT_DIR.txt"
RESULT_ROOT = VERSION_ROOT / "results" / "fpga"
LATEST_SUMMARY = RESULT_ROOT / "LATEST_802_SUMMARY.txt"
LATEST_RESULT_POINTER = RESULT_ROOT / "LATEST_802_RESULT.txt"
COPY_WRONG_SAMPLES = True
CPU_GOLDEN = ROOT / "10_cpu_golden" / "cpu_golden_802.tsv"
