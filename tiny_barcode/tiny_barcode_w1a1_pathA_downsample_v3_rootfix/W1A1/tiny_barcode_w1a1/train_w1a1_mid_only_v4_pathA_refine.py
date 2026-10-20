#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
EXTERNAL_ROOT = PROJECT_ROOT.parent
for _p in (PROJECT_ROOT, EXTERNAL_ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))


def internal(rel: str) -> str:
    return str((PROJECT_ROOT / rel).resolve())


def external(rel: str) -> str:
    parent_candidate = EXTERNAL_ROOT / rel
    package_candidate = PROJECT_ROOT / rel
    if parent_candidate.exists():
        return str(parent_candidate.resolve())
    return str(package_candidate.resolve())

os.chdir(PROJECT_ROOT)

from W1A1.tiny_barcode_w1a1.train_w1a1 import main


EFFECTIVE_ARGS = [
    "--fp32-teacher-checkpoint", external("FP32/checkpoints/fp32_teacher/fp32_teacher/best_fp32_teacher.pth"),
    "--data-root", external("data"),
    "--preset", "mid_only",
    "--binary-target-layers", "stage2.1,stage2.2,stage3.1",
    "--activation-bits", "1",
    "--stage1-early-downsample",
    "--ckpt-root", internal("W1A1/checkpoints/w1a1_mid_only"),
    "--exp-root", internal("W1A1/experiments/w1a1_mid_only"),
    "--latest-run-name", "w1a1_mid_only_v4_pathA_refine",
    "--init-checkpoint", internal("W1A1/checkpoints/w1a1_mid_only/w1a1_mid_only_v4_pathA_downsample/best_bnn_qat.pth"),
    "--fallback-init-checkpoint", external("BNN/checkpoints/bnn_w1a2/bnn_w1a2/best_bnn_qat.pth"),
    "--epochs", "80",
    "--lr", "2e-6",
    "--weight-decay", "1e-5",
    "--label-smoothing", "0.02",
    "--kd-alpha", "0.25",
    "--kd-temperature", "2.0",
    "--capture-aug-strength", "0.55",
    "--freeze-bn-after", "5",
    "--freeze-observer-after", "10",
    "--grad-clip", "1.0",
]


if __name__ == "__main__":
    print("Running W1A1 mid_only_v4_pathA_downsample with effective args:")
    print(" ".join(EFFECTIVE_ARGS + sys.argv[1:]))
    sys.argv = [sys.argv[0]] + EFFECTIVE_ARGS + sys.argv[1:]
    main()
