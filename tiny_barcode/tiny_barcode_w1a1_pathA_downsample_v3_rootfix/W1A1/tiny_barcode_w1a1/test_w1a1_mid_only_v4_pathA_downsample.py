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

from W1A1.tiny_barcode_w1a1.test_w1a1 import main


EFFECTIVE_ARGS = [
    "--data-root", external("data"),
    "--checkpoint", internal("W1A1/checkpoints/w1a1_mid_only/w1a1_mid_only_v4_pathA_downsample/best_bnn_qat.pth"),
    "--result-root", internal("W1A1/results/w1a1_mid_only"),
    "--latest-run-name", "w1a1_mid_only_v4_pathA_downsample_test",
]


if __name__ == "__main__":
    print("Testing W1A1 mid_only_v4_pathA_downsample with effective args:")
    print(" ".join(EFFECTIVE_ARGS + sys.argv[1:]))
    sys.argv = [sys.argv[0]] + EFFECTIVE_ARGS + sys.argv[1:]
    main()
