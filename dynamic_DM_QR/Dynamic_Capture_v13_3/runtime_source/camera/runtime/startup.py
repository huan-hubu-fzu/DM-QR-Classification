"""Terminal-only readiness gate, before acquiring the webcam."""
import queue
import time
from camera.config import STARTUP_TIMEOUT

def await_ready(replies, thread):
    start = time.monotonic()
    next_report = start
    print('[1/2] Connecting/programming FPGA and checking JTAG. Camera opens after success.', flush=True)
    while True:
        now = time.monotonic()
        if now >= next_report:
            print(f'  Initializing FPGA... {now-start:.0f}s (details: session/vivado.log)', flush=True)
            next_report = now + 5
        try:
            kind,data = replies.get(timeout=0.2)
        except queue.Empty:
            if not thread.is_alive():
                raise RuntimeError('FPGA worker exited during initialization. See session logs.')
            if time.monotonic()-start > STARTUP_TIMEOUT+10:
                raise TimeoutError('FPGA initialization timed out. Camera was not opened.')
            continue
        if kind == 'ready':
            elapsed = time.monotonic()-start
            print(f'[2/2] FPGA READY ({elapsed:.1f}s). Opening camera; automatic scanning starts now.', flush=True)
            return elapsed
        if kind == 'error':
            raise RuntimeError(f'FPGA initialization failed: {data}')
        raise RuntimeError(f'Unexpected startup event: {kind}')
