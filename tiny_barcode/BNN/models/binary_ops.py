from __future__ import annotations

from typing import Optional, Tuple

import torch
import torch.nn as nn
import torch.nn.functional as F


class SignSTE(torch.autograd.Function):
    """Bipolar sign with a clipped straight-through estimator.

    Forward returns {-1, +1}; backward passes gradients only for inputs in [-1, 1].
    This is intentionally simple and FPGA-friendly: no floating-point-only operator is
    introduced into the deploy graph.
    """

    @staticmethod
    def forward(ctx, x: torch.Tensor) -> torch.Tensor:
        ctx.save_for_backward(x)
        return torch.where(x >= 0, torch.ones_like(x), -torch.ones_like(x))

    @staticmethod
    def backward(ctx, grad_output: torch.Tensor) -> torch.Tensor:
        (x,) = ctx.saved_tensors
        mask = (x.abs() <= 1).to(dtype=grad_output.dtype)
        return grad_output * mask


def sign_ste(x: torch.Tensor) -> torch.Tensor:
    return SignSTE.apply(x)


def round_ste(x: torch.Tensor) -> torch.Tensor:
    """Round in forward, identity gradient in backward."""
    return x + (torch.round(x) - x).detach()


def _quant_bounds(bit_width: int, signed: bool) -> Tuple[int, int]:
    bit_width = int(bit_width)
    if bit_width < 1:
        raise ValueError(f'bit_width must be >= 1, got {bit_width}')
    if signed:
        return -(2 ** (bit_width - 1)), 2 ** (bit_width - 1) - 1
    return 0, 2 ** bit_width - 1


class MovingAverageMinMaxObserver(nn.Module):
    """Small per-tensor observer for activation fake quantization."""

    def __init__(self, momentum: float = 0.95, eps: float = 1e-8) -> None:
        super().__init__()
        self.momentum = float(momentum)
        self.eps = float(eps)
        self.register_buffer('min_val', torch.tensor(float('inf')))
        self.register_buffer('max_val', torch.tensor(float('-inf')))
        self.register_buffer('initialized', torch.tensor(False, dtype=torch.bool))

    @torch.no_grad()
    def update(self, x: torch.Tensor) -> None:
        x_det = x.detach()
        cur_min = x_det.amin()
        cur_max = x_det.amax()
        if not bool(self.initialized.item()):
            self.min_val.copy_(cur_min)
            self.max_val.copy_(cur_max)
            self.initialized.fill_(True)
        else:
            self.min_val.mul_(self.momentum).add_(cur_min * (1.0 - self.momentum))
            self.max_val.mul_(self.momentum).add_(cur_max * (1.0 - self.momentum))

    def get_range(self, x_fallback: Optional[torch.Tensor] = None) -> Tuple[torch.Tensor, torch.Tensor]:
        if bool(self.initialized.item()):
            return self.min_val, self.max_val
        if x_fallback is None:
            zero = torch.tensor(0.0, device=self.min_val.device)
            one = torch.tensor(1.0, device=self.min_val.device)
            return zero, one
        return x_fallback.detach().amin(), x_fallback.detach().amax()


class ActivationFakeQuant(nn.Module):
    """Per-tensor activation fake quantization.

    For this project:
      - input image after normalization [-1, 1] should use signed=True, symmetric=True;
      - Hardtanh/ReLU outputs [0, 1] should use signed=False, symmetric=False.
    """

    def __init__(
        self,
        bit_width: int = 8,
        signed: bool = False,
        symmetric: bool = False,
        observer_momentum: float = 0.95,
        eps: float = 1e-8,
    ) -> None:
        super().__init__()
        self.bit_width = int(bit_width)
        self.signed = bool(signed)
        self.symmetric = bool(symmetric)
        self.eps = float(eps)
        self.observer = MovingAverageMinMaxObserver(momentum=observer_momentum, eps=eps)
        self.fake_quant_enabled = True
        self.observer_enabled = True
        self.register_buffer('scale', torch.tensor(1.0))
        self.register_buffer('zero_point', torch.tensor(0.0))

    def _calc_qparams(self, x: Optional[torch.Tensor] = None) -> Tuple[torch.Tensor, torch.Tensor]:
        qmin, qmax = _quant_bounds(self.bit_width, self.signed)
        min_val, max_val = self.observer.get_range(x)
        min_val = min_val.to(self.scale.device)
        max_val = max_val.to(self.scale.device)

        if self.symmetric:
            max_abs = torch.maximum(min_val.abs(), max_val.abs()).clamp_min(self.eps)
            denom = float(max(abs(qmin), abs(qmax)))
            scale = max_abs / denom
            zero_point = torch.zeros_like(scale)
        else:
            # Keep the range sane for ReLU/Hardtanh outputs, but still allow a tiny negative tail
            # if BN/fake-quant interaction produces it during early training.
            if not self.signed:
                min_val = torch.minimum(min_val, torch.zeros_like(min_val))
                max_val = torch.maximum(max_val, torch.ones_like(max_val) * self.eps)
            scale = ((max_val - min_val).clamp_min(self.eps)) / float(qmax - qmin)
            zero_point = torch.round(torch.tensor(float(qmin), device=scale.device) - min_val / scale)
            zero_point = zero_point.clamp(qmin, qmax)
        return scale, zero_point

    @torch.no_grad()
    def update_qparams(self, x: Optional[torch.Tensor] = None) -> None:
        scale, zero_point = self._calc_qparams(x)
        self.scale.copy_(scale.detach())
        self.zero_point.copy_(zero_point.detach())

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        if self.observer_enabled:
            self.observer.update(x)
            self.update_qparams(x)
        elif self.scale.item() <= 0:
            self.update_qparams(x)

        if not self.fake_quant_enabled:
            return x

        qmin, qmax = _quant_bounds(self.bit_width, self.signed)
        scale = self.scale.clamp_min(self.eps)
        zero_point = self.zero_point
        q = round_ste(x / scale + zero_point).clamp(qmin, qmax)
        return (q - zero_point) * scale


class WeightFakeQuantPerChannel(nn.Module):
    """Per-output-channel symmetric fake quantization for Conv/Linear weights."""

    def __init__(self, bit_width: int = 8, eps: float = 1e-8, ch_axis: int = 0) -> None:
        super().__init__()
        self.bit_width = int(bit_width)
        self.eps = float(eps)
        self.ch_axis = int(ch_axis)
        self.fake_quant_enabled = True

    def forward(self, w: torch.Tensor) -> torch.Tensor:
        if not self.fake_quant_enabled:
            return w
        qmin, qmax = _quant_bounds(self.bit_width, signed=True)
        reduce_dims = tuple(i for i in range(w.dim()) if i != self.ch_axis)
        max_abs = w.detach().abs().amax(dim=reduce_dims, keepdim=True).clamp_min(self.eps)
        scale = max_abs / float(qmax)
        q = round_ste(w / scale).clamp(qmin, qmax)
        return q * scale


class BinaryWeight(nn.Module):
    """Bipolar binary weight with optional per-output-channel magnitude scale.

    During training the real-valued shadow weight remains as nn.Parameter. Forward uses
    sign(weight) and STE; alpha can later be folded into BN/requantization for FPGA.
    """

    def __init__(self, use_scale: bool = True, eps: float = 1e-8) -> None:
        super().__init__()
        self.use_scale = bool(use_scale)
        self.eps = float(eps)
        self.fake_quant_enabled = True

    def forward(self, w: torch.Tensor) -> torch.Tensor:
        if not self.fake_quant_enabled:
            return w
        wb = sign_ste(w)
        if self.use_scale:
            alpha = w.detach().abs().mean(dim=tuple(range(1, w.dim())), keepdim=True).clamp_min(self.eps)
            wb = wb * alpha
        return wb


class BinaryActivation(nn.Module):
    """RSign-like learnable-threshold binary activation.

    Output is bipolar {-1, +1}.  beta is per-channel and kept real-valued during training.
    For W1A8 it is not used; for A1 experiments it makes the binary threshold trainable.
    """

    def __init__(self, channels: int, init_threshold: float = 0.5) -> None:
        super().__init__()
        self.beta = nn.Parameter(torch.full((1, int(channels), 1, 1), float(init_threshold)))
        self.fake_quant_enabled = True

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        if not self.fake_quant_enabled:
            return x
        return sign_ste(x - self.beta)


class QuantIdentity(nn.Module):
    def __init__(self, bit_width: int = 8, signed: bool = False, symmetric: bool = False) -> None:
        super().__init__()
        self.fake_quant = ActivationFakeQuant(bit_width=bit_width, signed=signed, symmetric=symmetric)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.fake_quant(x)


class QuantConv2d(nn.Module):
    """Conv2d with INT weight fake quant; state_dict-compatible with nn.Conv2d.weight."""

    def __init__(self, in_channels: int, out_channels: int, kernel_size: int = 3, stride: int = 1, padding: int = 1, bias: bool = False, groups: int = 1) -> None:
        super().__init__()
        if isinstance(kernel_size, tuple):
            kh, kw = kernel_size
        else:
            kh = kw = int(kernel_size)
        self.in_channels = int(in_channels)
        self.out_channels = int(out_channels)
        self.kernel_size = (kh, kw)
        self.stride = stride if isinstance(stride, tuple) else (int(stride), int(stride))
        self.padding = padding if isinstance(padding, tuple) else (int(padding), int(padding))
        self.dilation = (1, 1)
        self.groups = int(groups)
        self.weight = nn.Parameter(torch.empty(out_channels, in_channels // groups, kh, kw))
        self.bias = nn.Parameter(torch.empty(out_channels)) if bias else None
        self.weight_fake_quant = WeightFakeQuantPerChannel(bit_width=8, ch_axis=0)
        nn.init.kaiming_normal_(self.weight, mode='fan_out', nonlinearity='relu')
        if self.bias is not None:
            nn.init.zeros_(self.bias)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        w = self.weight_fake_quant(self.weight)
        return F.conv2d(x, w, self.bias, self.stride, self.padding, self.dilation, self.groups)


class BinaryConv2d(nn.Module):
    """Conv2d with bipolar W1 weight; state_dict-compatible with nn.Conv2d.weight."""

    def __init__(self, in_channels: int, out_channels: int, kernel_size: int = 3, stride: int = 1, padding: int = 1, bias: bool = False, groups: int = 1, use_scale: bool = True) -> None:
        super().__init__()
        if isinstance(kernel_size, tuple):
            kh, kw = kernel_size
        else:
            kh = kw = int(kernel_size)
        self.in_channels = int(in_channels)
        self.out_channels = int(out_channels)
        self.kernel_size = (kh, kw)
        self.stride = stride if isinstance(stride, tuple) else (int(stride), int(stride))
        self.padding = padding if isinstance(padding, tuple) else (int(padding), int(padding))
        self.dilation = (1, 1)
        self.groups = int(groups)
        self.weight = nn.Parameter(torch.empty(out_channels, in_channels // groups, kh, kw))
        self.bias = nn.Parameter(torch.empty(out_channels)) if bias else None
        self.binary_weight = BinaryWeight(use_scale=use_scale)
        nn.init.kaiming_normal_(self.weight, mode='fan_out', nonlinearity='relu')
        if self.bias is not None:
            nn.init.zeros_(self.bias)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        w = self.binary_weight(self.weight)
        return F.conv2d(x, w, self.bias, self.stride, self.padding, self.dilation, self.groups)


class QuantLinear(nn.Module):
    """Linear with INT8 per-output-channel weight fake quant."""

    def __init__(self, in_features: int, out_features: int, bias: bool = True) -> None:
        super().__init__()
        self.in_features = int(in_features)
        self.out_features = int(out_features)
        self.weight = nn.Parameter(torch.empty(out_features, in_features))
        self.bias = nn.Parameter(torch.empty(out_features)) if bias else None
        self.weight_fake_quant = WeightFakeQuantPerChannel(bit_width=8, ch_axis=0)
        nn.init.normal_(self.weight, mean=0.0, std=0.01)
        if self.bias is not None:
            nn.init.zeros_(self.bias)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        w = self.weight_fake_quant(self.weight)
        return F.linear(x, w, self.bias)


def set_fake_quant_enabled(module: nn.Module, enabled: bool = True) -> None:
    for m in module.modules():
        if hasattr(m, 'fake_quant_enabled'):
            m.fake_quant_enabled = bool(enabled)


def set_observer_enabled(module: nn.Module, enabled: bool = True) -> None:
    for m in module.modules():
        if hasattr(m, 'observer_enabled'):
            m.observer_enabled = bool(enabled)


def update_all_qparams(module: nn.Module) -> None:
    for m in module.modules():
        if isinstance(m, ActivationFakeQuant):
            m.update_qparams()
