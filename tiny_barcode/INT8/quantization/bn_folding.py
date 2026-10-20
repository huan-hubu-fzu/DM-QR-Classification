from __future__ import annotations

import torch
import torch.nn as nn


@torch.no_grad()
def fold_conv_bn(conv: nn.Conv2d, bn: nn.BatchNorm2d) -> tuple[torch.Tensor, torch.Tensor]:
    """Return folded Conv2d weight and bias tensors.

    This helper does not mutate the module.  It is useful for sanity checking and
    for the later FPGA/BNN export stage.
    """

    if conv.bias is None:
        bias = torch.zeros(conv.out_channels, device=conv.weight.device, dtype=conv.weight.dtype)
    else:
        bias = conv.bias.detach()

    weight = conv.weight.detach()
    gamma = bn.weight.detach()
    beta = bn.bias.detach()
    mean = bn.running_mean.detach()
    var = bn.running_var.detach()
    eps = bn.eps

    inv_std = torch.rsqrt(var + eps)
    scale = gamma * inv_std
    folded_weight = weight * scale.reshape(-1, 1, 1, 1)
    folded_bias = beta + (bias - mean) * scale
    return folded_weight, folded_bias


@torch.no_grad()
def fold_bn1d_linear(bn: nn.BatchNorm1d, linear: nn.Linear) -> tuple[torch.Tensor, torch.Tensor]:
    """Fold BatchNorm1d immediately before Linear into the Linear parameters.

    If y = Linear(BN(x)), then W and b can be rewritten so Linear_fold(x)
    produces the same output in eval mode.
    """

    weight = linear.weight.detach()
    bias = linear.bias.detach() if linear.bias is not None else torch.zeros(linear.out_features, device=weight.device, dtype=weight.dtype)
    gamma = bn.weight.detach()
    beta = bn.bias.detach()
    mean = bn.running_mean.detach()
    var = bn.running_var.detach()
    eps = bn.eps

    inv_std = torch.rsqrt(var + eps)
    a = gamma * inv_std
    c = beta - mean * a
    folded_weight = weight * a.reshape(1, -1)
    folded_bias = bias + torch.matmul(weight, c)
    return folded_weight, folded_bias
