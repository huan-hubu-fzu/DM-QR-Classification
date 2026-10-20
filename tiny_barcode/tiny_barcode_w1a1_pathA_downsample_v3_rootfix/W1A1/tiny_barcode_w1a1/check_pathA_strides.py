#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Print and sanity-check original vs Path-A conv strides and feature shapes."""
from __future__ import annotations

import sys
from pathlib import Path

import torch

PROJECT_ROOT = Path(__file__).resolve().parents[2]
EXTERNAL_ROOT = PROJECT_ROOT.parent
for _p in (PROJECT_ROOT, EXTERNAL_ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))


def _internal_path(rel: str) -> str:
    return str((PROJECT_ROOT / rel).resolve())


def _external_path(rel: str) -> str:
    """Prefer sibling resources under the tinybarcode root, fallback to package-local."""
    parent_candidate = EXTERNAL_ROOT / rel
    package_candidate = PROJECT_ROOT / rel
    if parent_candidate.exists():
        return str(parent_candidate.resolve())
    return str(package_candidate.resolve())

from W1A1.models.tiny_barcode_w1a1 import create_tiny_barcode_w1a1, describe_patha_strides


def _add_shape_hook(model, name: str, rows: list[tuple[str, tuple[int, ...]]]):
    module = model
    for part in name.split("."):
        module = module[int(part)] if part.isdigit() else getattr(module, part)

    def hook(_module, _inputs, output):
        if torch.is_tensor(output):
            rows.append((name, tuple(output.shape)))
        elif isinstance(output, (list, tuple)) and output and torch.is_tensor(output[0]):
            rows.append((name, tuple(output[0].shape)))
        else:
            rows.append((name, ()))
    return module.register_forward_hook(hook)


def inspect_model(stage1_early_downsample: bool):
    model = create_tiny_barcode_w1a1(stage1_early_downsample=stage1_early_downsample)
    model.eval()
    rows: list[tuple[str, tuple[int, ...]]] = []
    hooks = []
    for name in ("stem", "stage1.0", "stage1.1", "stage2.0", "stage2.1", "stage2.2", "stage3.0", "stage3.1"):
        try:
            hooks.append(_add_shape_hook(model, name, rows))
        except Exception:
            pass
    with torch.no_grad():
        _ = model(torch.zeros(1, 1, 128, 128))
    for h in hooks:
        h.remove()
    print("=" * 78)
    print(f"stage1_early_downsample = {stage1_early_downsample}")
    print(f"strides = {describe_patha_strides(model)}")
    for name, shape in rows:
        print(f"{name:<10s} -> {shape}")


if __name__ == "__main__":
    inspect_model(False)
    inspect_model(True)
