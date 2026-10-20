#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Launcher: W1A1 mid-only v2.

Binary layers:
    stage2.1, stage2.2, stage3.1
INT8-friendly layers kept:
    stem, stage1.*, stage2.0, stage3.0, head

Fix note:
    capture_aug_strength must not be too small for the current
    apply_real_capture_batch_augment implementation. 0.40 can make the
    random erasing upper bound smaller than its lower bound. 0.50 keeps the
    augmentation weaker than v1=0.65 while avoiding the invalid uniform range.
"""
from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from W1A1.tiny_barcode_w1a1.train_w1a1 import main


EFFECTIVE_ARGS = [
    "--preset", "mid_only",
    "--binary-target-layers", "stage2.1,stage2.2,stage3.1",
    "--activation-bits", "1",
    "--ckpt-root", "W1A1/checkpoints/w1a1_mid_only",
    "--exp-root", "W1A1/experiments/w1a1_mid_only",
    "--latest-run-name", "w1a1_mid_only_v2",
    "--init-checkpoint", "BNN/checkpoints/bnn_w1a2/bnn_w1a2/best_bnn_qat.pth",
    "--epochs", "100",
    "--lr", "1e-6",
    "--weight-decay", "1e-5",
    "--label-smoothing", "0.0",
    "--kd-alpha", "0.25",
    "--kd-temperature", "2.0",
    "--capture-aug-strength", "0.50",
    "--freeze-bn-after", "15",
    "--freeze-observer-after", "20",
]


if __name__ == "__main__":
    print("Running W1A1 mid_only_v2 with effective args:")
    print(" ".join(EFFECTIVE_ARGS + sys.argv[1:]))
    sys.argv = [sys.argv[0]] + EFFECTIVE_ARGS + sys.argv[1:]
    main()
