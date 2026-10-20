from __future__ import annotations

import torch
import torch.nn as nn

from .fake_quant import calc_affine_qparams, calc_symmetric_qparams, choose_qrange


class MinMaxObserver(nn.Module):
    """Tensor-wide min/max observer for activation fake quantization."""

    def __init__(
        self,
        bits: int = 8,
        signed: bool = False,
        symmetric: bool = False,
        eps: float = 1e-8,
    ) -> None:
        super().__init__()
        self.bits = int(bits)
        self.signed = bool(signed)
        self.symmetric = bool(symmetric)
        self.eps = float(eps)
        qmin, qmax = choose_qrange(bits=bits, signed=signed, symmetric=symmetric)
        self.qmin = int(qmin)
        self.qmax = int(qmax)
        self.register_buffer("min_val", torch.tensor(float("inf")))
        self.register_buffer("max_val", torch.tensor(float("-inf")))

    @torch.no_grad()
    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x_detached = x.detach()
        cur_min = torch.amin(x_detached)
        cur_max = torch.amax(x_detached)
        self.min_val.copy_(torch.minimum(self.min_val.to(cur_min.device), cur_min).to(self.min_val.device))
        self.max_val.copy_(torch.maximum(self.max_val.to(cur_max.device), cur_max).to(self.max_val.device))
        return x

    def reset(self) -> None:
        self.min_val.fill_(float("inf"))
        self.max_val.fill_(float("-inf"))

    def calculate_qparams(self) -> tuple[torch.Tensor, torch.Tensor]:
        if torch.isinf(self.min_val) or torch.isinf(self.max_val):
            # Safe default before calibration.
            min_val = torch.tensor(-1.0 if self.signed else 0.0, device=self.min_val.device)
            max_val = torch.tensor(1.0, device=self.max_val.device)
        else:
            min_val = self.min_val
            max_val = self.max_val
        if self.symmetric:
            max_abs = torch.maximum(min_val.abs(), max_val.abs())
            return calc_symmetric_qparams(max_abs, qmax=self.qmax, eps=self.eps)
        return calc_affine_qparams(min_val, max_val, qmin=self.qmin, qmax=self.qmax, eps=self.eps)


class MovingAverageMinMaxObserver(MinMaxObserver):
    """EMA min/max observer, more stable for QAT than raw global min/max."""

    def __init__(
        self,
        bits: int = 8,
        signed: bool = False,
        symmetric: bool = False,
        averaging_constant: float = 0.01,
        eps: float = 1e-8,
    ) -> None:
        super().__init__(bits=bits, signed=signed, symmetric=symmetric, eps=eps)
        self.averaging_constant = float(averaging_constant)
        self.register_buffer("initialized", torch.tensor(False, dtype=torch.bool))

    @torch.no_grad()
    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x_detached = x.detach()
        cur_min = torch.amin(x_detached)
        cur_max = torch.amax(x_detached)
        if not bool(self.initialized.item()):
            self.min_val.copy_(cur_min.to(self.min_val.device))
            self.max_val.copy_(cur_max.to(self.max_val.device))
            self.initialized.fill_(True)
        else:
            c = self.averaging_constant
            new_min = self.min_val.to(cur_min.device) + c * (cur_min - self.min_val.to(cur_min.device))
            new_max = self.max_val.to(cur_max.device) + c * (cur_max - self.max_val.to(cur_max.device))
            self.min_val.copy_(new_min.to(self.min_val.device))
            self.max_val.copy_(new_max.to(self.max_val.device))
        return x

    def reset(self) -> None:
        super().reset()
        self.initialized.fill_(False)
