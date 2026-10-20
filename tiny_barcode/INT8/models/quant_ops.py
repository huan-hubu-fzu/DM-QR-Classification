from __future__ import annotations

from typing import Iterable

import torch
import torch.nn as nn
import torch.nn.functional as F

from INT8.quantization.fake_quant import (
    calc_symmetric_qparams,
    choose_qrange,
    fake_quantize_per_channel,
    fake_quantize_per_tensor,
)
from INT8.quantization.observers import MinMaxObserver, MovingAverageMinMaxObserver


class ActFakeQuantize(nn.Module):
    """Activation fake quantizer.

    qscheme:
        - "s8sym": signed int8 symmetric. Good for normalized input [-1, 1].
        - "u8": unsigned 8-bit affine. Good for hardtanh/relu outputs [0, 1] or [0, +].
        - "s8": signed int8 affine. Good for logits/features that may be negative.
    """

    def __init__(
        self,
        qscheme: str = "u8",
        observer: str = "ema",
        bits: int = 8,
        averaging_constant: float = 0.01,
    ) -> None:
        super().__init__()
        qscheme = qscheme.lower()
        if qscheme == "s8sym":
            signed, symmetric = True, True
        elif qscheme == "s8":
            signed, symmetric = True, False
        elif qscheme == "u8":
            signed, symmetric = False, False
        else:
            raise ValueError(f"Unsupported qscheme: {qscheme}")
        self.qscheme = qscheme
        self.bits = int(bits)
        self.signed = signed
        self.symmetric = symmetric
        obs_cls = MovingAverageMinMaxObserver if observer == "ema" else MinMaxObserver
        if obs_cls is MovingAverageMinMaxObserver:
            self.observer = obs_cls(bits=bits, signed=signed, symmetric=symmetric, averaging_constant=averaging_constant)
        else:
            self.observer = obs_cls(bits=bits, signed=signed, symmetric=symmetric)
        self.qmin, self.qmax = self.observer.qmin, self.observer.qmax
        self.register_buffer("fake_quant_enabled", torch.tensor(True, dtype=torch.bool))
        self.register_buffer("observer_enabled", torch.tensor(True, dtype=torch.bool))
        self.register_buffer("scale", torch.tensor(1.0))
        self.register_buffer("zero_point", torch.tensor(0.0))

    def enable_fake_quant(self, enabled: bool = True) -> None:
        self.fake_quant_enabled.fill_(bool(enabled))

    def enable_observer(self, enabled: bool = True) -> None:
        self.observer_enabled.fill_(bool(enabled))

    def calculate_qparams(self) -> tuple[torch.Tensor, torch.Tensor]:
        return self.observer.calculate_qparams()

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        if bool(self.observer_enabled.item()):
            self.observer(x)
            scale, zero_point = self.calculate_qparams()
            self.scale.copy_(scale.detach().to(self.scale.device).reshape(()))
            self.zero_point.copy_(zero_point.detach().to(self.zero_point.device).reshape(()))
        if not bool(self.fake_quant_enabled.item()):
            return x
        return fake_quantize_per_tensor(x, self.scale, self.zero_point, self.qmin, self.qmax)


class WeightFakeQuantizePerChannel(nn.Module):
    """Per-output-channel symmetric signed-int8 fake quantizer for weights."""

    def __init__(self, bits: int = 8, ch_axis: int = 0) -> None:
        super().__init__()
        self.bits = int(bits)
        self.ch_axis = int(ch_axis)
        self.qmin, self.qmax = choose_qrange(bits=bits, signed=True, symmetric=True)
        self.register_buffer("fake_quant_enabled", torch.tensor(True, dtype=torch.bool))

    def enable_fake_quant(self, enabled: bool = True) -> None:
        self.fake_quant_enabled.fill_(bool(enabled))

    def _reduce_dims(self, x: torch.Tensor) -> tuple[int, ...]:
        ch_axis = self.ch_axis if self.ch_axis >= 0 else x.dim() + self.ch_axis
        return tuple(dim for dim in range(x.dim()) if dim != ch_axis)

    def calculate_qparams(self, w: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        reduce_dims = self._reduce_dims(w)
        max_abs = torch.amax(w.detach().abs(), dim=reduce_dims)
        return calc_symmetric_qparams(max_abs, qmax=self.qmax)

    def forward(self, w: torch.Tensor) -> torch.Tensor:
        if not bool(self.fake_quant_enabled.item()):
            return w
        scale, zero_point = self.calculate_qparams(w)
        return fake_quantize_per_channel(w, scale, zero_point, self.qmin, self.qmax, ch_axis=self.ch_axis)


class QuantConv2d(nn.Conv2d):
    """Conv2d with per-output-channel INT8 weight fake quantization."""

    def __init__(self, *args, weight_bits: int = 8, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.weight_fake_quant = WeightFakeQuantizePerChannel(bits=weight_bits, ch_axis=0)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        qweight = self.weight_fake_quant(self.weight)
        return F.conv2d(x, qweight, self.bias, self.stride, self.padding, self.dilation, self.groups)


class QuantLinear(nn.Linear):
    """Linear with per-output-channel INT8 weight fake quantization."""

    def __init__(self, *args, weight_bits: int = 8, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.weight_fake_quant = WeightFakeQuantizePerChannel(bits=weight_bits, ch_axis=0)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        qweight = self.weight_fake_quant(self.weight)
        return F.linear(x, qweight, self.bias)


def iter_activation_fake_quant_modules(module: nn.Module) -> Iterable[ActFakeQuantize]:
    for m in module.modules():
        if isinstance(m, ActFakeQuantize):
            yield m


def iter_weight_fake_quant_modules(module: nn.Module) -> Iterable[WeightFakeQuantizePerChannel]:
    for m in module.modules():
        if isinstance(m, WeightFakeQuantizePerChannel):
            yield m


def enable_fake_quant(module: nn.Module, enabled: bool = True) -> None:
    for m in iter_activation_fake_quant_modules(module):
        m.enable_fake_quant(enabled)
    for m in iter_weight_fake_quant_modules(module):
        m.enable_fake_quant(enabled)


def enable_observer(module: nn.Module, enabled: bool = True) -> None:
    for m in iter_activation_fake_quant_modules(module):
        m.enable_observer(enabled)


def reset_observers(module: nn.Module) -> None:
    for m in iter_activation_fake_quant_modules(module):
        if hasattr(m.observer, "reset"):
            m.observer.reset()


def freeze_bn(module: nn.Module) -> None:
    """Put all BN layers into eval mode while leaving other modules trainable."""

    for m in module.modules():
        if isinstance(m, (nn.BatchNorm1d, nn.BatchNorm2d)):
            m.eval()


def unfreeze_bn(module: nn.Module) -> None:
    for m in module.modules():
        if isinstance(m, (nn.BatchNorm1d, nn.BatchNorm2d)):
            m.train()
