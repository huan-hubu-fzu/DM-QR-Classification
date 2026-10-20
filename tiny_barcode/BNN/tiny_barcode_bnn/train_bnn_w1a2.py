from __future__ import annotations

import argparse
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Dict, List

import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import DataLoader
from tqdm import tqdm

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from importlib import import_module

from datasets.barcode_imagefolder import build_dataloaders
from FP32.models.tiny_barcode_fp32_teacher import create_tiny_barcode_fp32_teacher
from BNN.tiny_barcode_bnn.common import (
    TeeStream,
    checkpoint_brief,
    compute_metrics,
    ensure_dir,
    freeze_batchnorm,
    get_device,
    load_state_flexible,
    model_kwargs_from_checkpoint,
    prepare_run_dir,
    save_history_csv,
    save_json,
    set_seed,
    tqdm_console_stream,
)


_QAT_MODULE = None
_BASE_FACTORY = None


def _get_qat_module():
    """Import the existing project model module without assuming one fixed factory name."""
    global _QAT_MODULE
    if _QAT_MODULE is None:
        _QAT_MODULE = import_module('BNN.models.tiny_barcode_bnn_qat')
    return _QAT_MODULE


def _resolve_base_factory():
    """Resolve whatever factory/class name exists in BNN.models.tiny_barcode_bnn_qat.

    Different versions of this project used different names.  The previous script failed
    when create_tiny_barcode_bnn_qat was not exported, so this resolver keeps the W1A2
    launcher compatible with your current codebase.
    """
    global _BASE_FACTORY
    if _BASE_FACTORY is not None:
        return _BASE_FACTORY

    base = _get_qat_module()
    factory_names = (
        'create_tiny_barcode_bnn_qat',
        'tiny_barcode_bnn_mixed_int8_w1aX',
        'tiny_barcode_bnn_qat',
        'build_tiny_barcode_bnn_qat',
        'build_model',
        'create_model',
    )
    class_names = (
        'TinyBarcodeBNNMixedInt8W1AX',
        'TinyBarcodeBNNQAT',
        'TinyBarcodeBNN',
        'TinyBarcode',
    )

    for name in factory_names + class_names:
        obj = getattr(base, name, None)
        if callable(obj):
            _BASE_FACTORY = obj
            return obj

    available = ', '.join(k for k in sorted(vars(base)) if not k.startswith('_'))
    raise ImportError(
        'Cannot find a compatible model factory/class in BNN.models.tiny_barcode_bnn_qat. '
        f'Tried: {factory_names + class_names}. Available public names: {available}'
    )


def create_tiny_barcode_bnn_qat(**kwargs):
    """Compatibility shim used by the training/testing code below."""
    return _resolve_base_factory()(**kwargs)


def estimate_mixed_precision_size_mb(model) -> float:
    """Use the project estimator when present; otherwise fall back to tensor storage size.

    The fallback is only for logging, so it should never block training/testing.
    """
    base = _get_qat_module()
    estimator = getattr(base, 'estimate_mixed_precision_size_mb', None)
    if callable(estimator):
        try:
            return float(estimator(model))
        except Exception:
            pass

    total_bits = 0
    for tensor in model.state_dict().values():
        if not torch.is_tensor(tensor):
            continue
        if tensor.dtype in (torch.int8, torch.uint8, torch.bool):
            bits = 8 if tensor.dtype != torch.bool else 1
        elif tensor.dtype in (torch.float16, torch.bfloat16):
            bits = 16
        elif tensor.dtype in (torch.int32, torch.float32):
            bits = 32
        elif tensor.dtype in (torch.int64, torch.float64):
            bits = 64
        else:
            bits = 32
        total_bits += int(tensor.numel()) * bits
    return total_bits / 8.0 / 1024.0 / 1024.0

try:
    from FP32.tiny_barcode_fp32_teacher.train_fp32_teacher import apply_real_capture_batch_augment
except Exception:
    apply_real_capture_batch_augment = None


def load_checkpoint(path: Path, device):
    try:
        return torch.load(path, map_location=device, weights_only=False)
    except TypeError:
        return torch.load(path, map_location=device)


def train_one_epoch(model, teacher, loader: DataLoader, optimizer, device, args, bn_frozen: bool):
    model.train()
    if bn_frozen:
        freeze_batchnorm(model)
    if teacher is not None:
        teacher.eval()

    total_loss = total_ce = total_kd = 0.0
    n = 0
    y_true: List[int] = []
    y_pred: List[int] = []
    pbar = tqdm(loader, desc='Train', leave=False, file=tqdm_console_stream(), dynamic_ncols=True)
    for images, targets, _paths in pbar:
        images = images.to(device, non_blocking=True)
        targets = targets.to(device, non_blocking=True)
        if args.real_capture_augment and apply_real_capture_batch_augment is not None:
            images = apply_real_capture_batch_augment(images, strength=args.capture_aug_strength)

        optimizer.zero_grad(set_to_none=True)
        student_logits = model(images)
        ce_loss = F.cross_entropy(student_logits, targets, label_smoothing=args.label_smoothing)
        kd_loss = torch.tensor(0.0, device=device)
        if teacher is not None and args.use_kd and args.kd_alpha > 0:
            with torch.no_grad():
                teacher_logits = teacher(images)
            t = float(args.kd_temperature)
            kd_loss = F.kl_div(
                F.log_softmax(student_logits / t, dim=1),
                F.softmax(teacher_logits / t, dim=1),
                reduction='batchmean',
            ) * (t * t)
            loss = (1.0 - args.kd_alpha) * ce_loss + args.kd_alpha * kd_loss
        else:
            loss = ce_loss

        loss.backward()
        if args.grad_clip > 0:
            torch.nn.utils.clip_grad_norm_(model.parameters(), args.grad_clip)
        optimizer.step()

        bs = images.size(0)
        total_loss += float(loss.item()) * bs
        total_ce += float(ce_loss.item()) * bs
        total_kd += float(kd_loss.item()) * bs
        n += bs
        preds = student_logits.argmax(dim=1)
        y_true.extend(targets.detach().cpu().tolist())
        y_pred.extend(preds.detach().cpu().tolist())
        pbar.set_postfix(loss=f'{total_loss / max(n, 1):.4f}')

    return total_loss / max(n, 1), total_ce / max(n, 1), total_kd / max(n, 1), compute_metrics(y_true, y_pred, 2)


@torch.no_grad()
def evaluate(model, loader: DataLoader, device):
    model.eval()
    criterion = nn.CrossEntropyLoss()
    total_loss = 0.0
    n = 0
    y_true: List[int] = []
    y_pred: List[int] = []
    pbar = tqdm(loader, desc='Val', leave=False, file=tqdm_console_stream(), dynamic_ncols=True)
    for images, targets, _paths in pbar:
        images = images.to(device, non_blocking=True)
        targets = targets.to(device, non_blocking=True)
        logits = model(images)
        loss = criterion(logits, targets)
        bs = images.size(0)
        total_loss += float(loss.item()) * bs
        n += bs
        preds = logits.argmax(dim=1)
        y_true.extend(targets.detach().cpu().tolist())
        y_pred.extend(preds.detach().cpu().tolist())
        pbar.set_postfix(loss=f'{total_loss / max(n, 1):.4f}')
    return total_loss / max(n, 1), compute_metrics(y_true, y_pred, 2)


def parse_args():
    parser = argparse.ArgumentParser(description='Train W1A2 mixed INT8+BNN tiny_barcode QAT')
    parser.add_argument('--data-root', type=str, default='data')
    parser.add_argument('--ckpt-root', type=str, default='BNN/checkpoints/bnn_w1a2')
    parser.add_argument('--exp-root', type=str, default='BNN/experiments/bnn_w1a2')
    parser.add_argument('--run-name', type=str, default=None)
    parser.add_argument('--latest-run-name', type=str, default='bnn_w1a2')

    parser.add_argument('--fp32-teacher-checkpoint', type=str, default='FP32/checkpoints/fp32_teacher/fp32_teacher/best_fp32_teacher.pth')
    parser.add_argument('--init-checkpoint', type=str, default='BNN/checkpoints/bnn_w1a4/bnn_w1a4/best_bnn_qat.pth', help='Prefer the W1A4 checkpoint for W1A2 fine-tuning. If missing, fall back to FP32 teacher.')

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
    parser.add_argument('--use-residual', action=argparse.BooleanOptionalAction, default=False)

    parser.add_argument('--binary-target-layers', type=str, default='default', help='default means stage2.1,stage2.2,stage3.1. Example: stage2.1,stage2.2,stage3.1,stage1.1')
    parser.add_argument('--activation-bits', type=int, default=2, choices=[1, 2, 4, 8], help='8=W1A8, 4=W1A4, 2=W1A2, 1=W1A1 on binary target layers')
    parser.add_argument('--quantize-input', action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument('--quantize-output', action=argparse.BooleanOptionalAction, default=False)
    parser.add_argument('--binary-weight-scale', action=argparse.BooleanOptionalAction, default=True)

    parser.add_argument('--epochs', type=int, default=40)
    parser.add_argument('--batch-size', type=int, default=64)
    parser.add_argument('--num-workers', type=int, default=4)
    parser.add_argument('--lr', type=float, default=1e-6)
    parser.add_argument('--weight-decay', type=float, default=1e-5)
    parser.add_argument('--label-smoothing', type=float, default=0.02)
    parser.add_argument('--augment', action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument('--real-capture-augment', action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument('--capture-aug-strength', type=float, default=0.85)
    parser.add_argument('--use-kd', action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument('--kd-alpha', type=float, default=0.30)
    parser.add_argument('--kd-temperature', type=float, default=2.0)
    parser.add_argument('--freeze-bn-after', type=int, default=1)
    parser.add_argument('--freeze-observer-after', type=int, default=10)
    parser.add_argument('--grad-clip', type=float, default=1.0)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--device', type=str, default='auto')
    return parser.parse_args()


def make_bnn_kwargs(args, init_ckpt: Dict | None) -> Dict:
    defaults = {
        'variant': args.variant,
        'in_chans': args.in_chans,
        'num_classes': args.num_classes,
        'activation': args.activation,
        'dropout': args.dropout,
        'pool_size': args.pool_size,
        'extra_blocks': args.extra_blocks,
        'head_type': args.head_type,
        'head_bn': args.head_bn,
        'use_residual': args.use_residual,
        'binary_target_layers': args.binary_target_layers,
        'activation_bits': args.activation_bits,
        'quantize_input': args.quantize_input,
        'quantize_output': args.quantize_output,
        'binary_weight_scale': args.binary_weight_scale,
    }
    if isinstance(init_ckpt, dict):
        base = model_kwargs_from_checkpoint(init_ckpt, defaults)
    else:
        base = defaults
    # BNN control args must always come from this run, not from old INT8 checkpoint.
    base.update({
        'binary_target_layers': args.binary_target_layers,
        'activation_bits': args.activation_bits,
        'quantize_input': args.quantize_input,
        'quantize_output': args.quantize_output,
        'binary_weight_scale': args.binary_weight_scale,
    })
    return base


def run_training(args, device, ckpt_dir: Path, exp_dir: Path):
    set_seed(args.seed)
    init_path = Path(args.init_checkpoint)
    teacher_path = Path(args.fp32_teacher_checkpoint)
    if init_path.exists():
        init_ckpt = load_checkpoint(init_path, device)
        init_source = init_path
    else:
        init_ckpt = load_checkpoint(teacher_path, device)
        init_source = teacher_path

    bnn_kwargs = make_bnn_kwargs(args, init_ckpt)
    model = create_tiny_barcode_bnn_qat(**bnn_kwargs).to(device)
    load_result = load_state_flexible(model, init_ckpt, strict=False)
    missing = list(getattr(load_result, 'missing_keys', []))
    unexpected = list(getattr(load_result, 'unexpected_keys', []))

    # FP32 teacher is only used for logits distillation; it is never exported/deployed.
    teacher = None
    if args.use_kd and teacher_path.exists():
        teacher_ckpt = load_checkpoint(teacher_path, device)
        teacher_kwargs = model_kwargs_from_checkpoint(teacher_ckpt, bnn_kwargs)
        teacher_kwargs = {k: teacher_kwargs[k] for k in ['variant', 'in_chans', 'num_classes', 'activation', 'dropout', 'pool_size', 'extra_blocks', 'head_type', 'head_bn', 'use_residual']}
        teacher = create_tiny_barcode_fp32_teacher(**teacher_kwargs).to(device)
        load_state_flexible(teacher, teacher_ckpt, strict=False)
        teacher.eval()
        for p in teacher.parameters():
            p.requires_grad_(False)

    train_loader, val_loader = build_dataloaders(
        args.data_root,
        img_size=args.img_size,
        in_chans=bnn_kwargs['in_chans'],
        batch_size=args.batch_size,
        num_workers=args.num_workers,
        augment=args.augment,
    )

    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(args.epochs, 1))

    best_score = -1.0
    best_epoch = 0
    best_val_loss = float('inf')
    best_val_metrics = None
    history: List[Dict] = []

    print('=' * 78)
    print(f'Device                 : {device}')
    print(f'Run name               : {args.latest_run_name if args.run_name is None else args.run_name}')
    print(f'Init checkpoint        : {init_source}')
    print(f'FP32 teacher checkpoint: {teacher_path}')
    print(f'Checkpoint dir         : {ckpt_dir}')
    print(f'Experiment dir         : {exp_dir}')
    print(f'Model kwargs           : {bnn_kwargs}')
    print(f'Binary target layers   : {model.binary_target_layers}')
    print(f'Activation bits        : {args.activation_bits}')
    print(f'Estimated mixed size   : {estimate_mixed_precision_size_mb(model):.4f} MB')
    print(f'Missing keys           : {len(missing)} expected new BNN/fake-quant keys')
    print(f'Unexpected keys        : {len(unexpected)} old INT8/observer keys ignored')
    print('=' * 78)

    for epoch in range(1, args.epochs + 1):
        observers_enabled = epoch <= args.freeze_observer_after
        bn_frozen = epoch > args.freeze_bn_after
        if observers_enabled:
            model.enable_observers()
        else:
            model.disable_observers()
        model.enable_fake_quant()

        lr_now = optimizer.param_groups[0]['lr']
        print('')
        print('=' * 78)
        print(f'Epoch {epoch:03d}/{args.epochs} | LR {lr_now:.6e} | observers={observers_enabled} | bn_frozen={bn_frozen}')
        print('-' * 78)
        train_loss, train_ce, train_kd, train_metrics = train_one_epoch(model, teacher, train_loader, optimizer, device, args, bn_frozen)
        val_loss, val_metrics = evaluate(model, val_loader, device)
        scheduler.step()

        score = float(val_metrics['balanced_acc'])
        is_best = score > best_score or (abs(score - best_score) < 1e-12 and val_loss < best_val_loss)
        if is_best:
            best_score = score
            best_epoch = epoch
            best_val_loss = val_loss
            best_val_metrics = val_metrics
            torch.save({
                'epoch': epoch,
                'run_name': args.latest_run_name if args.run_name is None else args.run_name,
                'model_state_dict': model.state_dict(),
                'optimizer_state_dict': optimizer.state_dict(),
                'val_loss': val_loss,
                'val_metrics': val_metrics,
                'train_loss': train_loss,
                'train_metrics': train_metrics,
                'model_config': model.model_config,
                'bnn_config': {
                    'binary_target_layers': list(model.binary_target_layers),
                    'activation_bits': args.activation_bits,
                    'init_checkpoint': str(init_source),
                    'fp32_teacher_checkpoint': str(teacher_path),
                },
                'args': vars(args),
            }, ckpt_dir / 'best_bnn_qat.pth')

        torch.save({
            'epoch': epoch,
            'run_name': args.latest_run_name if args.run_name is None else args.run_name,
            'model_state_dict': model.state_dict(),
            'optimizer_state_dict': optimizer.state_dict(),
            'val_loss': val_loss,
            'val_metrics': val_metrics,
            'train_loss': train_loss,
            'train_metrics': train_metrics,
            'model_config': model.model_config,
            'bnn_config': {
                'binary_target_layers': list(model.binary_target_layers),
                'activation_bits': args.activation_bits,
                'init_checkpoint': str(init_source),
                'fp32_teacher_checkpoint': str(teacher_path),
            },
            'args': vars(args),
        }, ckpt_dir / 'last_bnn_qat.pth')

        row = {
            'epoch': epoch,
            'lr': lr_now,
            'observers_enabled': observers_enabled,
            'bn_frozen': bn_frozen,
            'train_loss': train_loss,
            'train_ce': train_ce,
            'train_kd': train_kd,
            'train_acc': train_metrics['accuracy'],
            'train_balanced_acc': train_metrics['balanced_acc'],
            'val_loss': val_loss,
            'val_acc': val_metrics['accuracy'],
            'val_balanced_acc': val_metrics['balanced_acc'],
            'is_best': is_best,
        }
        history.append(row)
        save_history_csv(history, exp_dir / 'history.csv')

        print(f'Train Loss      : {train_loss:.6f} | CE {train_ce:.6f} | KD {train_kd:.6f}')
        print(f'Train Accuracy  : {train_metrics["accuracy"]:.4f}% | BalancedAcc {train_metrics["balanced_acc"]:.4f}%')
        print(f'Val Loss        : {val_loss:.6f}')
        print(f'Val Accuracy    : {val_metrics["accuracy"]:.4f}% | BalancedAcc {val_metrics["balanced_acc"]:.4f}%')
        print(f'Best            : epoch {best_epoch}, Val BalancedAcc {best_score:.4f}%')
        print('=' * 78)

    save_json({
        'best_epoch': best_epoch,
        'best_val_loss': best_val_loss,
        'best_val_metrics': best_val_metrics,
        'model_config': model.model_config,
        'estimated_mixed_precision_size_mb': estimate_mixed_precision_size_mb(model),
    }, exp_dir / 'summary.json')
    print(f'Done. Best epoch: {best_epoch}, best Val BalancedAcc: {best_score:.4f}%')
    print(f'Best checkpoint: {ckpt_dir / "best_bnn_qat.pth"}')


def main():
    args = parse_args()
    device = get_device(args.device)
    run_name = args.latest_run_name if args.run_name is None else args.run_name
    ckpt_dir, ckpt_archived = prepare_run_dir(args.ckpt_root, run_name)
    exp_dir, exp_archived = prepare_run_dir(args.exp_root, run_name)
    log_path = exp_dir / 'train_log.txt'
    with log_path.open('w', encoding='utf-8') as log_file:
        tee_stdout = TeeStream(sys.stdout, log_file)
        tee_stderr = TeeStream(sys.stderr, log_file)
        with redirect_stdout(tee_stdout), redirect_stderr(tee_stderr):
            if ckpt_archived:
                print(f'Archived previous checkpoint dir: {ckpt_archived}')
            if exp_archived:
                print(f'Archived previous experiment dir: {exp_archived}')
            run_training(args, device, ckpt_dir, exp_dir)


if __name__ == '__main__':
    main()
