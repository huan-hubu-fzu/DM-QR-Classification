#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
W1A1 model factory wrapper for tiny_barcode.

This wrapper intentionally reuses the existing mixed INT8 + W1A(X) implementation
in BNN.models.tiny_barcode_bnn_qat.  The only hard rule here is:
    - activation_bits = 1 for every binary target layer.

Presets:
    mid_only      : stage2.1, stage2.2, stage3.1 are W1A1
    stage23_full  : stage2.0, stage2.1, stage2.2, stage3.0, stage3.1 are W1A1

The deployment idea is still FPGA-friendly:
    - stem / stage1 / head remain INT8-friendly by default
    - selected stage2/stage3 blocks use binary weight + binary activation
"""
from __future__ import annotations

from importlib import import_module
from typing import Any

W1A1_LAYER_PRESETS: dict[str, str] = {
    "mid_only": "stage2.1,stage2.2,stage3.1",
    "stage23_full": "stage2.0,stage2.1,stage2.2,stage3.0,stage3.1",
}

DEFAULT_W1A1_KWARGS: dict[str, Any] = {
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
    "binary_target_layers": W1A1_LAYER_PRESETS["mid_only"],
    "activation_bits": 1,
    "quantize_input": True,
    "quantize_output": False,
    "binary_weight_scale": True,
    # Path-A experiment switch:
    #   False = keep original topology
    #   True  = stem s2 -> stage1.0 s2 -> stage1.1 s1 -> stage2.0 s1
    # The weight tensor shapes stay unchanged, so old checkpoints can be used as
    # initialization and only BN/observer/statistics need to adapt during QAT.
    "stage1_early_downsample": False,
}


def _get_child(module, key: str):
    """Return a nested child module by attribute name or Sequential index."""
    if key.isdigit() and hasattr(module, "__getitem__"):
        return module[int(key)]
    if hasattr(module, key):
        return getattr(module, key)
    # Fallback for modules registered with numeric/string keys.
    children = dict(module.named_children())
    if key in children:
        return children[key]
    raise AttributeError(f"Cannot resolve child {key!r} under {module.__class__.__name__}")


def get_module_by_path(model, module_path: str):
    cur = model
    for key in module_path.split("."):
        cur = _get_child(cur, key)
    return cur


def _set_conv2d_stride(model, module_path: str, stride: int) -> tuple[tuple[int, int], tuple[int, int]]:
    conv = get_module_by_path(model, module_path)
    if not hasattr(conv, "stride"):
        raise TypeError(f"{module_path} is not a Conv-like module with .stride; got {type(conv)}")
    old_stride = tuple(int(x) for x in conv.stride)
    new_stride = (int(stride), int(stride))
    conv.stride = new_stride
    return old_stride, new_stride


def apply_stage1_early_downsample(model, *, enabled: bool = True, verbose: bool = False):
    """Apply the FPGA-friendly Path-A topology change in-place.

    Original topology:
        stem stride2 -> stage1.0 stride1 -> stage1.1 stride1 -> stage2.0 stride2

    Path-A topology:
        stem stride2 -> stage1.0 stride2 -> stage1.1 stride1 -> stage2.0 stride1

    This keeps all convolution weight shapes exactly the same. It only changes
    two Conv2d stride attributes, so existing checkpoints can be used as
    initialization. The first training phase should keep BN/observers unfrozen
    long enough to recalibrate the changed activation distributions.
    """
    if not enabled:
        return model

    changes = []
    changes.append(("stage1.0.conv_bn.conv",) + _set_conv2d_stride(model, "stage1.0.conv_bn.conv", 2))
    changes.append(("stage2.0.conv_bn.conv",) + _set_conv2d_stride(model, "stage2.0.conv_bn.conv", 1))

    setattr(model, "stage1_early_downsample", True)
    cfg = getattr(model, "model_config", None)
    if isinstance(cfg, dict):
        cfg["stage1_early_downsample"] = True
        cfg["downsample_policy"] = "pathA_stage1_0_s2_stage2_0_s1"

    if verbose:
        print("Applied Path-A early downsample:")
        for path, old_stride, new_stride in changes:
            print(f"  {path}: stride {old_stride} -> {new_stride}")
    return model


def describe_patha_strides(model) -> dict[str, tuple[int, int]]:
    """Small helper for logging/check scripts."""
    out = {}
    for path in ("stem.conv_bn.conv", "stage1.0.conv_bn.conv", "stage1.1.conv_bn.conv", "stage2.0.conv_bn.conv", "stage3.0.conv_bn.conv"):
        try:
            conv = get_module_by_path(model, path)
            out[path] = tuple(int(x) for x in getattr(conv, "stride"))
        except Exception:
            pass
    return out


def _get_qat_module():
    return import_module("BNN.models.tiny_barcode_bnn_qat")


def _resolve_base_factory():
    base = _get_qat_module()
    for name in (
        "create_tiny_barcode_bnn_qat",
        "tiny_barcode_bnn_mixed_int8_w1aX",
        "tiny_barcode_bnn_qat",
        "build_tiny_barcode_bnn_qat",
        "build_model",
        "create_model",
    ):
        obj = getattr(base, name, None)
        if callable(obj):
            return obj
    for name in (
        "TinyBarcodeBNNMixedInt8W1AX",
        "TinyBarcodeBNNQAT",
        "TinyBarcodeBNN",
        "TinyBarcode",
    ):
        obj = getattr(base, name, None)
        if callable(obj):
            return obj
    available = ", ".join(k for k in sorted(vars(base)) if not k.startswith("_"))
    raise ImportError(
        "Cannot find a compatible model factory/class in BNN.models.tiny_barcode_bnn_qat. "
        f"Available public names: {available}"
    )


def resolve_binary_layers(preset: str | None = None, binary_target_layers: str | list[str] | tuple[str, ...] | None = None):
    if binary_target_layers not in (None, "", "default"):
        return binary_target_layers
    preset = preset or "mid_only"
    if preset not in W1A1_LAYER_PRESETS:
        raise ValueError(f"Unknown W1A1 preset: {preset}. Choose from {sorted(W1A1_LAYER_PRESETS)}")
    return W1A1_LAYER_PRESETS[preset]


def create_tiny_barcode_w1a1(*, preset: str = "mid_only", **kwargs):
    cfg = dict(DEFAULT_W1A1_KWARGS)
    cfg.update(kwargs)
    stage1_early_downsample = bool(cfg.pop("stage1_early_downsample", False))
    downsample_policy = str(cfg.pop("downsample_policy", ""))
    if downsample_policy == "pathA_stage1_0_s2_stage2_0_s1":
        stage1_early_downsample = True
    # Compatibility aliases in case older experiment configs use another name.
    stage1_early_downsample = bool(cfg.pop("early_downsample", stage1_early_downsample))
    stage1_early_downsample = bool(cfg.pop("patha_downsample", stage1_early_downsample))

    cfg["binary_target_layers"] = resolve_binary_layers(preset, cfg.get("binary_target_layers"))
    cfg["activation_bits"] = 1
    model = _resolve_base_factory()(**cfg)
    if stage1_early_downsample:
        model = apply_stage1_early_downsample(model, enabled=True, verbose=False)
    else:
        setattr(model, "stage1_early_downsample", False)
        model_config = getattr(model, "model_config", None)
        if isinstance(model_config, dict):
            model_config.setdefault("stage1_early_downsample", False)
            model_config.setdefault("downsample_policy", "original_stage1_s1_stage2_s2")
    return model


def tiny_barcode_w1a1(**kwargs):
    return create_tiny_barcode_w1a1(**kwargs)


def create_model(**kwargs):
    return create_tiny_barcode_w1a1(**kwargs)


def build_model(**kwargs):
    return create_tiny_barcode_w1a1(**kwargs)


def estimate_mixed_precision_size_mb(model) -> float:
    base = _get_qat_module()
    estimator = getattr(base, "estimate_mixed_precision_size_mb", None)
    if callable(estimator):
        try:
            return float(estimator(model))
        except Exception:
            pass

    # Logging fallback only. This does not affect training/export.
    import torch
    total_bits = 0
    for tensor in model.state_dict().values():
        if not torch.is_tensor(tensor):
            continue
        if tensor.dtype == torch.bool:
            bits = 1
        elif tensor.dtype in (torch.int8, torch.uint8):
            bits = 8
        elif tensor.dtype in (torch.float16, torch.bfloat16):
            bits = 16
        elif tensor.dtype in (torch.int32, torch.float32):
            bits = 32
        elif tensor.dtype in (torch.int64, torch.float64):
            bits = 64
        else:
            bits = 32
        total_bits += int(tensor.numel()) * bits
    return total_bits / 8.0 / 1024.0 / 1024.0


__all__ = [
    "W1A1_LAYER_PRESETS",
    "DEFAULT_W1A1_KWARGS",
    "resolve_binary_layers",
    "get_module_by_path",
    "apply_stage1_early_downsample",
    "describe_patha_strides",
    "create_tiny_barcode_w1a1",
    "tiny_barcode_w1a1",
    "create_model",
    "build_model",
    "estimate_mixed_precision_size_mb",
]
