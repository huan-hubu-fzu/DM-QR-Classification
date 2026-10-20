"""Retry transient Windows locks without resending FPGA inference."""
import time

def retry_io(operation, stopped, timeout=3.0):
    deadline = time.monotonic() + timeout
    while True:
        if stopped.is_set():
            raise RuntimeError('Stopped')
        try:
            return operation()
        except OSError as exc:
            if not isinstance(exc, PermissionError) and getattr(exc,'winerror',None) not in (5,32,33):
                raise
            if time.monotonic() >= deadline:
                raise RuntimeError(f'File remained locked: {exc}') from exc
            stopped.wait(0.02)
