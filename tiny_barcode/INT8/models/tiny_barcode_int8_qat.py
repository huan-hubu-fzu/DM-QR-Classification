from __future__ import annotations

from typing import Literal

import torch
import torch.nn as nn

from INT8.models.quant_ops import (
    ActFakeQuantize,
    QuantConv2d,
    QuantLinear,
    enable_fake_quant,
    enable_observer,
    freeze_bn,
    reset_observers,
    unfreeze_bn,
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


class QuantIdentity(nn.Identity):
    def enable_fake_quant(self, enabled: bool = True) -> None:  # pragma: no cover - compatibility no-op
        return None

    def enable_observer(self, enabled: bool = True) -> None:  # pragma: no cover - compatibility no-op
        return None


def build_activation(name: str) -> nn.Module:
    name = name.lower()
    if name == 'hardtanh':
        return nn.Hardtanh(min_val=0.0, max_val=1.0, inplace=False)
    if name == 'relu':
        return nn.ReLU(inplace=False)
    if name == 'relu6':
        return nn.ReLU6(inplace=False)
    if name == 'hardswish':
        # Kept for checkpoint compatibility. Not recommended for final FPGA path.
        return nn.Hardswish(inplace=False)
    raise ValueError(f'Unsupported activation: {name}')


class QuantConvBN(nn.Module):
    """Conv-BN block with INT8 fake-quantized weights.

    Key names intentionally match the FP32 module (`conv_bn.conv.weight`,
    `conv_bn.bn.*`) so a FP32 checkpoint can initialize this QAT model with
    strict=False and only fake-quant buffers remain missing.
    """

    def __init__(self, in_ch: int, out_ch: int, kernel_size: int = 3, stride: int = 1) -> None:
        super().__init__()
        padding = kernel_size // 2
        self.conv = QuantConv2d(
            in_ch,
            out_ch,
            kernel_size=kernel_size,
            stride=stride,
            padding=padding,
            bias=False,
            weight_bits=8,
        )
        self.bn = nn.BatchNorm2d(out_ch)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.bn(self.conv(x))


class QuantConvBNAct(nn.Module):
    """FPGA-friendly INT8 QAT version of ConvBNAct."""

    def __init__(
        self,
        in_ch: int,
        out_ch: int,
        kernel_size: int = 3,
        stride: int = 1,
        activation: str = 'hardtanh',
        act_qscheme: str = 'u8',
    ) -> None:
        super().__init__()
        self.conv_bn = QuantConvBN(in_ch, out_ch, kernel_size=kernel_size, stride=stride)
        self.act = build_activation(activation)
        self.act_fake_quant = ActFakeQuantize(qscheme=act_qscheme, observer='ema')

    @property
    def conv(self) -> nn.Conv2d:
        return self.conv_bn.conv

    @property
    def bn(self) -> nn.BatchNorm2d:
        return self.conv_bn.bn

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = self.act(self.conv_bn(x))
        x = self.act_fake_quant(x)
        return x


class QuantBarcodeClassifierHead(nn.Module):
    """INT8-QAT classifier head with branch/feature/logit fake quantizers.

    The mathematical head structure matches the FP32 model.  Extra fake-quant
    modules make the scale boundaries explicit for later FPGA/BNN work.
    """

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
        if head_type not in {
            'gap',
            'spatial_avg',
            'spatial_avgmax',
            'gap_spatial2',
            'multiscale_gap',
            'multiscale_gap_spatial2',
            'multiscale_gap_spatial2_avgmax',
        }:
            raise ValueError(f'Unsupported head_type: {head_type}')

        self.head_type = head_type
        self.pool_size = int(pool_size)
        self.gap = nn.AdaptiveAvgPool2d(1)
        self.spatial_avg = nn.AdaptiveAvgPool2d((self.pool_size, self.pool_size))
        self.spatial_max = nn.AdaptiveMaxPool2d((self.pool_size, self.pool_size))

        self.stage2_gap_quant = ActFakeQuantize(qscheme='u8', observer='ema')
        self.stage3_gap_quant = ActFakeQuantize(qscheme='u8', observer='ema')
        self.stage3_spatial_avg_quant = ActFakeQuantize(qscheme='u8', observer='ema')
        self.stage3_spatial_max_quant = ActFakeQuantize(qscheme='u8', observer='ema')
        # After BN1d features can be negative, so use signed affine int8.
        self.pre_fc_quant = ActFakeQuantize(qscheme='s8', observer='ema')
        self.logits_quant = ActFakeQuantize(qscheme='s8', observer='ema') if quantize_output else QuantIdentity()

        feat_dim = self._feature_dim(stage2_ch, stage3_ch, head_type, self.pool_size)
        self.norm = nn.BatchNorm1d(feat_dim) if head_bn else nn.Identity()
        self.dropout = nn.Dropout(p=dropout) if dropout > 0 else nn.Identity()
        self.fc = QuantLinear(feat_dim, num_classes, weight_bits=8)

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
            x = self.stage3_gap_quant(self.gap(stage3)).flatten(1)
        elif self.head_type == 'spatial_avg':
            x = self.stage3_spatial_avg_quant(self.spatial_avg(stage3)).flatten(1)
        elif self.head_type == 'spatial_avgmax':
            x = torch.cat(
                [
                    self.stage3_spatial_avg_quant(self.spatial_avg(stage3)).flatten(1),
                    self.stage3_spatial_max_quant(self.spatial_max(stage3)).flatten(1),
                ],
                dim=1,
            )
        elif self.head_type == 'gap_spatial2':
            x = torch.cat(
                [
                    self.stage3_gap_quant(self.gap(stage3)).flatten(1),
                    self.stage3_spatial_avg_quant(self.spatial_avg(stage3)).flatten(1),
                ],
                dim=1,
            )
        elif self.head_type == 'multiscale_gap':
            x = torch.cat(
                [
                    self.stage2_gap_quant(self.gap(stage2)).flatten(1),
                    self.stage3_gap_quant(self.gap(stage3)).flatten(1),
                ],
                dim=1,
            )
        elif self.head_type == 'multiscale_gap_spatial2':
            x = torch.cat(
                [
                    self.stage2_gap_quant(self.gap(stage2)).flatten(1),
                    self.stage3_gap_quant(self.gap(stage3)).flatten(1),
                    self.stage3_spatial_avg_quant(self.spatial_avg(stage3)).flatten(1),
                ],
                dim=1,
            )
        elif self.head_type == 'multiscale_gap_spatial2_avgmax':
            x = torch.cat(
                [
                    self.stage2_gap_quant(self.gap(stage2)).flatten(1),
                    self.stage3_gap_quant(self.gap(stage3)).flatten(1),
                    self.stage3_spatial_avg_quant(self.spatial_avg(stage3)).flatten(1),
                    self.stage3_spatial_max_quant(self.spatial_max(stage3)).flatten(1),
                ],
                dim=1,
            )
        else:
            raise RuntimeError(f'Unsupported head_type: {self.head_type}')

        x = self.norm(x)
        x = self.pre_fc_quant(x)
        x = self.dropout(x)
        x = self.fc(x)
        return self.logits_quant(x)


class TinyBarcodeINT8QAT(nn.Module):
    """INT8 fake-quantized student for the tiny barcode classifier.

    This is a QAT/training model.  It keeps FP32 shadow weights and fake-quant
    observers, so it is not intended to be the final FPGA parameter package.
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
        quantize_input: bool = True,
        quantize_output: bool = False,
    ) -> None:
        super().__init__()
        if extra_blocks < 0:
            raise ValueError(f'extra_blocks must be >= 0, got {extra_blocks}')
        if use_residual:
            raise ValueError('use_residual=True is disabled for the INT8 mainline.')

        c1 = width
        c2 = width * 2
        c3 = width * 4
        self.use_residual = False
        self.quantize_input = bool(quantize_input)
        self.quantize_output = bool(quantize_output)
        self.input_quant = ActFakeQuantize(qscheme='s8sym', observer='ema') if quantize_input else QuantIdentity()

        self.stem = QuantConvBNAct(in_chans, c1, kernel_size=3, stride=2, activation=activation)
        self.stage1 = nn.Sequential(
            QuantConvBNAct(c1, c1, kernel_size=3, stride=1, activation=activation),
            QuantConvBNAct(c1, c1, kernel_size=3, stride=1, activation=activation),
        )
        self.stage2 = nn.Sequential(
            QuantConvBNAct(c1, c2, kernel_size=3, stride=2, activation=activation),
            QuantConvBNAct(c2, c2, kernel_size=3, stride=1, activation=activation),
            QuantConvBNAct(c2, c2, kernel_size=3, stride=1, activation=activation),
        )
        self.stage3 = nn.Sequential(
            QuantConvBNAct(c2, c3, kernel_size=3, stride=2, activation=activation),
            QuantConvBNAct(c3, c3, kernel_size=3, stride=1, activation=activation),
        )
        self.stage4 = nn.Sequential(
            *[QuantConvBNAct(c3, c3, kernel_size=3, stride=1, activation=activation) for _ in range(extra_blocks)]
        )

        if head_type == 'gap':
            self.head = None
            self.pool = nn.AdaptiveAvgPool2d(1)
            self.pool_quant = ActFakeQuantize(qscheme='u8', observer='ema')
            self.dropout = nn.Dropout(p=dropout) if dropout > 0 else nn.Identity()
            self.fc = QuantLinear(c3, num_classes, weight_bits=8)
            self.logits_quant = ActFakeQuantize(qscheme='s8', observer='ema') if quantize_output else QuantIdentity()
        else:
            self.head = QuantBarcodeClassifierHead(
                stage2_ch=c2,
                stage3_ch=c3,
                num_classes=num_classes,
                head_type=head_type,
                pool_size=pool_size,
                dropout=dropout,
                head_bn=head_bn,
                quantize_output=quantize_output,
            )

        self.model_config = {
            'variant': 'tiny' if width == 32 else 'small' if width == 48 else f'width_{width}',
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
            'quantize_input': bool(quantize_input),
            'quantize_output': bool(quantize_output),
            'mainline': 'int8_qat_fpga_friendly_v1',
        }
        self._init_weights()

    def _init_weights(self) -> None:
        for m in self.modules():
            if isinstance(m, nn.Conv2d):
                nn.init.kaiming_normal_(m.weight, mode='fan_out', nonlinearity='relu')
            elif isinstance(m, (nn.BatchNorm2d, nn.BatchNorm1d)):
                nn.init.ones_(m.weight)
                nn.init.zeros_(m.bias)
            elif isinstance(m, nn.Linear):
                nn.init.normal_(m.weight, mean=0.0, std=0.01)
                nn.init.zeros_(m.bias)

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
            x = self.pool_quant(self.pool(stage3)).flatten(1)
            x = self.dropout(x)
            x = self.fc(x)
            return self.logits_quant(x)
        return self.head(stage2, stage3)

    def enable_fake_quant(self) -> None:
        enable_fake_quant(self, True)

    def disable_fake_quant(self) -> None:
        enable_fake_quant(self, False)

    def enable_observers(self) -> None:
        enable_observer(self, True)

    def disable_observers(self) -> None:
        enable_observer(self, False)

    def reset_observers(self) -> None:
        reset_observers(self)

    def freeze_bn(self) -> None:
        freeze_bn(self)

    def unfreeze_bn(self) -> None:
        unfreeze_bn(self)


def create_tiny_barcode_int8_qat(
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
    quantize_input: bool = True,
    quantize_output: bool = False,
) -> TinyBarcodeINT8QAT:
    width_map = {
        'tiny': 32,
        'small': 48,
    }
    if variant not in width_map:
        raise ValueError(f'Unknown variant {variant}. Available: {list(width_map)}')
    return TinyBarcodeINT8QAT(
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
        quantize_input=quantize_input,
        quantize_output=quantize_output,
    )
