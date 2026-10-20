#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
W1A4 model factory wrapper for tiny_barcode BNN.

Important:
    W1A4 should reuse the same underlying mixed INT8 + W1A(X) model implementation
    as W1A8. The only intended change is activation_bits=4.

This avoids state_dict/key mismatches and keeps the FPGA-friendly structure unchanged:
    - stem / stage1 / downsample / head remain INT8-friendly
    - default binary layers remain stage2.1, stage2.2, stage3.1
"""
from __future__ import annotations

from importlib import import_module
from typing import Any


DEFAULT_W1A4_KWARGS: dict[str, Any] = {
    "variant": "tiny",
    "in_chans": 1,
    "num_classes": 2,
    "activation": "hardtanh",
    "dropout": 0.15,
    "pool_size": 2,
    "extra_blocks": 0,
    "head_type": "multiscale_gap_spatial2",
    "head_bn": True,
    "use_residual": False,
    "binary_target_layers": "default",
    "activation_bits": 4,
    "quantize_input": True,
    "quantize_output": False,
    "binary_weight_scale": True,
}


def _resolve_base_factory():
    base = import_module("BNN.models.tiny_barcode_bnn_qat")
    # Prefer factory functions if the previous package defines them.
    for name in (
        "tiny_barcode_bnn_mixed_int8_w1aX",
        "tiny_barcode_bnn_qat",
        "build_tiny_barcode_bnn_qat",
        "build_model",
        "create_model",
    ):
        obj = getattr(base, name, None)
        if callable(obj):
            return obj
    # Fall back to a class constructor if present.
    for name in (
        "TinyBarcodeBNNMixedInt8W1AX",
        "TinyBarcodeBNNQAT",
        "TinyBarcodeBNN",
        "TinyBarcode",
    ):
        obj = getattr(base, name, None)
        if callable(obj):
            return obj
    raise ImportError(
        "Cannot find a known model factory/class in BNN.models.tiny_barcode_bnn_qat. "
        "Keep using train_bnn_w1a4.py if your existing train_bnn_qat.py already builds the model internally."
    )


def tiny_barcode_bnn_w1a4(**kwargs):
    cfg = dict(DEFAULT_W1A4_KWARGS)
    cfg.update(kwargs)
    cfg["activation_bits"] = 4
    return _resolve_base_factory()(**cfg)


def create_model(**kwargs):
    return tiny_barcode_bnn_w1a4(**kwargs)


def build_model(**kwargs):
    return tiny_barcode_bnn_w1a4(**kwargs)


__all__ = [
    "DEFAULT_W1A4_KWARGS",
    "tiny_barcode_bnn_w1a4",
    "create_model",
    "build_model",
]
