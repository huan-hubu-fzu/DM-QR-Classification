# -*- coding: utf-8 -*-
from pathlib import Path
import sys
import importlib
import importlib.util

project_dir = Path(__file__).resolve().parents[1]
paths = [
    project_dir,
    project_dir / 'models',
    project_dir / 'FP32',
    project_dir / 'FP32' / 'models',
    project_dir.parent,
    project_dir.parent / 'FP32',
    project_dir.parent / 'FP32' / 'models',
]
print('Project dir:', project_dir)
print('Search paths:')
for p in paths:
    print('  ', p, 'FOUND' if p.exists() else 'missing')
    if p.exists() and str(p.resolve()) not in sys.path:
        sys.path.insert(0, str(p.resolve()))

print('\nFile candidates:')
for p in [
    project_dir / 'tiny_barcode_fp32_teacher.py',
    project_dir / 'models' / 'tiny_barcode_fp32_teacher.py',
    project_dir / 'FP32' / 'models' / 'tiny_barcode_fp32_teacher.py',
    project_dir.parent / 'tiny_barcode_fp32_teacher.py',
    project_dir.parent / 'models' / 'tiny_barcode_fp32_teacher.py',
    project_dir.parent / 'FP32' / 'models' / 'tiny_barcode_fp32_teacher.py',
]:
    print('  ', p, 'FOUND' if p.exists() else 'missing')

print('\nImport attempts:')
for name in ['tiny_barcode_fp32_teacher', 'models.tiny_barcode_fp32_teacher', 'FP32.models.tiny_barcode_fp32_teacher']:
    try:
        m = importlib.import_module(name)
        ok = hasattr(m, 'create_tiny_barcode_fp32_teacher') or hasattr(m, 'TinyBarcodeFP32Teacher')
        print('  OK ', name, 'factory_or_class=', ok, 'file=', getattr(m, '__file__', None))
    except Exception as e:
        print('  FAIL', name, repr(e))
