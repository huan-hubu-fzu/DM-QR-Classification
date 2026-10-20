from __future__ import annotations

from typing import Literal

import torch
import torch.nn as nn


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


class ConvBN(nn.Module):
    """Conv-BN without activation.

    FPGA notes:
        - Conv bias is disabled because BatchNorm follows Conv.
        - BN can be folded into Conv at inference before INT8 deployment.
        - Only fixed odd kernel sizes are used; the default backbone uses 3x3 only.
    """

    def __init__(self, in_ch: int, out_ch: int, kernel_size: int = 3, stride: int = 1) -> None:
        super().__init__()
        padding = kernel_size // 2
        self.conv = nn.Conv2d(
            in_ch,
            out_ch,
            kernel_size=kernel_size,
            stride=stride,
            padding=padding,
            bias=False,
        )
        self.bn = nn.BatchNorm2d(out_ch)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.bn(self.conv(x))


class ConvBNAct(nn.Module):
    """FPGA/INT8-friendly Conv-BN-Activation block.

    Notes:
        - Conv bias is disabled because BatchNorm follows Conv and can be folded into Conv.
        - The backbone uses fixed 3x3/stride/padding patterns only.
        - hardtanh/relu/relu6 are preferred for deployment. hardswish is kept only for FP32 search.
    """

    def __init__(
        self,
        in_ch: int,
        out_ch: int,
        kernel_size: int = 3,
        stride: int = 1,
        activation: str = 'hardtanh',
    ) -> None:
        super().__init__()
        self.conv_bn = ConvBN(in_ch, out_ch, kernel_size=kernel_size, stride=stride)
        self.act = build_activation(activation)

    @property
    def conv(self) -> nn.Conv2d:
        # Compatibility helper for code that expects block.conv.
        return self.conv_bn.conv

    @property
    def bn(self) -> nn.BatchNorm2d:
        # Compatibility helper for code that expects block.bn.
        return self.conv_bn.bn

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.act(self.conv_bn(x))


def build_activation(name: str) -> nn.Module:
    """Build deployment-friendly activation.

    For this project, hardtanh/relu6/relu are the preferred FPGA/INT8-friendly options.
    Hardswish is kept only for FP32 teacher upper-bound experiments and is not recommended
    for the final FPGA/INT8/BNN deployment path.
    """

    name = name.lower()
    if name == 'hardtanh':
        return nn.Hardtanh(min_val=0.0, max_val=1.0, inplace=True)
    if name == 'relu':
        return nn.ReLU(inplace=True)
    if name == 'relu6':
        return nn.ReLU6(inplace=True)
    if name == 'hardswish':
        return nn.Hardswish(inplace=True)
    raise ValueError(f'Unsupported activation: {name}')


class BarcodeClassifierHead(nn.Module):
    """Small classifier heads for DM/QR classification.

    All heads use only adaptive pooling, optional BN1d, dropout and Linear, so they remain easy to
    map to INT8/FPGA. BN1d before Linear can be folded into the Linear layer at inference.

    v6 adds one optional head: multiscale_gap_spatial2_avgmax. It keeps the v5 average-pooling
    path and adds a stage3 2D max-pooling path to capture strong local finder/border responses.
    It does not change the backbone and does not introduce residual/SE/attention/dynamic ops.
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

        feat_dim = self._feature_dim(stage2_ch, stage3_ch, head_type, self.pool_size)
        self.norm = nn.BatchNorm1d(feat_dim) if head_bn else nn.Identity()
        self.dropout = nn.Dropout(p=dropout) if dropout > 0 else nn.Identity()
        self.fc = nn.Linear(feat_dim, num_classes)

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
            # v6 candidate: keep the successful v5 multiscale average features and add a
            # 2D max-pooled branch from stage3. For fixed 128x128 input this maps to static
            # pooling windows, so it is still simple for INT8/FPGA deployment.
            return stage2_ch + stage3_ch + stage3_ch * pool_size * pool_size * 2
        raise ValueError(f'Unsupported head_type: {head_type}')

    def forward(self, stage2: torch.Tensor, stage3: torch.Tensor) -> torch.Tensor:
        if self.head_type == 'gap':
            x = self.gap(stage3).flatten(1)
        elif self.head_type == 'spatial_avg':
            x = self.spatial_avg(stage3).flatten(1)
        elif self.head_type == 'spatial_avgmax':
            x = torch.cat(
                [self.spatial_avg(stage3).flatten(1), self.spatial_max(stage3).flatten(1)],
                dim=1,
            )
        elif self.head_type == 'gap_spatial2':
            x = torch.cat(
                [self.gap(stage3).flatten(1), self.spatial_avg(stage3).flatten(1)],
                dim=1,
            )
        elif self.head_type == 'multiscale_gap':
            x = torch.cat([self.gap(stage2).flatten(1), self.gap(stage3).flatten(1)], dim=1)
        elif self.head_type == 'multiscale_gap_spatial2':
            x = torch.cat(
                [
                    self.gap(stage2).flatten(1),
                    self.gap(stage3).flatten(1),
                    self.spatial_avg(stage3).flatten(1),
                ],
                dim=1,
            )
        elif self.head_type == 'multiscale_gap_spatial2_avgmax':
            x = torch.cat(
                [
                    self.gap(stage2).flatten(1),
                    self.gap(stage3).flatten(1),
                    self.spatial_avg(stage3).flatten(1),
                    self.spatial_max(stage3).flatten(1),
                ],
                dim=1,
            )
        else:
            raise RuntimeError(f'Unsupported head_type: {self.head_type}')

        x = self.norm(x)
        x = self.dropout(x)
        return self.fc(x)


class TinyResidualBlock(nn.Module):
    """Two-conv residual block kept for old FP32 teacher checkpoint compatibility.

    State-dict names intentionally match the historical checkpoint layout:
        - conv1.conv_bn.conv / conv1.conv_bn.bn
        - conv2.conv / conv2.bn

    FPGA notes:
        - Only Conv2d + BN + simple activation + elementwise Add are used.
        - BN can still be folded into Conv for inference benchmarking/deployment analysis.
        - This path exists to benchmark/check old `use_residual=True` FP32 checkpoints;
          the non-residual path remains the recommended mainline for later INT8/BNN/FPGA work.
    """

    def __init__(self, channels: int, activation: str = 'hardtanh') -> None:
        super().__init__()
        self.conv1 = ConvBNAct(channels, channels, kernel_size=3, stride=1, activation=activation)
        self.conv2 = ConvBN(channels, channels, kernel_size=3, stride=1)
        self.act = build_activation(activation)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        identity = x
        out = self.conv1(x)
        out = self.conv2(out)
        out = out + identity
        return self.act(out)


class TinyResidualConvBlock(nn.Module):
    """Single-conv residual block kept for historical stage3.1 key compatibility.

    The module name `conv` is intentional so old keys such as
    `stage3.1.conv.conv.weight` and `stage3.1.conv.bn.weight` load strictly.
    """

    def __init__(self, channels: int, activation: str = 'hardtanh') -> None:
        super().__init__()
        self.conv = ConvBN(channels, channels, kernel_size=3, stride=1)
        self.act = build_activation(activation)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.act(self.conv(x) + x)


class TinyBarcodeFP32Teacher(nn.Module):
    """Tiny FP32 teacher for DM/QR binary classification.

    Default input: N x 1 x 128 x 128
    Default output: N x 2

    v6 conservative head-search design:
        - Keep the proven non-residual v3/v5 tiny_barcode mainline.
        - Do NOT introduce SE, attention, dynamic routing, or residual shortcuts by default.
        - Keep the operator set limited to Conv2d + BN + simple activation + Avg/Max pooling + Linear.
        - Keep the model close to the original ~1.28 MB FP32 size so later INT8/BNN/FPGA work remains realistic.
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
    ) -> None:
        super().__init__()
        if extra_blocks < 0:
            raise ValueError(f'extra_blocks must be >= 0, got {extra_blocks}')
        c1 = width
        c2 = width * 2
        c3 = width * 4
        self.use_residual = bool(use_residual)

        # 128 -> 64
        self.stem = ConvBNAct(in_chans, c1, kernel_size=3, stride=2, activation=activation)

        if self.use_residual:
            # Historical FP32-teacher residual path. This is required for strict loading of
            # checkpoints whose args/model_config contain use_residual=True.
            # Expected old keys include:
            #   stage1.conv1.*, stage1.conv2.*
            #   stage2.1.conv1.*, stage2.1.conv2.*
            #   stage3.1.conv.*
            self.stage1 = TinyResidualBlock(c1, activation=activation)

            # 64 -> 32
            self.stage2 = nn.Sequential(
                ConvBNAct(c1, c2, kernel_size=3, stride=2, activation=activation),
                TinyResidualBlock(c2, activation=activation),
            )

            # 32 -> 16
            self.stage3 = nn.Sequential(
                ConvBNAct(c2, c3, kernel_size=3, stride=2, activation=activation),
                TinyResidualConvBlock(c3, activation=activation),
            )
        else:
            # Current recovered non-residual mainline.
            # 64 -> 64
            self.stage1 = nn.Sequential(
                ConvBNAct(c1, c1, kernel_size=3, stride=1, activation=activation),
                ConvBNAct(c1, c1, kernel_size=3, stride=1, activation=activation),
            )

            # 64 -> 32
            self.stage2 = nn.Sequential(
                ConvBNAct(c1, c2, kernel_size=3, stride=2, activation=activation),
                ConvBNAct(c2, c2, kernel_size=3, stride=1, activation=activation),
                ConvBNAct(c2, c2, kernel_size=3, stride=1, activation=activation),
            )

            # 32 -> 16
            self.stage3 = nn.Sequential(
                ConvBNAct(c2, c3, kernel_size=3, stride=2, activation=activation),
                ConvBNAct(c3, c3, kernel_size=3, stride=1, activation=activation),
            )

        self.stage4 = nn.Sequential(
            *[ConvBNAct(c3, c3, kernel_size=3, stride=1, activation=activation) for _ in range(extra_blocks)]
        )

        # Keep `gap` head weight-compatible with the original v1 checkpoint.
        if head_type == 'gap':
            self.head = None
            self.pool = nn.AdaptiveAvgPool2d(1)
            self.dropout = nn.Dropout(p=dropout) if dropout > 0 else nn.Identity()
            self.fc = nn.Linear(c3, num_classes)
        else:
            self.head = BarcodeClassifierHead(
                stage2_ch=c2,
                stage3_ch=c3,
                num_classes=num_classes,
                head_type=head_type,
                pool_size=pool_size,
                dropout=dropout,
                head_bn=head_bn,
            )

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
            'use_residual': self.use_residual,
            'mainline': (
                'legacy_v5_residual_checkpoint_compatible'
                if self.use_residual
                else 'v6_non_residual_avgmax_head_candidate'
            ),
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
            x = self.dropout(x)
            return self.fc(x)
        return self.head(stage2, stage3)


def create_tiny_barcode_fp32_teacher(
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
) -> TinyBarcodeFP32Teacher:
    """Factory kept compatible with the existing training/eval import path.

    `use_residual=True` is supported only for strict compatibility with old FP32 teacher
    checkpoints. Keep the default non-residual path for new FP32/INT8/BNN experiments.
    """

    width_map = {
        'tiny': 32,
        'small': 48,
    }
    if variant not in width_map:
        raise ValueError(f'Unknown variant {variant}. Available: {list(width_map)}')
    return TinyBarcodeFP32Teacher(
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
    )


if __name__ == '__main__':
    for head_type in ('gap', 'gap_spatial2', 'multiscale_gap', 'multiscale_gap_spatial2', 'multiscale_gap_spatial2_avgmax'):
        model = create_tiny_barcode_fp32_teacher(head_type=head_type)
        x = torch.randn(1, 1, 128, 128)
        model.eval()
        with torch.no_grad():
            y = model(x)
        params = sum(p.numel() for p in model.parameters())
        print('-' * 80)
        print('mainline:', model.model_config['mainline'])
        print(f'head_type: {head_type}')
        print('input:', tuple(x.shape))
        print('output:', tuple(y.shape))
        print('params:', params)
        print('fp32 param size MB:', params * 4 / 1024 / 1024)
        print('model_config:', model.model_config)
