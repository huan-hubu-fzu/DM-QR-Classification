from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HARDWARE = ROOT / 'hardware'
RESULTS = ROOT / 'results'
CAMERA_INDEX = 0
CAMERA_WIDTH = 640
CAMERA_HEIGHT = 480
ROI_FRACTION = 0.60
BLANK_STD_MAX = 4.0
BLANK_RANGE_MAX = 12.0
REQUEST_TIMEOUT = 20.0
STARTUP_TIMEOUT = 180.0
VIVADO = r'D:\Xilinx\Vivado\2019.2\bin\vivado.bat'
