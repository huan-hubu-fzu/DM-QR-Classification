from __future__ import annotations

import torch


def _safe_scale(scale: torch.Tensor, eps: float = 1e-8) -> torch.Tensor:
    return torch.clamp(scale, min=eps)


def fake_quantize_per_tensor(
    x: torch.Tensor,
    scale: torch.Tensor,
    zero_point: torch.Tensor,
    qmin: int,
    qmax: int,
) -> torch.Tensor:
    """STE fake quantization for one tensor-wide scale.

    Forward path behaves like quantize -> clamp -> dequantize.  Backward path uses
    the straight-through estimator by returning x + (x_dequant - x).detach().
    """

    scale = _safe_scale(scale).to(device=x.device, dtype=x.dtype)
    zero_point = zero_point.to(device=x.device, dtype=x.dtype)
    q = torch.round(x / scale + zero_point)
    q = torch.clamp(q, qmin, qmax)
    dq = (q - zero_point) * scale
    return x + (dq - x).detach()


def fake_quantize_per_channel(
    x: torch.Tensor,
    scale: torch.Tensor,
    zero_point: torch.Tensor,
    qmin: int,
    qmax: int,
    ch_axis: int = 0,
) -> torch.Tensor:
    """STE fake quantization for per-channel weight quantization.

    This is used for Conv/Linear weights.  For Conv2d weights the channel axis is
    the output channel axis 0.  For Linear weights it is also axis 0.
    """

    if ch_axis < 0:
        ch_axis = x.dim() + ch_axis
    shape = [1] * x.dim()
    shape[ch_axis] = -1
    scale = _safe_scale(scale).to(device=x.device, dtype=x.dtype).view(shape)
    zero_point = zero_point.to(device=x.device, dtype=x.dtype).view(shape)
    q = torch.round(x / scale + zero_point)
    q = torch.clamp(q, qmin, qmax)
    dq = (q - zero_point) * scale
    return x + (dq - x).detach()


def choose_qrange(bits: int = 8, signed: bool = True, symmetric: bool = False) -> tuple[int, int]:
    if bits <= 0:
        raise ValueError(f"bits must be positive, got {bits}")
    if signed:
        if symmetric:
            # Use -127..127 for symmetric signed int8 weights to avoid an asymmetric negative endpoint.
            bound = (1 << (bits - 1)) - 1
            return -bound, bound
        return -(1 << (bits - 1)), (1 << (bits - 1)) - 1
    return 0, (1 << bits) - 1


def calc_symmetric_qparams(max_abs: torch.Tensor, qmax: int, eps: float = 1e-8) -> tuple[torch.Tensor, torch.Tensor]:
    max_abs = torch.clamp(max_abs, min=eps)
    scale = max_abs / float(qmax)
    zero_point = torch.zeros_like(scale)
    return scale, zero_point


def calc_affine_qparams(
    min_val: torch.Tensor,
    max_val: torch.Tensor,
    qmin: int,
    qmax: int,
    eps: float = 1e-8,
) -> tuple[torch.Tensor, torch.Tensor]:
    min_val = torch.minimum(min_val, torch.zeros_like(min_val))
    max_val = torch.maximum(max_val, torch.zeros_like(max_val))
    scale = torch.clamp((max_val - min_val) / float(qmax - qmin), min=eps)
    zero_point = torch.round(torch.tensor(float(qmin), device=scale.device, dtype=scale.dtype) - min_val / scale)
    zero_point = torch.clamp(zero_point, qmin, qmax)
    return scale, zero_point
