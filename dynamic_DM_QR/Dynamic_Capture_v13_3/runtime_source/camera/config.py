from pathlib import Path
CAMERA_ROOT=Path(__file__).resolve().parent
PROJECT_ROOT=CAMERA_ROOT.parent
HARDWARE=PROJECT_ROOT/'hardware'
RESULTS=CAMERA_ROOT/'results'
JTAG_SCRIPT=CAMERA_ROOT/'fpga'/'tcl'/'jtag_server.tcl'
CAMERA_INDEX=0
CAMERA_WIDTH=640
CAMERA_HEIGHT=480
REQUEST_TIMEOUT=20.0
STARTUP_TIMEOUT=180.0
VIVADO=r'D:\Xilinx\Vivado\2019.2\bin\vivado.bat'
FRAME_BUFFER_SIZE=8
MAX_FRAME_ATTEMPTS=1
CAPTURE_INTERVAL=0.0
# A specialized finder proposal is strong enough for immediate acceptance.
# Generic texture needs a clear binary-classifier margin because the locked
# model has no trained background class.
GENERIC_MIN_LOGIT_MARGIN=1.50
