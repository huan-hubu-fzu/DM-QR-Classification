#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Launcher: test W1A1 mid-only v3 refine checkpoint."""
from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from W1A1.tiny_barcode_w1a1.test_w1a1 import main


EFFECTIVE_ARGS = [
    "--checkpoint", "W1A1/checkpoints/w1a1_mid_only/w1a1_mid_only_v3_refine/best_bnn_qat.pth",
    "--result-root", "W1A1/results/w1a1_mid_only",
    "--latest-run-name", "w1a1_mid_only_v3_refine_test",
]


if __name__ == "__main__":
    print("Testing W1A1 mid_only_v3_refine with effective args:")
    print(" ".join(EFFECTIVE_ARGS + sys.argv[1:]))
    sys.argv = [sys.argv[0]] + EFFECTIVE_ARGS + sys.argv[1:]
    main()
