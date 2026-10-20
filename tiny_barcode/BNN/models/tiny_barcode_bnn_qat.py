from __future__ import annotations

from typing import Iterable, Literal, Sequence

import torch
import torch.nn as nn

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


from BNN.models.binary_ops import (
    ActivationFakeQuant,
    BinaryActivation,
    BinaryConv2d,
    QuantConv2d,
    QuantIdentity,
    QuantLinear,
    set_fake_quant_enabled,
    set_observer_enabled,
    update_all_qparams,
)


ActivationName = Literal['hardtanh', 'relu', 'relu6', 'hardswish']
HeadType = Literal[
    'gap',
    'spatial_avg',
    'spatial_avgmax',
    'gap_spatial2',
    'multiscale_gap',
    'multiscale_gap_spatial2',
    'multiscale_gap_spatial2_avgmax',
]


DEFAULT_BINARY_TARGETS = ('stage2.1', 'stage2.2', 'stage3.1')


def normalize_targets(target_layers: str | Sequence[str] | None, extra_blocks: int = 0, include_stage4: bool = True) -> set[str]:
    if target_layers is None:
        targets = list(DEFAULT_BINARY_TARGETS)
    elif isinstance(target_layers, str):
        if target_layers.lower() in {'', 'none'}:
            targets = []
        elif target_layers.lower() == 'default':
            targets = list(DEFAULT_BINARY_TARGETS)
        else:
            targets = [x.strip() for x in target_layers.split(',') if x.strip()]
    else:
        targets = [str(x).strip() for x in target_layers if str(x).strip()]
    if include_stage4:
        for i in range(int(extra_blocks)):
            name = f'stage4.{i}'
            if name not in targets:
                targets.append(name)
    return set(targets)


def build_activation(name: str) -> nn.Module:
    name = str(name).lower()
    if name == 'hardtanh':
        return nn.Hardtanh(min_val=0.0, max_val=1.0, inplace=True)
    if name == 'relu':
        return nn.ReLU(inplace=True)
    if name == 'relu6':
        return nn.ReLU6(inplace=True)
    if name == 'hardswish':
        return nn.Hardswish(inplace=True)
    raise ValueError(f'Unsupported activation: {name}')


class ConvBN(nn.Module):
    """Quant/Binary Conv + BN with names compatible with FP32 ConvBN."""

    def __init__(self, in_ch: int, out_ch: int, kernel_size: int = 3, stride: int = 1, binary_weight: bool = False, binary_weight_scale: bool = True) -> None:
        super().__init__()
        padding = kernel_size // 2
        conv_cls = BinaryConv2d if binary_weight else QuantConv2d
        if binary_weight:
            self.conv = conv_cls(in_ch, out_ch, kernel_size=kernel_size, stride=stride, padding=padding, bias=False, use_scale=binary_weight_scale)
        else:
            self.conv = conv_cls(in_ch, out_ch, kernel_size=kernel_size, stride=stride, padding=padding, bias=False)
        self.bn = nn.BatchNorm2d(out_ch)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.bn(self.conv(x))


class BNNConvBNAct(nn.Module):
    """FPGA-friendly Conv-BN-Act block for mixed INT8+BNN QAT.

    Non-target blocks: W8A8 fake quant.
    Target blocks: W1A8 by default; set activation_bits=4/2/1 to run W1A4/W1A2/W1A1 experiments.
    """

    def __init__(
        self,
        in_ch: int,
        out_ch: int,
        kernel_size: int = 3,
        stride: int = 1,
        activation: str = 'hardtanh',
        binary_weight: bool = False,
        activation_bits: int = 8,
        binary_weight_scale: bool = True,
    ) -> None:
        super().__init__()
        self.binary_weight = bool(binary_weight)
        self.activation_bits = int(activation_bits)
        self.conv_bn = ConvBN(
            in_ch,
            out_ch,
            kernel_size=kernel_size,
            stride=stride,
            binary_weight=binary_weight,
            binary_weight_scale=binary_weight_scale,
        )
        self.act = build_activation(activation)

        # This quantizer controls the activation entering this block's convolution.
        # For binary target layers and activation_bits==1, it becomes an RSign-like threshold.
        if self.binary_weight and self.activation_bits == 1:
            self.pre_quant = BinaryActivation(in_ch, init_threshold=0.5)
        else:
            self.pre_quant = ActivationFakeQuant(
                bit_width=max(self.activation_bits, 2) if self.binary_weight else 8,
                signed=False,
                symmetric=False,
            )

        # Output of Conv-BN-Act remains fake-quantized so following INT8/downsample/head layers
        # see the same low-bit data range during QAT.
        out_bits = max(self.activation_bits, 2) if self.binary_weight and self.activation_bits > 1 else 8
        self.post_quant = ActivationFakeQuant(bit_width=out_bits, signed=False, symmetric=False)

    @property
    def conv(self):
        return self.conv_bn.conv

    @property
    def bn(self):
        return self.conv_bn.bn

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # Input quant is skipped for non-binary stem/early layers because the previous block's
        # post_quant already defines their incoming integer domain.  For binary blocks, explicitly
        # quantize/binarize the value entering the W1 convolution.
        if self.binary_weight:
            x = self.pre_quant(x)
        x = self.act(self.conv_bn(x))
        return self.post_quant(x)


class BarcodeClassifierHeadBNN(nn.Module):
    """Same head choices as FP32 teacher, with INT8-friendly fake quant before Linear."""

    def __init__(
        self,
        stage2_ch: int,
        stage3_ch: int,
        num_classes: int,
        head_type: HeadType = 'multiscale_gap_spatial2',
        pool_size: int = 2,
        dropout: float = 0.15,
        head_bn: bool = True,
        quantize_output: bool = False,
    ) -> None:
        super().__init__()
        if pool_size < 1:
            raise ValueError(f'pool_size must be >= 1, got {pool_size}')
        self.head_type = head_type
        self.pool_size = int(pool_size)
        self.gap = nn.AdaptiveAvgPool2d(1)
        self.spatial_avg = nn.AdaptiveAvgPool2d((self.pool_size, self.pool_size))
        self.spatial_max = nn.AdaptiveMaxPool2d((self.pool_size, self.pool_size))
        feat_dim = self._feature_dim(stage2_ch, stage3_ch, head_type, self.pool_size)
        self.feat_quant = ActivationFakeQuant(bit_width=8, signed=False, symmetric=False)
        self.norm = nn.BatchNorm1d(feat_dim) if head_bn else nn.Identity()
        self.norm_quant = ActivationFakeQuant(bit_width=8, signed=True, symmetric=True)
        self.dropout = nn.Dropout(p=dropout) if dropout > 0 else nn.Identity()
        self.fc = QuantLinear(feat_dim, num_classes)
        self.out_quant = ActivationFakeQuant(bit_width=8, signed=True, symmetric=True) if quantize_output else nn.Identity()

    @staticmethod
    def _feature_dim(stage2_ch: int, stage3_ch: int, head_type: str, pool_size: int) -> int:
        if head_type == 'gap':
            return stage3_ch
        if head_type == 'spatial_avg':
            return stage3_ch * pool_size * pool_size
        if head_type == 'spatial_avgmax':
            return stage3_ch * pool_size * pool_size * 2
        if head_type == 'gap_spatial2':
            return stage3_ch + stage3_ch * pool_size * pool_size
        if head_type == 'multiscale_gap':
            return stage2_ch + stage3_ch
        if head_type == 'multiscale_gap_spatial2':
            return stage2_ch + stage3_ch + stage3_ch * pool_size * pool_size
        if head_type == 'multiscale_gap_spatial2_avgmax':
            return stage2_ch + stage3_ch + stage3_ch * pool_size * pool_size * 2
        raise ValueError(f'Unsupported head_type: {head_type}')

    def forward(self, stage2: torch.Tensor, stage3: torch.Tensor) -> torch.Tensor:
        if self.head_type == 'gap':
            x = self.gap(stage3).flatten(1)
        elif self.head_type == 'spatial_avg':
            x = self.spatial_avg(stage3).flatten(1)
        elif self.head_type == 'spatial_avgmax':
            x = torch.cat([self.spatial_avg(stage3).flatten(1), self.spatial_max(stage3).flatten(1)], dim=1)
        elif self.head_type == 'gap_spatial2':
            x = torch.cat([self.gap(stage3).flatten(1), self.spatial_avg(stage3).flatten(1)], dim=1)
        elif self.head_type == 'multiscale_gap':
            x = torch.cat([self.gap(stage2).flatten(1), self.gap(stage3).flatten(1)], dim=1)
        elif self.head_type == 'multiscale_gap_spatial2':
            x = torch.cat([self.gap(stage2).flatten(1), self.gap(stage3).flatten(1), self.spatial_avg(stage3).flatten(1)], dim=1)
        elif self.head_type == 'multiscale_gap_spatial2_avgmax':
            x = torch.cat([
                self.gap(stage2).flatten(1),
                self.gap(stage3).flatten(1),
                self.spatial_avg(stage3).flatten(1),
                self.spatial_max(stage3).flatten(1),
            ], dim=1)
        else:
            raise RuntimeError(f'Unsupported head_type: {self.head_type}')
        x = self.feat_quant(x)
        x = self.norm(x)
        x = self.norm_quant(x)
        x = self.dropout(x)
        x = self.fc(x)
        return self.out_quant(x)


class TinyBarcodeBNNQAT(nn.Module):
    """Mixed INT8+BNN QAT model for DM/QR classification.

    Default target is W1A8 on stage2[1], stage2[2], stage3[1], while stem, early layers,
    downsample layers and head remain INT8 fake-quantized.  This is the recommended first
    binary step before trying W1A4/W1A2/W1A1.
    """

    def __init__(
        self,
        in_chans: int = 1,
        num_classes: int = 2,
        width: int = 32,
        activation: ActivationName = 'hardtanh',
        dropout: float = 0.15,
        head_type: HeadType = 'multiscale_gap_spatial2',
        pool_size: int = 2,
        extra_blocks: int = 0,
        head_bn: bool = True,
        use_residual: bool = False,
        binary_target_layers: str | Sequence[str] | None = 'default',
        activation_bits: int = 8,
        quantize_input: bool = True,
        quantize_output: bool = False,
        binary_weight_scale: bool = True,
    ) -> None:
        super().__init__()
        if use_residual:
            raise ValueError('use_residual=True is not supported in the recovered non-residual BNN path.')
        if extra_blocks < 0:
            raise ValueError(f'extra_blocks must be >= 0, got {extra_blocks}')
        if int(activation_bits) not in {1, 2, 4, 8}:
            raise ValueError('activation_bits must be one of {1, 2, 4, 8}.')

        c1 = width
        c2 = width * 2
        c3 = width * 4
        targets = normalize_targets(binary_target_layers, extra_blocks=extra_blocks, include_stage4=True)
        self.binary_target_layers = tuple(sorted(targets))
        self.activation_bits = int(activation_bits)
        self.quantize_input = bool(quantize_input)
        self.quantize_output = bool(quantize_output)

        self.input_quant = QuantIdentity(bit_width=8, signed=True, symmetric=True) if quantize_input else nn.Identity()

        self.stem = BNNConvBNAct(in_chans, c1, kernel_size=3, stride=2, activation=activation, binary_weight=('stem' in targets), activation_bits=self.activation_bits, binary_weight_scale=binary_weight_scale)
        self.stage1 = nn.Sequential(
            BNNConvBNAct(c1, c1, kernel_size=3, stride=1, activation=activation, binary_weight=('stage1.0' in targets), activation_bits=self.activation_bits, binary_weight_scale=binary_weight_scale),
            BNNConvBNAct(c1, c1, kernel_size=3, stride=1, activation=activation, binary_weight=('stage1.1' in targets), activation_bits=self.activation_bits, binary_weight_scale=binary_weight_scale),
        )
        self.stage2 = nn.Sequential(
            BNNConvBNAct(c1, c2, kernel_size=3, stride=2, activation=activation, binary_weight=('stage2.0' in targets), activation_bits=self.activation_bits, binary_weight_scale=binary_weight_scale),
            BNNConvBNAct(c2, c2, kernel_size=3, stride=1, activation=activation, binary_weight=('stage2.1' in targets), activation_bits=self.activation_bits, binary_weight_scale=binary_weight_scale),
            BNNConvBNAct(c2, c2, kernel_size=3, stride=1, activation=activation, binary_weight=('stage2.2' in targets), activation_bits=self.activation_bits, binary_weight_scale=binary_weight_scale),
        )
        self.stage3 = nn.Sequential(
            BNNConvBNAct(c2, c3, kernel_size=3, stride=2, activation=activation, binary_weight=('stage3.0' in targets), activation_bits=self.activation_bits, binary_weight_scale=binary_weight_scale),
            BNNConvBNAct(c3, c3, kernel_size=3, stride=1, activation=activation, binary_weight=('stage3.1' in targets), activation_bits=self.activation_bits, binary_weight_scale=binary_weight_scale),
        )
        self.stage4 = nn.Sequential(
            *[
                BNNConvBNAct(c3, c3, kernel_size=3, stride=1, activation=activation, binary_weight=(f'stage4.{i}' in targets), activation_bits=self.activation_bits, binary_weight_scale=binary_weight_scale)
                for i in range(extra_blocks)
            ]
        )

        if head_type == 'gap':
            self.head = None
            self.pool = nn.AdaptiveAvgPool2d(1)
            self.pool_quant = ActivationFakeQuant(bit_width=8, signed=False, symmetric=False)
            self.dropout = nn.Dropout(p=dropout) if dropout > 0 else nn.Identity()
            self.fc = QuantLinear(c3, num_classes)
            self.out_quant = ActivationFakeQuant(bit_width=8, signed=True, symmetric=True) if quantize_output else nn.Identity()
        else:
            self.head = BarcodeClassifierHeadBNN(c2, c3, num_classes, head_type=head_type, pool_size=pool_size, dropout=dropout, head_bn=head_bn, quantize_output=quantize_output)

        self.model_config = {
            'in_chans': in_chans,
            'num_classes': num_classes,
            'width': width,
            'activation': activation,
            'dropout': dropout,
            'head_type': head_type,
            'pool_size': pool_size,
            'extra_blocks': extra_blocks,
            'head_bn': head_bn,
            'use_residual': False,
            'binary_target_layers': list(self.binary_target_layers),
            'activation_bits': self.activation_bits,
            'quantize_input': self.quantize_input,
            'quantize_output': self.quantize_output,
            'binary_weight_scale': binary_weight_scale,
            'mainline': 'tiny_barcode_bnn_mixed_int8_w1aX',
        }

    def forward_features(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        x = self.input_quant(x)
        x = self.stem(x)
        x = self.stage1(x)
        stage2 = self.stage2(x)
        stage3 = self.stage3(stage2)
        stage3 = self.stage4(stage3)
        return stage2, stage3

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        stage2, stage3 = self.forward_features(x)
        if self.head is None:
            x = self.pool(stage3).flatten(1)
            x = self.pool_quant(x)
            x = self.dropout(x)
            return self.out_quant(self.fc(x))
        return self.head(stage2, stage3)

    def enable_observers(self) -> None:
        set_observer_enabled(self, True)

    def disable_observers(self) -> None:
        set_observer_enabled(self, False)

    def enable_fake_quant(self) -> None:
        set_fake_quant_enabled(self, True)

    def disable_fake_quant(self) -> None:
        set_fake_quant_enabled(self, False)

    def update_qparams(self) -> None:
        update_all_qparams(self)

    def freeze_bn(self) -> None:
        for m in self.modules():
            if isinstance(m, (nn.BatchNorm1d, nn.BatchNorm2d)):
                m.eval()
                for p in m.parameters():
                    p.requires_grad_(False)


def create_tiny_barcode_bnn_qat(
    variant: Literal['tiny', 'small'] = 'tiny',
    in_chans: int = 1,
    num_classes: int = 2,
    activation: ActivationName = 'hardtanh',
    dropout: float = 0.15,
    head_type: HeadType = 'multiscale_gap_spatial2',
    pool_size: int = 2,
    extra_blocks: int = 0,
    head_bn: bool = True,
    use_residual: bool = False,
    binary_target_layers: str | Sequence[str] | None = 'default',
    activation_bits: int = 8,
    quantize_input: bool = True,
    quantize_output: bool = False,
    binary_weight_scale: bool = True,
) -> TinyBarcodeBNNQAT:
    width_map = {'tiny': 32, 'small': 48}
    if variant not in width_map:
        raise ValueError(f'Unknown variant {variant}. Available: {list(width_map)}')
    return TinyBarcodeBNNQAT(
        in_chans=in_chans,
        num_classes=num_classes,
        width=width_map[variant],
        activation=activation,
        dropout=dropout,
        head_type=head_type,
        pool_size=pool_size,
        extra_blocks=extra_blocks,
        head_bn=head_bn,
        use_residual=use_residual,
        binary_target_layers=binary_target_layers,
        activation_bits=activation_bits,
        quantize_input=quantize_input,
        quantize_output=quantize_output,
        binary_weight_scale=binary_weight_scale,
    )


def estimate_mixed_precision_size_mb(model: nn.Module) -> float:
    """Approximate deploy weight size after BN folding.

    Counts BinaryConv2d weights as 1 bit, QuantConv2d/QuantLinear weights as 8 bit,
    and biases as 32 bit. BN parameters are not counted because they should be folded.
    """
    from BNN.models.binary_ops import BinaryConv2d, QuantConv2d, QuantLinear

    bits = 0
    for m in model.modules():
        if isinstance(m, BinaryConv2d):
            bits += m.weight.numel() * 1
            if m.bias is not None:
                bits += m.bias.numel() * 32
        elif isinstance(m, (QuantConv2d, QuantLinear)):
            bits += m.weight.numel() * 8
            if m.bias is not None:
                bits += m.bias.numel() * 32
    return bits / 8.0 / 1024.0 / 1024.0


if __name__ == '__main__':
    model = create_tiny_barcode_bnn_qat()
    model.eval()
    x = torch.randn(1, 1, 128, 128)
    with torch.no_grad():
        y = model(x)
    print('output:', tuple(y.shape))
    print('binary targets:', model.binary_target_layers)
    print('estimated mixed precision size MB:', estimate_mixed_precision_size_mb(model))
