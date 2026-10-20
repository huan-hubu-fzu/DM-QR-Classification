from __future__ import annotations

import argparse
import sys
from pathlib import Path

import torch
import torch.nn as nn
from torch.utils.data import DataLoader
from tqdm import tqdm

# Run from project root:
# python INT8/tiny_barcode_int8/calibrate_int8_ptq.py
PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from datasets.barcode_imagefolder import build_dataloaders
from INT8.models.tiny_barcode_int8_qat import create_tiny_barcode_int8_qat
from INT8.quantization.int8_checkpoint import (
    checkpoint_brief,
    estimate_int8_parameter_size_mb,
    extract_state_dict,
    load_state_dict_report,
    model_kwargs_from_checkpoint,
)
from INT8.tiny_barcode_int8.common import compute_metrics, ensure_dir, get_device, save_json, set_seed, tqdm_console_stream


def parse_args():
    parser = argparse.ArgumentParser(description='Calibrate INT8 PTQ fake-quant baseline for tiny_barcode')
    parser.add_argument('--data-root', type=str, default='data')
    parser.add_argument('--fp32-checkpoint', type=str, default='FP32/checkpoints/fp32_teacher/fp32_teacher/best_fp32_teacher.pth')
    parser.add_argument('--ckpt-root', type=str, default='INT8/checkpoints/int8_ptq')
    parser.add_argument('--result-root', type=str, default='INT8/results/int8_ptq')
    parser.add_argument('--run-name', type=str, default='int8_ptq')

    parser.add_argument('--variant', type=str, default='tiny', choices=['tiny', 'small'])
    parser.add_argument('--activation', type=str, default='hardtanh', choices=['hardtanh', 'relu', 'relu6', 'hardswish'])
    parser.add_argument('--img-size', type=int, default=128)
    parser.add_argument('--in-chans', type=int, default=1, choices=[1, 3])
    parser.add_argument('--num-classes', type=int, default=2)
    parser.add_argument('--dropout', type=float, default=0.15)
    parser.add_argument('--head-type', type=str, default='multiscale_gap_spatial2')
    parser.add_argument('--pool-size', type=int, default=2)
    parser.add_argument('--extra-blocks', type=int, default=0)
    parser.add_argument('--head-bn', action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument('--ignore-ckpt-config', action='store_true')

    parser.add_argument('--quantize-input', action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument('--quantize-output', action=argparse.BooleanOptionalAction, default=False)
    parser.add_argument('--calib-split', type=str, default='train', choices=['train', 'val'])
    parser.add_argument('--calib-batches', type=int, default=128, help='0 means use the full selected calibration split')
    parser.add_argument('--batch-size', type=int, default=64)
    parser.add_argument('--num-workers', type=int, default=4)
    parser.add_argument('--device', type=str, default='auto')
    parser.add_argument('--seed', type=int, default=42)
    return parser.parse_args()


@torch.no_grad()
def calibrate(model, loader: DataLoader, device, max_batches: int = 0):
    model.eval()
    model.disable_fake_quant()
    model.enable_observers()
    for batch_idx, (images, _targets, _paths) in enumerate(tqdm(loader, desc='Calibrate', leave=False, file=tqdm_console_stream(), dynamic_ncols=True), start=1):
        images = images.to(device, non_blocking=True)
        model(images)
        if max_batches > 0 and batch_idx >= max_batches:
            break
    model.enable_fake_quant()
    model.disable_observers()


@torch.no_grad()
def evaluate(model, loader: DataLoader, device):
    model.eval()
    criterion = nn.CrossEntropyLoss()
    total_loss = 0.0
    total_n = 0
    y_true = []
    y_pred = []
    for images, targets, _paths in tqdm(loader, desc='Val fake-quant', leave=False, file=tqdm_console_stream(), dynamic_ncols=True):
        images = images.to(device, non_blocking=True)
        targets = targets.to(device, non_blocking=True)
        logits = model(images)
        loss = criterion(logits, targets)
        preds = logits.argmax(dim=1)
        bs = images.size(0)
        total_loss += float(loss.item()) * bs
        total_n += bs
        y_true.extend(targets.detach().cpu().tolist())
        y_pred.extend(preds.detach().cpu().tolist())
    return total_loss / max(total_n, 1), compute_metrics(y_true, y_pred, num_classes=2)


def main():
    args = parse_args()
    set_seed(args.seed)
    device = get_device(args.device)

    ckpt_path = Path(args.fp32_checkpoint)
    if not ckpt_path.exists():
        raise FileNotFoundError(f'FP32 checkpoint not found: {ckpt_path}')
    fp32_ckpt = torch.load(ckpt_path, map_location=device)
    defaults = vars(args)
    model_kwargs = model_kwargs_from_checkpoint(
        fp32_ckpt,
        defaults=defaults,
        ignore_ckpt_config=args.ignore_ckpt_config,
        quantize_input=args.quantize_input,
        quantize_output=args.quantize_output,
    )
    model = create_tiny_barcode_int8_qat(**model_kwargs).to(device)
    missing, unexpected = load_state_dict_report(model, extract_state_dict(fp32_ckpt), strict=False)

    train_loader, val_loader = build_dataloaders(
        data_root=args.data_root,
        img_size=int(model_kwargs.get('img_size', args.img_size)) if 'img_size' in model_kwargs else args.img_size,
        in_chans=int(model_kwargs['in_chans']),
        batch_size=args.batch_size,
        num_workers=args.num_workers,
        augment=False,
    )
    calib_loader = train_loader if args.calib_split == 'train' else val_loader
    calibrate(model, calib_loader, device, max_batches=args.calib_batches)
    val_loss, val_metrics = evaluate(model, val_loader, device)

    ckpt_dir = ensure_dir(Path(args.ckpt_root) / args.run_name)
    result_dir = ensure_dir(Path(args.result_root) / args.run_name)
    state = {
        'run_type': 'int8_ptq_calibrated_fakequant',
        'fp32_checkpoint': str(ckpt_path),
        'fp32_checkpoint_brief': checkpoint_brief(fp32_ckpt),
        'model_state_dict': model.state_dict(),
        'model_config': model.model_config,
        'model_kwargs': model_kwargs,
        'args': vars(args),
        'val_loss': val_loss,
        'val_metrics': val_metrics,
        'missing_keys_from_fp32_load': missing,
        'unexpected_keys_from_fp32_load': unexpected,
        'estimated_int8_param_size_mb': estimate_int8_parameter_size_mb(model),
    }
    torch.save(state, ckpt_dir / 'ptq_calibrated_int8_fakequant.pth')
    save_json({k: v for k, v in state.items() if k not in {'model_state_dict'}}, result_dir / 'ptq_metrics.json')

    print('=' * 78)
    print(f'Device              : {device}')
    print(f'FP32 checkpoint     : {ckpt_path}')
    print(f'INT8 PTQ checkpoint : {ckpt_dir / "ptq_calibrated_int8_fakequant.pth"}')
    print(f'Val loss            : {val_loss:.6f}')
    print(f'Val Accuracy        : {val_metrics["accuracy"]:.4f}%')
    print(f'Val BalancedAcc     : {val_metrics["balanced_acc"]:.4f}%')
    print(f'Estimated INT8 param size: {state["estimated_int8_param_size_mb"]:.4f} MB')
    if missing:
        print(f'Missing keys when loading FP32 into INT8 student: {len(missing)} fake-quant/observer keys expected')
    if unexpected:
        print(f'Unexpected keys: {unexpected}')
    print('=' * 78)


if __name__ == '__main__':
    main()
