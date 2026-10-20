from __future__ import annotations

import argparse
import sys
from pathlib import Path

import torch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from FP32.models.tiny_barcode_fp32_teacher import create_tiny_barcode_fp32_teacher


def parse_args():
    parser = argparse.ArgumentParser(description='Count model parameters')
    parser.add_argument('--stage', type=str, default='FP32', choices=['FP32'])
    parser.add_argument('--model', type=str, default='tiny_barcode_fp32_teacher')
    parser.add_argument('--variant', type=str, default='tiny', choices=['tiny', 'small'])
    parser.add_argument('--activation', type=str, default='hardtanh')
    parser.add_argument('--img-size', type=int, default=128)
    parser.add_argument('--in-chans', type=int, default=1, choices=[1, 3])
    parser.add_argument('--num-classes', type=int, default=2)
    return parser.parse_args()


def main():
    args = parse_args()
    if args.stage == 'FP32' and args.model == 'tiny_barcode_fp32_teacher':
        model = create_tiny_barcode_fp32_teacher(
            variant=args.variant,
            in_chans=args.in_chans,
            num_classes=args.num_classes,
            activation=args.activation,
            dropout=0.0,
        )
    else:
        raise ValueError(f'Unsupported stage/model: {args.stage}/{args.model}')

    params = sum(p.numel() for p in model.parameters())
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    fp32_mb = params * 4 / 1024 / 1024
    x = torch.randn(1, args.in_chans, args.img_size, args.img_size)
    with torch.no_grad():
        y = model(x)
    print(f'Stage: {args.stage}')
    print(f'Model: {args.model}')
    print(f'Variant: {args.variant}')
    print(f'Input shape: {tuple(x.shape)}')
    print(f'Output shape: {tuple(y.shape)}')
    print(f'Total params: {params:,}')
    print(f'Trainable params: {trainable:,}')
    print(f'FP32 parameter size: {fp32_mb:.4f} MB')


if __name__ == '__main__':
    main()
