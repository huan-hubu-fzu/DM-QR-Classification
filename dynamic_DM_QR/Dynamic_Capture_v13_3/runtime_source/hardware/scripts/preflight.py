"""Fast standard-library preflight; never runs synthesis or inference."""
import ast
from datetime import datetime
from pathlib import Path

root = Path(__file__).resolve().parents[2]
hardware = root / 'hardware'
ready = hardware / 'build/BOARD_READY.txt'
if ready.exists():
    archive = hardware / 'results/temporary'
    archive.mkdir(parents=True, exist_ok=True)
    ready.replace(archive / ('BOARD_READY_previous_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f') + '.txt'))
for path in (root / 'camera').rglob('*.py'):
    ast.parse(path.read_text(encoding='utf-8-sig'), filename=str(path))
for name in ('qr_run_match', 'qr_finder_locator', 'candidate_selector', 'dm_l_finder',
             'matrix_candidate_locator', 'texture_components', 'multiscale_matrix_locator'):
    assert (hardware / 'rtl/locator' / (name + '.sv')).is_file(), name
top = (hardware / 'rtl/tiny_barcode_mk7325fa_jtag_top.sv').read_text()
assert '563B_4C31' in top and '.qr_valid(qr_candidate_valid)' in top
assert 'texture_complete && dm_complete && qr_complete' in top
assert (hardware / 'model/fpga_mem').is_dir()
print('PASS: Python syntax, QR wiring tokens, V11 identity and source presence.')
print('This preflight is not RTL simulation or timing verification.')
