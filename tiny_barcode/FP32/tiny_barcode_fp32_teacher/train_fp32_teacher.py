from __future__ import annotations

import argparse
import shutil
from contextlib import redirect_stderr, redirect_stdout
import sys
import time
from pathlib import Path
from typing import Dict, List

import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import DataLoader
from tqdm import tqdm

# Make imports work when running from tiny_barcode root:
# python FP32/tiny_barcode_fp32_teacher/train_fp32_teacher.py
PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from datasets.barcode_imagefolder import build_dataloaders
from FP32.models.tiny_barcode_fp32_teacher import create_tiny_barcode_fp32_teacher
from utils.metrics import classification_metrics, format_metrics
from utils.train_utils import (
    count_parameters,
    ensure_dir,
    fp32_model_size_mb,
    get_device,
    load_state_dict_flexible,
    now_run_name,
    save_history_csv,
    save_json,
    set_seed,
)


class TeeStream:
    """Write terminal output to both console and a log file."""

    def __init__(self, *streams) -> None:
        self.streams = streams

    def write(self, data):
        for stream in self.streams:
            stream.write(data)
            stream.flush()
        return len(data)

    def flush(self) -> None:
        for stream in self.streams:
            stream.flush()

    def isatty(self) -> bool:
        return any(getattr(stream, 'isatty', lambda: False)() for stream in self.streams)


def tqdm_console_stream():
    """Return the real console stream for tqdm, bypassing train_log.txt tee."""
    return getattr(sys, '__stderr__', None) or sys.stderr



def _mix_by_sample_mask(x: torch.Tensor, aug: torch.Tensor, probability: float) -> torch.Tensor:
    """Mix original/augmented tensors with one Bernoulli decision per sample."""

    if probability <= 0:
        return x
    if probability >= 1:
        return aug
    mask = (torch.rand(x.size(0), 1, 1, 1, device=x.device) < probability).to(dtype=x.dtype)
    return aug * mask + x * (1.0 - mask)


def apply_real_capture_batch_augment(images: torch.Tensor, strength: float = 1.0) -> torch.Tensor:
    """Training-only tensor augmentation for real barcode capture conditions.

    This operates after the dataloader has produced normalized tensors, so it does not depend on
    the implementation details of datasets.barcode_imagefolder.  It is deliberately limited to
    camera-like perturbations: small affine jitter, brightness/contrast shift, slight blur, light
    sensor noise and very small occlusion.  It introduces no inference-time operators and therefore
    does not affect the FPGA deployment graph.
    """

    if strength <= 0:
        return images

    x = images
    s = float(max(0.0, min(strength, 2.0)))
    n, c, h, w = x.shape
    dtype = x.dtype
    device = x.device

    # Mild affine jitter: tiny rotation/translation to cover hand-held camera alignment drift.
    max_angle = 5.0 * s
    max_shift = 0.035 * s
    angles = (torch.rand(n, device=device, dtype=dtype) * 2.0 - 1.0) * (max_angle * 3.141592653589793 / 180.0)
    cos_a = torch.cos(angles)
    sin_a = torch.sin(angles)
    tx = (torch.rand(n, device=device, dtype=dtype) * 2.0 - 1.0) * max_shift
    ty = (torch.rand(n, device=device, dtype=dtype) * 2.0 - 1.0) * max_shift
    theta = torch.zeros(n, 2, 3, device=device, dtype=dtype)
    theta[:, 0, 0] = cos_a
    theta[:, 0, 1] = -sin_a
    theta[:, 1, 0] = sin_a
    theta[:, 1, 1] = cos_a
    theta[:, 0, 2] = tx
    theta[:, 1, 2] = ty
    grid = F.affine_grid(theta, x.size(), align_corners=False)
    aug = F.grid_sample(x, grid, mode='bilinear', padding_mode='border', align_corners=False)
    x = _mix_by_sample_mask(x, aug, probability=0.35)

    # Contrast and brightness jitter.  For the default [-1, 1] normalization, these magnitudes are mild.
    mean = x.mean(dim=(2, 3), keepdim=True)
    contrast = 1.0 + (torch.rand(n, 1, 1, 1, device=device, dtype=dtype) * 2.0 - 1.0) * (0.22 * s)
    aug = (x - mean) * contrast + mean
    x = _mix_by_sample_mask(x, aug, probability=0.65)

    brightness = (torch.rand(n, 1, 1, 1, device=device, dtype=dtype) * 2.0 - 1.0) * (0.16 * s)
    x = _mix_by_sample_mask(x, x + brightness, probability=0.55)

    # Slight blur, simulating focus/motion softness.  Same depthwise kernel for all channels.
    kernel_1d = torch.tensor([1.0, 2.0, 1.0], device=device, dtype=dtype)
    kernel_2d = (kernel_1d[:, None] @ kernel_1d[None, :])
    kernel_2d = (kernel_2d / kernel_2d.sum()).view(1, 1, 3, 3).repeat(c, 1, 1, 1)
    blurred = F.conv2d(x, kernel_2d, padding=1, groups=c)
    x = _mix_by_sample_mask(x, blurred, probability=0.22)

    # Light sensor/JPEG-like noise.  Kept small because barcode texture itself is discriminative.
    noise = torch.randn_like(x) * (0.035 * s)
    x = _mix_by_sample_mask(x, x + noise, probability=0.35)

    # Very small random erasing: cover tiny dirt/glare/print defects without destroying the code structure.
    erase_prob = 0.12
    max_frac = 0.055 * s
    if max_frac > 0:
        for i in range(n):
            if torch.rand((), device=device) >= erase_prob:
                continue
            erase_h = max(1, int(h * float(torch.empty((), device=device).uniform_(0.025, max_frac).item())))
            erase_w = max(1, int(w * float(torch.empty((), device=device).uniform_(0.025, max_frac).item())))
            y0 = int(torch.randint(0, max(h - erase_h + 1, 1), (), device=device).item())
            x0 = int(torch.randint(0, max(w - erase_w + 1, 1), (), device=device).item())
            fill = x[i].mean(dim=(1, 2), keepdim=True)
            x[i, :, y0:y0 + erase_h, x0:x0 + erase_w] = fill

    return x.clamp(-1.0, 1.0)

def train_one_epoch(model, loader: DataLoader, criterion, optimizer, device, batch_augment=None):
    model.train()
    total_loss = 0.0
    n = 0
    all_targets = []
    all_preds = []

    pbar = tqdm(loader, desc='Train', leave=False, file=tqdm_console_stream(), dynamic_ncols=True)
    for images, targets, _paths in pbar:
        images = images.to(device, non_blocking=True)
        targets = targets.to(device, non_blocking=True)
        if batch_augment is not None:
            images = batch_augment(images)

        optimizer.zero_grad(set_to_none=True)
        logits = model(images)
        loss = criterion(logits, targets)
        loss.backward()
        optimizer.step()

        bs = images.size(0)
        total_loss += float(loss.item()) * bs
        n += bs
        preds = logits.argmax(dim=1)
        all_targets.extend(targets.detach().cpu().tolist())
        all_preds.extend(preds.detach().cpu().tolist())
        pbar.set_postfix(loss=f'{total_loss / max(n, 1):.4f}')

    metrics = classification_metrics(all_targets, all_preds, num_classes=2)
    return total_loss / max(n, 1), metrics


@torch.no_grad()
def evaluate(model, loader: DataLoader, criterion, device):
    model.eval()
    total_loss = 0.0
    n = 0
    all_targets = []
    all_preds = []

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
        all_targets.extend(targets.detach().cpu().tolist())
        all_preds.extend(preds.detach().cpu().tolist())

    metrics = classification_metrics(all_targets, all_preds, num_classes=2)
    return total_loss / max(n, 1), metrics


def _format_pair(name1, value1, name2='', value2=''):
    return f'{name1:<20}: {value1:<14}    {name2:<20}: {value2:<14}'


def print_epoch_log(
    epoch,
    epochs,
    train_loss,
    train_metrics,
    val_loss,
    val_metrics,
    lr_now,
    best_epoch,
    best_score,
    best_val_loss,
    best_val_metrics,
    is_best,
):
    best_updated = 'Yes' if is_best else 'No'
    lines = [
        '',
        '=' * 78,
        f'Epoch {epoch:03d}/{epochs} | LR: {lr_now:.6e}',
        '-' * 78,
        'Current:',
        _format_pair('Train Loss', f'{train_loss:.6f}', 'Train Accuracy', f'{train_metrics["accuracy"]:.4f}%'),
        _format_pair('Train BalancedAcc', f'{train_metrics["balanced_acc"]:.4f}%', 'Train Precision', f'{train_metrics["precision"]:.4f}%'),
        _format_pair('Train Recall', f'{train_metrics["recall"]:.4f}%', 'Train F1', f'{train_metrics["f1"]:.4f}%'),
        '-' * 78,
        _format_pair('Val Loss', f'{val_loss:.6f}', 'Val Accuracy', f'{val_metrics["accuracy"]:.4f}%'),
        _format_pair('Val BalancedAcc', f'{val_metrics["balanced_acc"]:.4f}%', 'Val Precision', f'{val_metrics["precision"]:.4f}%'),
        _format_pair('Val Recall', f'{val_metrics["recall"]:.4f}%', 'Val F1', f'{val_metrics["f1"]:.4f}%'),
        '-' * 78,
        'Best So Far:',
        _format_pair('Best Epoch', str(best_epoch), 'Best Updated', best_updated),
        _format_pair('Best Val Loss', f'{best_val_loss:.6f}', 'Best Val Accuracy', f'{best_val_metrics["accuracy"]:.4f}%'),
        _format_pair('Best Val BalancedAcc', f'{best_score:.4f}%', 'Best Val Precision', f'{best_val_metrics["precision"]:.4f}%'),
        _format_pair('Best Val Recall', f'{best_val_metrics["recall"]:.4f}%', 'Best Val F1', f'{best_val_metrics["f1"]:.4f}%'),
        '=' * 78,
    ]
    print('\n'.join(lines))


def parse_args():
    parser = argparse.ArgumentParser(description='Train FP32 tiny barcode teacher')
    parser.add_argument('--data-root', type=str, default='data')
    parser.add_argument('--ckpt-root', type=str, default='FP32/checkpoints/fp32_teacher')
    parser.add_argument('--exp-root', type=str, default='FP32/experiments/fp32_teacher')
    parser.add_argument('--run-name', type=str, default=None, help='Experiment name. Default uses --latest-run-name, so the newest model is always kept at a stable path.')
    parser.add_argument('--latest-run-name', type=str, default='fp32_teacher', help='Stable name for the newest/default training run. Existing directories with this name are archived before a new run starts.')

    parser.add_argument('--variant', type=str, default='tiny', choices=['tiny', 'small'])
    parser.add_argument('--activation', type=str, default='hardtanh', choices=['hardtanh', 'relu', 'relu6', 'hardswish'])
    parser.add_argument('--img-size', type=int, default=128)
    parser.add_argument('--in-chans', type=int, default=1, choices=[1, 3])
    parser.add_argument('--num-classes', type=int, default=2)
    parser.add_argument('--dropout', type=float, default=0.15)
    parser.add_argument(
        '--head-type',
        type=str,
        default='multiscale_gap_spatial2',
        choices=['gap', 'spatial_avg', 'spatial_avgmax', 'gap_spatial2', 'multiscale_gap', 'multiscale_gap_spatial2', 'multiscale_gap_spatial2_avgmax'],
        help='Classifier head. Default keeps global features plus low-capacity 2x2 layout features.',
    )
    parser.add_argument('--pool-size', type=int, default=2, help='Spatial pool size for spatial heads. Use 2 by default; 4 is more prone to overfitting.')
    parser.add_argument('--extra-blocks', type=int, default=0, help='Optional extra 3x3 ConvBNAct blocks after stage3. Keep 0 for smallest model.')
    parser.add_argument('--head-bn', dest='head_bn', action='store_true', default=True, help='Use BN1d before classifier Linear; can be folded into Linear for inference.')
    parser.add_argument('--no-head-bn', dest='head_bn', action='store_false', help='Disable BN1d in classifier head.')
    parser.add_argument('--use-residual', dest='use_residual', action='store_true', default=False, help='Deprecated/disabled: the residual path is not part of the recovered FP32 mainline.')
    parser.add_argument('--no-use-residual', dest='use_residual', action='store_false', help='Deprecated no-op; the recovered FP32 mainline is non-residual.')

    parser.add_argument('--epochs', type=int, default=80)
    parser.add_argument('--batch-size', type=int, default=64)
    parser.add_argument('--num-workers', type=int, default=4)
    parser.add_argument('--lr', type=float, default=3e-4)
    parser.add_argument('--weight-decay', type=float, default=3e-4)
    parser.add_argument('--label-smoothing', type=float, default=0.02)
    parser.add_argument('--augment', dest='augment', action='store_true', default=True, help='Enable dataloader/camera augmentation. Default: enabled for the FP32 teacher mainline.')
    parser.add_argument('--no-augment', dest='augment', action='store_false', help='Disable augmentation for ablation only.')
    parser.add_argument('--real-capture-augment', action=argparse.BooleanOptionalAction, default=True, help='When --augment is enabled, add training-only camera/capture perturbations on tensors.')
    parser.add_argument('--capture-aug-strength', type=float, default=1.15, help='Strength for --real-capture-augment. Scheme-A default is 1.15; recommended range: 0.5 to 1.25.')
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--device', type=str, default='auto')
    parser.add_argument('--pretrained', type=str, default=None, help='Optional checkpoint to initialize model')
    parser.add_argument('--save-every', type=int, default=0, help='0 means only best and last')
    return parser.parse_args()


def _next_archive_run_name(base_name: str, roots: List[Path]) -> str:
    """Create a timestamped archive run name that does not collide in any root."""
    timestamp = time.strftime('%Y%m%d_%H%M%S')
    archive_name = f'{base_name}_{timestamp}'
    suffix = 1
    while any((root / archive_name).exists() for root in roots):
        archive_name = f'{base_name}_{timestamp}_{suffix:02d}'
        suffix += 1
    return archive_name


def archive_existing_run(ckpt_root: Path, exp_root: Path, run_name: str) -> Dict[str, Dict[str, str] | None]:
    """Archive the old latest training run before creating the new one.

    This function intentionally archives checkpoint and experiment directories
    separately and reports the exact old->new paths.  Therefore the experiment
    folder is protected even if checkpoint archiving behavior changes elsewhere.

    Default behavior:
        FP32/checkpoints/fp32_teacher/fp32_teacher
        -> FP32/checkpoints/fp32_teacher/fp32_teacher_YYYYMMDD_HHMMSS

        FP32/experiments/fp32_teacher/fp32_teacher
        -> FP32/experiments/fp32_teacher/fp32_teacher_YYYYMMDD_HHMMSS
    """
    ckpt_root = Path(ckpt_root)
    exp_root = Path(exp_root)
    targets = {
        'checkpoint': (ckpt_root, ckpt_root / run_name),
        'experiment': (exp_root, exp_root / run_name),
    }

    if not any(active_dir.exists() for _root, active_dir in targets.values()):
        return {}

    archive_name = _next_archive_run_name(run_name, [ckpt_root, exp_root])
    archived: Dict[str, Dict[str, str] | None] = {}
    for key, (root, active_dir) in targets.items():
        if active_dir.exists():
            archive_dir = root / archive_name
            shutil.move(str(active_dir), str(archive_dir))
            archived[key] = {'from': str(active_dir), 'to': str(archive_dir)}
        else:
            archived[key] = None
    return archived


def run_training(args, device, run_name, ckpt_dir: Path, exp_dir: Path, log_path: Path, archived_run: Dict[str, Dict[str, str] | None] | None = None):
    if args.use_residual:
        raise ValueError('The residual path is disabled in the v5 recovered FP32 mainline. Remove --use-residual.')

    save_json(vars(args) | {'run_name': run_name, 'archived_previous_run': archived_run or {}}, exp_dir / 'config.json')

    train_loader, val_loader = build_dataloaders(
        data_root=args.data_root,
        img_size=args.img_size,
        in_chans=args.in_chans,
        batch_size=args.batch_size,
        num_workers=args.num_workers,
        augment=args.augment,
    )

    batch_augment = None
    if args.augment and args.real_capture_augment:
        batch_augment = lambda images: apply_real_capture_batch_augment(images, strength=args.capture_aug_strength)

    model = create_tiny_barcode_fp32_teacher(
        variant=args.variant,
        in_chans=args.in_chans,
        num_classes=args.num_classes,
        activation=args.activation,
        dropout=args.dropout,
        head_type=args.head_type,
        pool_size=args.pool_size,
        extra_blocks=args.extra_blocks,
        head_bn=args.head_bn,
        use_residual=args.use_residual,
    ).to(device)

    if args.pretrained:
        missing, unexpected, _ckpt = load_state_dict_flexible(model, args.pretrained, map_location=device)
        print(f'Loaded pretrained: {args.pretrained}')
        if missing:
            print(f'Missing keys: {missing}')
        if unexpected:
            print(f'Unexpected keys: {unexpected}')

    param_count = count_parameters(model)
    model_info = {
        'variant': args.variant,
        'activation': args.activation,
        'dropout': args.dropout,
        'head_type': args.head_type,
        'pool_size': args.pool_size,
        'extra_blocks': args.extra_blocks,
        'head_bn': args.head_bn,
        'use_residual': False,
        'real_capture_augment': bool(args.augment and args.real_capture_augment),
        'capture_aug_strength': args.capture_aug_strength,
        'mainline': 'v5_non_residual_real_capture_fp32',
        'img_size': args.img_size,
        'in_chans': args.in_chans,
        'num_classes': args.num_classes,
        'param_count': param_count,
        'fp32_param_size_mb': fp32_model_size_mb(model),
        'model_config': model.model_config,
    }
    save_json(model_info, exp_dir / 'model_info.json')
    print(f'Device: {device}')
    print(f'Run name: {run_name}')
    if archived_run:
        print('Archived previous training directories:')
        for archive_key in ('checkpoint', 'experiment'):
            archive_item = archived_run.get(archive_key)
            if archive_item is None:
                print(f'  {archive_key}: no existing directory found')
            else:
                print(f'  {archive_key}: {archive_item["from"]} -> {archive_item["to"]}')
    print(f'Checkpoint dir: {ckpt_dir}')
    print(f'Experiment dir: {exp_dir}')
    print(f'Train log: {log_path}')
    print(f'Params: {param_count:,}, FP32 param size: {model_info["fp32_param_size_mb"]:.4f} MB')
    print(f'Residual path: disabled')
    print(f'Dataloader augment: {bool(args.augment)}')
    print(f'Real capture augment: {bool(args.augment and args.real_capture_augment)} (strength={args.capture_aug_strength})')
    print(f'Regularization: dropout={args.dropout}, weight_decay={args.weight_decay}, label_smoothing={args.label_smoothing}')

    criterion = nn.CrossEntropyLoss(label_smoothing=args.label_smoothing)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=args.epochs)

    history: List[Dict] = []
    best_score = -1.0
    best_epoch = -1
    best_val_loss = 0.0
    best_val_metrics = None

    for epoch in range(1, args.epochs + 1):
        start = time.time()
        train_loss, train_metrics = train_one_epoch(model, train_loader, criterion, optimizer, device, batch_augment=batch_augment)
        val_loss, val_metrics = evaluate(model, val_loader, criterion, device)
        scheduler.step()

        lr_now = optimizer.param_groups[0]['lr']
        row = {
            'epoch': epoch,
            'lr': lr_now,
            'train_loss': train_loss,
            'train_accuracy': train_metrics['accuracy'],
            'train_balanced_acc': train_metrics['balanced_acc'],
            'train_precision': train_metrics['precision'],
            'train_recall': train_metrics['recall'],
            'train_f1': train_metrics['f1'],
            'val_loss': val_loss,
            'val_accuracy': val_metrics['accuracy'],
            'val_balanced_acc': val_metrics['balanced_acc'],
            'val_precision': val_metrics['precision'],
            'val_recall': val_metrics['recall'],
            'val_f1': val_metrics['f1'],
            'seconds': time.time() - start,
        }
        history.append(row)

        score = float(val_metrics['balanced_acc'])
        state = {
            'epoch': epoch,
            'run_name': run_name,
            'model_state_dict': model.state_dict(),
            'optimizer_state_dict': optimizer.state_dict(),
            'scheduler_state_dict': scheduler.state_dict(),
            'args': vars(args),
            'model_config': model.model_config,
            'model_info': model_info,
            'val_loss': val_loss,
            'val_metrics': val_metrics,
            'train_loss': train_loss,
            'train_metrics': train_metrics,
        }

        is_best = score > best_score
        if is_best:
            best_score = score
            best_epoch = epoch
            best_val_loss = val_loss
            best_val_metrics = dict(val_metrics)
            torch.save(state, ckpt_dir / 'best_fp32_teacher.pth')
            save_json({'best_epoch': best_epoch, 'best_score': best_score, 'val_loss': val_loss, 'val_metrics': val_metrics}, exp_dir / 'best_metrics.json')

        if best_val_metrics is None:
            best_val_loss = val_loss
            best_val_metrics = dict(val_metrics)

        print_epoch_log(
            epoch=epoch,
            epochs=args.epochs,
            train_loss=train_loss,
            train_metrics=train_metrics,
            val_loss=val_loss,
            val_metrics=val_metrics,
            lr_now=lr_now,
            best_epoch=best_epoch,
            best_score=best_score,
            best_val_loss=best_val_loss,
            best_val_metrics=best_val_metrics,
            is_best=is_best,
        )

        if args.save_every > 0 and epoch % args.save_every == 0:
            torch.save(state, ckpt_dir / f'epoch_{epoch:03d}.pth')

        torch.save(state, ckpt_dir / 'last_fp32_teacher.pth')
        save_json(history, exp_dir / 'history.json')
        save_history_csv(history, exp_dir / 'history.csv')

    print(f'Done. Best epoch: {best_epoch}, best Val BalancedAcc: {best_score:.4f}%')
    print(f'Best checkpoint: {ckpt_dir / "best_fp32_teacher.pth"}')
    print(f'Logs: {exp_dir}')


def main():
    args = parse_args()
    set_seed(args.seed)
    device = get_device(args.device)

    ckpt_root = Path(args.ckpt_root)
    exp_root = Path(args.exp_root)

    # Default behavior: keep the newest training run at a fixed path named
    # "fp32_teacher". If that path already exists, archive the previous latest
    # run with a timestamp before creating the fresh one.
    run_name = args.latest_run_name if args.run_name is None else args.run_name
    archived_run = archive_existing_run(ckpt_root, exp_root, run_name)

    ckpt_dir = ensure_dir(ckpt_root / run_name)
    exp_dir = ensure_dir(exp_root / run_name)
    log_path = exp_dir / 'train_log.txt'

    with log_path.open('w', encoding='utf-8') as log_file:
        tee_stdout = TeeStream(sys.stdout, log_file)
        tee_stderr = TeeStream(sys.stderr, log_file)
        with redirect_stdout(tee_stdout), redirect_stderr(tee_stderr):
            try:
                run_training(args, device, run_name, ckpt_dir, exp_dir, log_path, archived_run=archived_run)
            except Exception:
                import traceback

                traceback.print_exc()
                raise


if __name__ == '__main__':
    main()
