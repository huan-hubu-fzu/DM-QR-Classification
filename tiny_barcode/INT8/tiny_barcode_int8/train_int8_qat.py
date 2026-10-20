from __future__ import annotations

import argparse
from contextlib import redirect_stderr, redirect_stdout
import shutil
import sys
import time
from pathlib import Path
from typing import Dict, List

import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import DataLoader
from tqdm import tqdm

# Run from project root:
# python INT8/tiny_barcode_int8/train_int8_qat.py
PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from datasets.barcode_imagefolder import build_dataloaders
from FP32.models.tiny_barcode_fp32_teacher import create_tiny_barcode_fp32_teacher
from INT8.models.tiny_barcode_int8_qat import create_tiny_barcode_int8_qat
from INT8.quantization.int8_checkpoint import (
    checkpoint_brief,
    estimate_int8_parameter_size_mb,
    extract_state_dict,
    load_state_dict_report,
    model_kwargs_from_checkpoint,
)
from INT8.tiny_barcode_int8.common import (
    TeeStream,
    compute_metrics,
    ensure_dir,
    get_device,
    save_history_csv,
    save_json,
    set_seed,
    tqdm_console_stream,
)


def parse_args():
    parser = argparse.ArgumentParser(description='Train INT8 QAT tiny barcode student')
    parser.add_argument('--data-root', type=str, default='data')
    parser.add_argument('--fp32-checkpoint', type=str, default='FP32/checkpoints/fp32_teacher/fp32_teacher/best_fp32_teacher.pth')
    parser.add_argument('--ckpt-root', type=str, default='INT8/checkpoints/int8_qat')
    parser.add_argument('--exp-root', type=str, default='INT8/experiments/int8_qat')
    parser.add_argument('--run-name', type=str, default=None)
    parser.add_argument('--latest-run-name', type=str, default='int8_qat')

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
    parser.add_argument('--epochs', type=int, default=30)
    parser.add_argument('--batch-size', type=int, default=64)
    parser.add_argument('--num-workers', type=int, default=4)
    parser.add_argument('--lr', type=float, default=1e-5)
    parser.add_argument('--weight-decay', type=float, default=1e-5)
    parser.add_argument('--label-smoothing', type=float, default=0.0)
    parser.add_argument('--augment', action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--device', type=str, default='auto')
    parser.add_argument('--save-every', type=int, default=0)

    parser.add_argument('--warmup-calib-batches', type=int, default=64, help='Initialize activation observers before QAT. 0 disables warmup calibration.')
    parser.add_argument('--freeze-bn-after', type=int, default=3, help='Freeze BN starting after this epoch. 0 freezes from epoch 1.')
    parser.add_argument('--freeze-observer-after', type=int, default=10, help='Freeze observers starting after this epoch. 0 freezes after warmup.')
    parser.add_argument('--use-kd', action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument('--kd-alpha', type=float, default=0.2, help='KD loss weight. Total loss=(1-alpha)*CE+alpha*KD')
    parser.add_argument('--kd-temperature', type=float, default=2.0)
    return parser.parse_args()


def _next_archive_run_name(base_name: str, roots: List[Path]) -> str:
    timestamp = time.strftime('%Y%m%d_%H%M%S')
    archive_name = f'{base_name}_{timestamp}'
    suffix = 1
    while any((root / archive_name).exists() for root in roots):
        archive_name = f'{base_name}_{timestamp}_{suffix:02d}'
        suffix += 1
    return archive_name


def archive_existing_run(ckpt_root: Path, exp_root: Path, run_name: str) -> Dict[str, Dict[str, str] | None]:
    if not any((root / run_name).exists() for root in (ckpt_root, exp_root)):
        return {}
    archive_name = _next_archive_run_name(run_name, [ckpt_root, exp_root])
    archived: Dict[str, Dict[str, str] | None] = {}
    for key, root in {'checkpoint': ckpt_root, 'experiment': exp_root}.items():
        active = root / run_name
        if active.exists():
            archive = root / archive_name
            shutil.move(str(active), str(archive))
            archived[key] = {'from': str(active), 'to': str(archive)}
        else:
            archived[key] = None
    return archived


@torch.no_grad()
def warmup_calibration(model, loader: DataLoader, device, max_batches: int) -> None:
    if max_batches <= 0:
        return
    model.eval()
    model.disable_fake_quant()
    model.enable_observers()
    for batch_idx, (images, _targets, _paths) in enumerate(tqdm(loader, desc='Observer warmup', leave=False, file=tqdm_console_stream(), dynamic_ncols=True), start=1):
        images = images.to(device, non_blocking=True)
        model(images)
        if batch_idx >= max_batches:
            break
    model.enable_fake_quant()
    model.enable_observers()


def kd_loss_fn(student_logits: torch.Tensor, teacher_logits: torch.Tensor, temperature: float) -> torch.Tensor:
    t = float(temperature)
    return F.kl_div(
        F.log_softmax(student_logits / t, dim=1),
        F.softmax(teacher_logits / t, dim=1),
        reduction='batchmean',
    ) * (t * t)


def train_one_epoch(
    model,
    teacher,
    loader: DataLoader,
    ce_criterion,
    optimizer,
    device,
    kd_alpha: float,
    kd_temperature: float,
    bn_frozen: bool = False,
):
    model.train()
    if bn_frozen:
        model.freeze_bn()
    if teacher is not None:
        teacher.eval()
    total_loss = 0.0
    total_ce = 0.0
    total_kd = 0.0
    n = 0
    y_true = []
    y_pred = []

    for images, targets, _paths in tqdm(loader, desc='Train QAT', leave=False, file=tqdm_console_stream(), dynamic_ncols=True):
        images = images.to(device, non_blocking=True)
        targets = targets.to(device, non_blocking=True)
        optimizer.zero_grad(set_to_none=True)
        student_logits = model(images)
        ce_loss = ce_criterion(student_logits, targets)
        if teacher is not None and kd_alpha > 0:
            with torch.no_grad():
                teacher_logits = teacher(images)
            kd_loss = kd_loss_fn(student_logits, teacher_logits, kd_temperature)
            loss = (1.0 - kd_alpha) * ce_loss + kd_alpha * kd_loss
        else:
            kd_loss = torch.zeros((), device=device)
            loss = ce_loss
        loss.backward()
        optimizer.step()

        bs = images.size(0)
        total_loss += float(loss.item()) * bs
        total_ce += float(ce_loss.item()) * bs
        total_kd += float(kd_loss.item()) * bs
        n += bs
        preds = student_logits.argmax(dim=1)
        y_true.extend(targets.detach().cpu().tolist())
        y_pred.extend(preds.detach().cpu().tolist())

    return {
        'loss': total_loss / max(n, 1),
        'ce_loss': total_ce / max(n, 1),
        'kd_loss': total_kd / max(n, 1),
        'metrics': compute_metrics(y_true, y_pred, num_classes=2),
    }


@torch.no_grad()
def evaluate(model, loader: DataLoader, criterion, device):
    model.eval()
    total_loss = 0.0
    n = 0
    y_true = []
    y_pred = []
    for images, targets, _paths in tqdm(loader, desc='Val QAT', leave=False, file=tqdm_console_stream(), dynamic_ncols=True):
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
    return total_loss / max(n, 1), compute_metrics(y_true, y_pred, num_classes=2)


def print_epoch(epoch, args, train_info, val_loss, val_metrics, best_epoch, best_score, lr, observers_enabled: bool, bn_frozen: bool):
    print('')
    print('=' * 78)
    print(f'Epoch {epoch:03d}/{args.epochs} | LR {lr:.6e} | observers={observers_enabled} | bn_frozen={bn_frozen}')
    print('-' * 78)
    print(f'Train Loss      : {train_info["loss"]:.6f} | CE {train_info["ce_loss"]:.6f} | KD {train_info["kd_loss"]:.6f}')
    print(f'Train Accuracy  : {train_info["metrics"]["accuracy"]:.4f}% | BalancedAcc {train_info["metrics"]["balanced_acc"]:.4f}%')
    print(f'Val Loss        : {val_loss:.6f}')
    print(f'Val Accuracy    : {val_metrics["accuracy"]:.4f}% | BalancedAcc {val_metrics["balanced_acc"]:.4f}%')
    print(f'Best            : epoch {best_epoch}, Val BalancedAcc {best_score:.4f}%')
    print('=' * 78)


def run_training(args, device, run_name: str, ckpt_dir: Path, exp_dir: Path, log_path: Path, archived_run):
    fp32_path = Path(args.fp32_checkpoint)
    if not fp32_path.exists():
        raise FileNotFoundError(f'FP32 checkpoint not found: {fp32_path}')
    fp32_ckpt = torch.load(fp32_path, map_location=device)
    defaults = vars(args)
    model_kwargs = model_kwargs_from_checkpoint(
        fp32_ckpt,
        defaults=defaults,
        ignore_ckpt_config=args.ignore_ckpt_config,
        quantize_input=args.quantize_input,
        quantize_output=args.quantize_output,
    )

    train_loader, val_loader = build_dataloaders(
        data_root=args.data_root,
        img_size=args.img_size,
        in_chans=int(model_kwargs['in_chans']),
        batch_size=args.batch_size,
        num_workers=args.num_workers,
        augment=args.augment,
    )

    model = create_tiny_barcode_int8_qat(**model_kwargs).to(device)
    missing, unexpected = load_state_dict_report(model, extract_state_dict(fp32_ckpt), strict=False)

    teacher = None
    if args.use_kd:
        teacher_kwargs = dict(model_kwargs)
        teacher_kwargs.pop('quantize_input', None)
        teacher_kwargs.pop('quantize_output', None)
        teacher = create_tiny_barcode_fp32_teacher(**teacher_kwargs).to(device)
        teacher_missing, teacher_unexpected = load_state_dict_report(teacher, extract_state_dict(fp32_ckpt), strict=True)
        teacher.eval()
        for p in teacher.parameters():
            p.requires_grad_(False)
    else:
        teacher_missing, teacher_unexpected = [], []

    save_json(vars(args) | {'run_name': run_name, 'archived_previous_run': archived_run or {}, 'model_kwargs': model_kwargs}, exp_dir / 'config.json')
    print(f'Device           : {device}')
    print(f'Run name         : {run_name}')
    print(f'FP32 checkpoint  : {fp32_path}')
    print(f'Checkpoint dir   : {ckpt_dir}')
    print(f'Experiment dir   : {exp_dir}')
    print(f'Log path         : {log_path}')
    print(f'Model kwargs     : {model_kwargs}')
    print(f'Estimated deploy INT8 param size: {estimate_int8_parameter_size_mb(model):.4f} MB')
    print(f'FP32->INT8 missing keys: {len(missing)} fake-quant/observer keys expected')
    if unexpected:
        print(f'FP32->INT8 unexpected keys: {unexpected}')
    if teacher_missing or teacher_unexpected:
        print(f'Teacher load missing={teacher_missing}, unexpected={teacher_unexpected}')

    warmup_calibration(model, train_loader, device, max_batches=args.warmup_calib_batches)

    ce_criterion = nn.CrossEntropyLoss(label_smoothing=args.label_smoothing)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=args.epochs)

    best_score = -1.0
    best_epoch = -1
    history: List[Dict] = []

    for epoch in range(1, args.epochs + 1):
        observers_enabled = not (args.freeze_observer_after >= 0 and epoch > args.freeze_observer_after)
        bn_frozen = bool(args.freeze_bn_after >= 0 and epoch > args.freeze_bn_after)
        if observers_enabled:
            model.enable_observers()
        else:
            model.disable_observers()
        model.enable_fake_quant()
        if bn_frozen:
            model.freeze_bn()

        start = time.time()
        train_info = train_one_epoch(
            model=model,
            teacher=teacher,
            loader=train_loader,
            ce_criterion=ce_criterion,
            optimizer=optimizer,
            device=device,
            kd_alpha=float(args.kd_alpha) if args.use_kd else 0.0,
            kd_temperature=args.kd_temperature,
            bn_frozen=bn_frozen,
        )
        # Make sure BN stays frozen during validation once requested.
        if bn_frozen:
            model.freeze_bn()
        model.disable_observers()
        model.enable_fake_quant()
        val_loss, val_metrics = evaluate(model, val_loader, ce_criterion, device)
        scheduler.step()
        lr_now = optimizer.param_groups[0]['lr']

        score = float(val_metrics['balanced_acc'])
        row = {
            'epoch': epoch,
            'lr': lr_now,
            'observers_enabled': observers_enabled,
            'bn_frozen': bn_frozen,
            'train_loss': train_info['loss'],
            'train_ce_loss': train_info['ce_loss'],
            'train_kd_loss': train_info['kd_loss'],
            'train_accuracy': train_info['metrics']['accuracy'],
            'train_balanced_acc': train_info['metrics']['balanced_acc'],
            'val_loss': val_loss,
            'val_accuracy': val_metrics['accuracy'],
            'val_balanced_acc': val_metrics['balanced_acc'],
            'val_precision': val_metrics['precision'],
            'val_recall': val_metrics['recall'],
            'val_f1': val_metrics['f1'],
            'seconds': time.time() - start,
        }
        history.append(row)

        state = {
            'epoch': epoch,
            'run_name': run_name,
            'run_type': 'int8_qat_fakequant',
            'model_state_dict': model.state_dict(),
            'optimizer_state_dict': optimizer.state_dict(),
            'scheduler_state_dict': scheduler.state_dict(),
            'args': vars(args),
            'model_config': model.model_config,
            'model_kwargs': model_kwargs,
            'fp32_checkpoint': str(fp32_path),
            'fp32_checkpoint_brief': checkpoint_brief(fp32_ckpt),
            'val_loss': val_loss,
            'val_metrics': val_metrics,
            'train_info': train_info,
            'estimated_int8_param_size_mb': estimate_int8_parameter_size_mb(model),
        }
        if score > best_score:
            best_score = score
            best_epoch = epoch
            torch.save(state, ckpt_dir / 'best_int8_qat.pth')
            save_json({'best_epoch': best_epoch, 'best_score': best_score, 'val_loss': val_loss, 'val_metrics': val_metrics}, exp_dir / 'best_metrics.json')
        if args.save_every > 0 and epoch % args.save_every == 0:
            torch.save(state, ckpt_dir / f'epoch_{epoch:03d}.pth')
        torch.save(state, ckpt_dir / 'last_int8_qat.pth')
        save_json(history, exp_dir / 'history.json')
        save_history_csv(history, exp_dir / 'history.csv')
        print_epoch(epoch, args, train_info, val_loss, val_metrics, best_epoch, best_score, lr_now, observers_enabled, bn_frozen)

    print(f'Done. Best epoch: {best_epoch}, best Val BalancedAcc: {best_score:.4f}%')
    print(f'Best checkpoint: {ckpt_dir / "best_int8_qat.pth"}')


def main():
    args = parse_args()
    set_seed(args.seed)
    device = get_device(args.device)
    run_name = args.latest_run_name if args.run_name is None else args.run_name
    ckpt_root = Path(args.ckpt_root)
    exp_root = Path(args.exp_root)
    archived = archive_existing_run(ckpt_root, exp_root, run_name)
    ckpt_dir = ensure_dir(ckpt_root / run_name)
    exp_dir = ensure_dir(exp_root / run_name)
    log_path = exp_dir / 'train_log.txt'

    with log_path.open('w', encoding='utf-8') as log_file:
        tee_stdout = TeeStream(sys.stdout, log_file)
        tee_stderr = TeeStream(sys.stderr, log_file)
        with redirect_stdout(tee_stdout), redirect_stderr(tee_stderr):
            try:
                run_training(args, device, run_name, ckpt_dir, exp_dir, log_path, archived)
            except Exception:
                import traceback

                traceback.print_exc()
                raise


if __name__ == '__main__':
    main()
