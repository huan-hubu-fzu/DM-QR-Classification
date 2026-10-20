from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

import torch
import torch.nn as nn


VARIANT_TO_WIDTH = {'tiny': 32, 'small': 48}
WIDTH_TO_VARIANT = {32: 'tiny', 48: 'small'}


def extract_state_dict(ckpt: Any) -> Dict[str, torch.Tensor]:
    if isinstance(ckpt, dict):
        for key in ('model_state_dict', 'state_dict', 'model'):
            value = ckpt.get(key)
            if isinstance(value, dict):
                return value
    return ckpt


def checkpoint_brief(ckpt: Any) -> Dict[str, Any]:
    if not isinstance(ckpt, dict):
        return {}
    return {
        'epoch': ckpt.get('epoch'),
        'run_name': ckpt.get('run_name'),
        'saved_val_loss': ckpt.get('val_loss'),
        'saved_val_metrics': ckpt.get('val_metrics'),
        'saved_train_loss': ckpt.get('train_loss'),
        'saved_train_metrics': ckpt.get('train_metrics'),
    }


def model_kwargs_from_checkpoint(
    ckpt: Dict[str, Any],
    defaults: Dict[str, Any] | None = None,
    ignore_ckpt_config: bool = False,
    quantize_input: bool = True,
    quantize_output: bool = False,
) -> Dict[str, Any]:
    defaults = defaults or {}
    train_args = ckpt.get('args', {}) if isinstance(ckpt, dict) else {}
    model_config = ckpt.get('model_config', {}) if isinstance(ckpt, dict) else {}
    model_info = ckpt.get('model_info', {}) if isinstance(ckpt, dict) else {}
    if not model_config and isinstance(model_info, dict):
        model_config = model_info.get('model_config', {}) or {}

    if ignore_ckpt_config:
        train_args = {}
        model_config = {}

    width = model_config.get('width')
    variant = train_args.get('variant', defaults.get('variant', 'tiny'))
    if width is not None and int(width) in WIDTH_TO_VARIANT:
        variant = WIDTH_TO_VARIANT[int(width)]

    return {
        'variant': variant,
        'in_chans': int(model_config.get('in_chans', train_args.get('in_chans', defaults.get('in_chans', 1)))),
        'num_classes': int(model_config.get('num_classes', train_args.get('num_classes', defaults.get('num_classes', 2)))),
        'activation': model_config.get('activation', train_args.get('activation', defaults.get('activation', 'hardtanh'))),
        'dropout': float(model_config.get('dropout', train_args.get('dropout', defaults.get('dropout', 0.15)))),
        'pool_size': int(model_config.get('pool_size', train_args.get('pool_size', defaults.get('pool_size', 2)))),
        'extra_blocks': int(model_config.get('extra_blocks', train_args.get('extra_blocks', defaults.get('extra_blocks', 0)))),
        'head_type': model_config.get('head_type', train_args.get('head_type', defaults.get('head_type', 'multiscale_gap_spatial2'))),
        'head_bn': bool(model_config.get('head_bn', train_args.get('head_bn', defaults.get('head_bn', True)))),
        'use_residual': bool(model_config.get('use_residual', train_args.get('use_residual', defaults.get('use_residual', False)))),
        'quantize_input': bool(quantize_input),
        'quantize_output': bool(quantize_output),
    }


def preprocess_kwargs_from_checkpoint(
    ckpt: Dict[str, Any],
    defaults: Dict[str, Any] | None = None,
    input_norm: str = 'minus_one_one',
    ignore_ckpt_config: bool = False,
) -> Dict[str, Any]:
    defaults = defaults or {}
    train_args = ckpt.get('args', {}) if isinstance(ckpt, dict) else {}
    model_config = ckpt.get('model_config', {}) if isinstance(ckpt, dict) else {}
    model_info = ckpt.get('model_info', {}) if isinstance(ckpt, dict) else {}
    if not model_config and isinstance(model_info, dict):
        model_config = model_info.get('model_config', {}) or {}
    if ignore_ckpt_config:
        train_args = {}
        model_config = {}
    return {
        'img_size': int(train_args.get('img_size', defaults.get('img_size', 128))),
        'in_chans': int(model_config.get('in_chans', train_args.get('in_chans', defaults.get('in_chans', 1)))),
        'input_norm': input_norm,
    }


def load_state_dict_report(model: nn.Module, state_dict: Dict[str, torch.Tensor], strict: bool = False) -> tuple[list[str], list[str]]:
    result = model.load_state_dict(state_dict, strict=strict)
    missing = list(getattr(result, 'missing_keys', []))
    unexpected = list(getattr(result, 'unexpected_keys', []))
    return missing, unexpected


def load_fp32_checkpoint_into_qat(model: nn.Module, checkpoint_path: str | Path, map_location='cpu') -> tuple[list[str], list[str], Dict[str, Any]]:
    ckpt = torch.load(checkpoint_path, map_location=map_location)
    state_dict = extract_state_dict(ckpt)
    missing, unexpected = load_state_dict_report(model, state_dict, strict=False)
    return missing, unexpected, ckpt


def count_parameters(model: nn.Module) -> int:
    return sum(p.numel() for p in model.parameters() if p.requires_grad)


def estimate_int8_parameter_size_mb(model: nn.Module) -> float:
    """Rough deploy-size estimate: Conv/Linear weights as int8, biases/scales ignored.

    The QAT checkpoint itself is larger because it intentionally stores FP32 shadow
    weights and observer buffers for continued fine-tuning.
    """

    n = 0
    for m in model.modules():
        if isinstance(m, (nn.Conv2d, nn.Linear)):
            n += m.weight.numel()
            if m.bias is not None:
                n += 4 * m.bias.numel()  # bias will normally be int32 in deployment
    return n / 1024.0 / 1024.0
