import os
import subprocess
import time
from pathlib import Path
from camera.config import HARDWARE, VIVADO, STARTUP_TIMEOUT, REQUEST_TIMEOUT, JTAG_SCRIPT
from camera.fpga.mailbox_io import retry_io


class JtagTransport:
    """One persistent Vivado process; one request at a time, atomic mailbox."""
    def __init__(self, session):
        self.session = session
        self.proc = None
        self.log = None

    def start(self, stopped):
        ready = HARDWARE / 'build/BOARD_READY.txt'
        if not ready.exists() or 'version_magic=0x563B4C31' not in ready.read_text(encoding='utf-8'):
            raise RuntimeError('V11 build has not passed verification/timing. Run RUN_ALL_SIM_VIVADO_FPGA.bat.')
        bit = HARDWARE / 'build/bitstream/tiny_barcode_v11_qr_dm_60m.bit'
        if not bit.exists():
            raise RuntimeError('Bitstream missing. Run RUN_ALL_SIM_VIVADO_FPGA.bat first.')
        if not Path(VIVADO).exists():
            raise RuntimeError('Vivado not found; edit camera/config.py VIVADO.')
        self.log = (self.session / 'vivado.log').open('w', encoding='utf-8')
        env = os.environ.copy()
        env['CAMERA_MAILBOX'] = str(self.session)
        env['CAMERA_HARDWARE'] = str(HARDWARE)
        command = f'"{VIVADO}" -mode batch -source "{JTAG_SCRIPT}" -nolog -nojournal'
        self.proc = subprocess.Popen(command, shell=True, cwd=self.session, env=env,
                                     stdout=self.log, stderr=subprocess.STDOUT,
                                     creationflags=subprocess.CREATE_NO_WINDOW)
        self._wait(self.session / 'ready.txt', STARTUP_TIMEOUT, stopped)

    def _wait(self, path, timeout, stopped):
        deadline = time.monotonic() + timeout
        while not path.exists():
            error = self.session / 'error.txt'
            if error.exists():
                raise RuntimeError(error.read_text(encoding='utf-8'))
            if stopped.is_set():
                raise RuntimeError('Stopped')
            if self.proc.poll() is not None:
                raise RuntimeError('Vivado exited. See session vivado.log.')
            if time.monotonic() > deadline:
                raise TimeoutError('JTAG timeout. See session vivado.log; no automatic retry.')
            time.sleep(0.01)

    def infer(self, frame_id, words, stopped):
        tmp = self.session / 'request.tmp'
        retry_io(lambda: tmp.write_text(str(frame_id)+'\n'+'\n'.join(words)+'\n', encoding='ascii'), stopped)
        retry_io(lambda: tmp.replace(self.session / 'request.txt'), stopped)
        response = self.session / 'response.txt'
        self._wait(response, REQUEST_TIMEOUT, stopped)
        fields = retry_io(lambda: response.read_text(encoding='ascii'), stopped).split()
        retry_io(lambda: response.unlink(), stopped)
        seq,pred,l0,l1,cycles,load_ms,e2e_ms,x0,y0,x1,y1,score,source=map(int,fields)
        if seq != frame_id or pred not in (0,1,2) or (pred != 2 and cycles <= 0):
            raise RuntimeError('Invalid/stale FPGA response')
        return dict(frame_id=seq,prediction=('DM','QR','NONE')[pred],logit0=l0/1048576,
                    logit1=l1/1048576,core_ms=cycles/60000,load_ms=load_ms,e2e_ms=e2e_ms,
                    fpga_box_128=[x0,y0,x1,y1],locator_score=score,
                    locator_source={0:'none',1:'matrix_texture',2:'dm_l_border',3:'qr_three_finders'}.get(source,'invalid'))

    def close(self):
        (self.session / 'stop.txt').touch()
        if self.proc is not None:
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                # Terminate only the process tree launched for this session.
                subprocess.run(['taskkill','/PID',str(self.proc.pid),'/T','/F'],
                               capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        if self.log:
            self.log.close()
