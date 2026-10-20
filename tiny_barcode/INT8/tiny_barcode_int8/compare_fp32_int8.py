from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path
from typing import Dict, List

import torch
from torch.utils.data import DataLoader
from tqdm import tqdm

# Run from project root:
# python INT8/tiny_barcode_int8/compare_fp32_int8.py
PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from FP32.models.tiny_barcode_fp32_teacher import create_tiny_barcode_fp32_teacher
from INT8.models.tiny_barcode_int8_qat import create_tiny_barcode_int8_qat
from INT8.quantization.int8_checkpoint import extract_state_dict, model_kwargs_from_checkpoint, preprocess_kwargs_from_checkpoint
from INT8.tiny_barcode_int8.common import (
    DEFAULT_CLASS_NAMES,
    BarcodeEvalDataset,
    compute_metrics,
    ensure_dir,
    get_device,
    resolve_split_dir,
    save_json,
    tqdm_console_stream,
)


def parse_args():
    parser = argparse.ArgumentParser(description='Compare FP32 teacher and INT8 fake-quant student predictions')
    parser.add_argument('--data-root', type=str, default='data')
    parser.add_argument('--split', type=str, default='test')
    parser.add_argument('--fp32-checkpoint', type=str, default='FP32/checkpoints/fp32_teacher/fp32_teacher/best_fp32_teacher.pth')
    parser.add_argument('--int8-checkpoint', type=str, default='INT8/checkpoints/int8_qat/int8_qat/best_int8_qat.pth')
    parser.add_argument('--result-dir', type=str, default='INT8/results/int8_qat/compare_fp32_int8')
    parser.add_argument('--img-size', type=int, default=128)
    parser.add_argument('--in-chans', type=int, default=1)
    parser.add_argument('--input-norm', type=str, default='minus_one_one', choices=['minus_one_one', 'zero_one', 'none'])
    parser.add_argument('--batch-size', type=int, default=64)
    parser.add_argument('--num-workers', type=int, default=4)
    parser.add_argument('--device', type=str, default='auto')
    return parser.parse_args()


def int8_model_kwargs(ckpt: Dict) -> Dict:
    if ckpt.get('model_kwargs'):
        return dict(ckpt['model_kwargs'])
    cfg = ckpt.get('model_config', {})
    return {
        'variant': cfg.get('variant', 'tiny'),
        'in_chans': cfg.get('in_chans', 1),
        'num_classes': cfg.get('num_classes', 2),
        'activation': cfg.get('activation', 'hardtanh'),
        'dropout': cfg.get('dropout', 0.15),
        'head_type': cfg.get('head_type', 'multiscale_gap_spatial2'),
        'pool_size': cfg.get('pool_size', 2),
        'extra_blocks': cfg.get('extra_blocks', 0),
        'head_bn': cfg.get('head_bn', True),
        'use_residual': False,
        'quantize_input': cfg.get('quantize_input', True),
        'quantize_output': cfg.get('quantize_output', False),
    }


@torch.no_grad()
def main():
    args = parse_args()
    device = get_device(args.device)
    result_dir = ensure_dir(args.result_dir)

    fp32_ckpt = torch.load(args.fp32_checkpoint, map_location=device)
    int8_ckpt = torch.load(args.int8_checkpoint, map_location=device)

    fp32_kwargs = model_kwargs_from_checkpoint(fp32_ckpt, defaults=vars(args), quantize_input=False, quantize_output=False)
    fp32_kwargs.pop('quantize_input', None)
    fp32_kwargs.pop('quantize_output', None)
    fp32 = create_tiny_barcode_fp32_teacher(**fp32_kwargs).to(device)
    fp32.load_state_dict(extract_state_dict(fp32_ckpt), strict=True)
    fp32.eval()

    int8_kwargs = int8_model_kwargs(int8_ckpt)
    int8 = create_tiny_barcode_int8_qat(**int8_kwargs).to(device)
    int8.load_state_dict(int8_ckpt['model_state_dict'], strict=True)
    int8.eval()
    int8.freeze_bn()
    int8.disable_observers()
    int8.enable_fake_quant()

    preprocess = preprocess_kwargs_from_checkpoint(fp32_ckpt, defaults=vars(args), input_norm=args.input_norm)
    split_dir = resolve_split_dir(args.data_root, args.split)
    dataset = BarcodeEvalDataset(split_dir, img_size=preprocess['img_size'], in_chans=preprocess['in_chans'], class_names=DEFAULT_CLASS_NAMES, input_norm=preprocess['input_norm'])
    loader = DataLoader(dataset, batch_size=args.batch_size, shuffle=False, num_workers=args.num_workers, pin_memory=str(device).startswith('cuda'))

    rows: List[Dict] = []
    y_true: List[int] = []
    y_fp32: List[int] = []
    y_int8: List[int] = []
    agree = 0
    total = 0
    idx = 0
    for images, targets, paths in tqdm(loader, desc='Compare', leave=False, file=tqdm_console_stream(), dynamic_ncols=True):
        images = images.to(device, non_blocking=True)
        targets = targets.to(device, non_blocking=True)
        fp32_logits = fp32(images)
        int8_logits = int8(images)
        fp32_probs = torch.softmax(fp32_logits, dim=1)
        int8_probs = torch.softmax(int8_logits, dim=1)
        fp32_preds = fp32_logits.argmax(dim=1)
        int8_preds = int8_logits.argmax(dim=1)
        bs = images.size(0)
        total += bs
        agree += int((fp32_preds == int8_preds).sum().item())
        y_true.extend(targets.cpu().tolist())
        y_fp32.extend(fp32_preds.cpu().tolist())
        y_int8.extend(int8_preds.cpu().tolist())
        for i in range(bs):
            rows.append({
                'index': idx,
                'path': paths[i],
                'target': int(targets[i].item()),
                'fp32_pred': int(fp32_preds[i].item()),
                'int8_pred': int(int8_preds[i].item()),
                'same_pred': bool(fp32_preds[i].item() == int8_preds[i].item()),
                'fp32_margin': float((fp32_probs[i, 1] - fp32_probs[i, 0]).item()),
                'int8_margin': float((int8_probs[i, 1] - int8_probs[i, 0]).item()),
                'fp32_correct': bool(fp32_preds[i].item() == targets[i].item()),
                'int8_correct': bool(int8_preds[i].item() == targets[i].item()),
            })
            idx += 1

    fp32_metrics = compute_metrics(y_true, y_fp32, num_classes=2)
    int8_metrics = compute_metrics(y_true, y_int8, num_classes=2)
    summary = {
        'split': args.split,
        'num_samples': total,
        'agreement_percent': agree / max(total, 1) * 100.0,
        'fp32_metrics': fp32_metrics,
        'int8_metrics': int8_metrics,
        'fp32_checkpoint': args.fp32_checkpoint,
        'int8_checkpoint': args.int8_checkpoint,
        'fp32_kwargs': fp32_kwargs,
        'int8_kwargs': int8_kwargs,
        'preprocess': preprocess,
    }
    save_json(summary, result_dir / 'compare_summary.json')
    with (result_dir / 'compare_predictions.csv').open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else [])
        if rows:
            writer.writeheader()
            writer.writerows(rows)

    print('=' * 78)
    print(f'FP32 Accuracy       : {fp32_metrics["accuracy"]:.4f}%')
    print(f'INT8 Accuracy       : {int8_metrics["accuracy"]:.4f}%')
    print(f'Prediction agreement: {summary["agreement_percent"]:.4f}%')
    print(f'Summary             : {result_dir / "compare_summary.json"}')
    print(f'CSV                 : {result_dir / "compare_predictions.csv"}')
    print('=' * 78)


if __name__ == '__main__':
    main()
