from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
import time
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import torch
import torch.nn as nn
from PIL import Image
from torch.utils.data import DataLoader, Dataset
from tqdm import tqdm

# Make imports work when running from tiny_barcode root:
# python FP32/tiny_barcode_fp32_teacher/test_fp32_teacher.py
PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from FP32.models.tiny_barcode_fp32_teacher import create_tiny_barcode_fp32_teacher

try:
    from utils.metrics import classification_metrics
except Exception:  # pragma: no cover - fallback for standalone use
    classification_metrics = None

try:
    from utils.train_utils import ensure_dir, get_device, save_json
except Exception:  # pragma: no cover - fallback for standalone use
    def ensure_dir(path: Path) -> Path:
        path.mkdir(parents=True, exist_ok=True)
        return path

    def get_device(device: str):
        if device == 'auto':
            return torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        return torch.device(device)

    def save_json(obj, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)


IMG_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.bmp', '.tif', '.tiff', '.webp'}
DEFAULT_CLASS_NAMES = ['DM', 'QR']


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
    """Return the real console stream for tqdm, bypassing test_log.txt tee."""
    return getattr(sys, '__stderr__', None) or sys.stderr


class BarcodeTestDataset(Dataset):
    """Simple ImageFolder-like test dataset that also returns the source path."""

    def __init__(self, split_dir: Path, img_size: int, in_chans: int, class_names: List[str] | None = None, input_norm: str = 'minus_one_one') -> None:
        self.split_dir = Path(split_dir)
        self.img_size = int(img_size)
        self.in_chans = int(in_chans)
        self.input_norm = str(input_norm)

        requested_names = class_names or DEFAULT_CLASS_NAMES
        existing_dirs = {p.name.lower(): p for p in self.split_dir.iterdir() if p.is_dir()}

        classes: List[str] = []
        class_dirs: List[Path] = []
        for name in requested_names:
            matched = existing_dirs.get(name.lower())
            if matched is not None:
                classes.append(name.upper() if name.lower() in {'dm', 'qr'} else matched.name)
                class_dirs.append(matched)

        if not classes:
            # Fallback: use all subdirectories in stable alphabetical order.
            for p in sorted([p for p in self.split_dir.iterdir() if p.is_dir()], key=lambda x: x.name.lower()):
                classes.append(p.name)
                class_dirs.append(p)

        if not classes:
            raise FileNotFoundError(f'No class subdirectories found under: {self.split_dir}')

        self.classes = classes
        self.class_to_idx = {name: idx for idx, name in enumerate(self.classes)}
        self.samples: List[Tuple[Path, int]] = []
        for class_idx, class_dir in enumerate(class_dirs):
            for img_path in sorted(class_dir.rglob('*')):
                if img_path.is_file() and img_path.suffix.lower() in IMG_EXTENSIONS:
                    self.samples.append((img_path, class_idx))

        if not self.samples:
            raise FileNotFoundError(f'No image files found under: {self.split_dir}')

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, index: int):
        path, target = self.samples[index]
        image = Image.open(path)
        if self.in_chans == 1:
            image = image.convert('L')
        else:
            image = image.convert('RGB')

        # IMPORTANT:
        # Training/validation are built by datasets.barcode_imagefolder.build_dataloaders.
        # In most project versions that pipeline normalizes ToTensor() from [0,1] to [-1,1]
        # using mean=0.5/std=0.5.  The old standalone test path only used [0,1], which
        # can make the same val split drop from ~97% to ~60% after BatchNorm statistics are
        # learned on the normalized distribution.
        image = image.resize((self.img_size, self.img_size), Image.BILINEAR)
        image_tensor = torch.from_numpy(np.array(image)).float().div(255.0)
        if self.in_chans == 1:
            image_tensor = image_tensor.unsqueeze(0)
        else:
            image_tensor = image_tensor.permute(2, 0, 1)

        if self.input_norm in {'minus_one_one', 'neg1_pos1'}:
            image_tensor = image_tensor.sub(0.5).div(0.5)
        elif self.input_norm in {'zero_one', 'none'}:
            pass
        else:
            raise ValueError(f'Unsupported input_norm: {self.input_norm}')

        return image_tensor, int(target), str(path)


def parse_args():
    parser = argparse.ArgumentParser(description='Test FP32 tiny barcode teacher')
    parser.add_argument('--data-root', type=str, default='data')
    parser.add_argument('--split', type=str, default='test')
    parser.add_argument('--checkpoint', type=str, default='FP32/checkpoints/fp32_teacher/fp32_teacher/best_fp32_teacher.pth')
    parser.add_argument('--result-root', type=str, default='FP32/results/fp32_teacher')
    parser.add_argument('--run-name', type=str, default=None)
    parser.add_argument('--latest-run-name', type=str, default='fp32_teacher_test')

    parser.add_argument('--variant', type=str, default='tiny', choices=['tiny', 'small'])
    parser.add_argument('--activation', type=str, default='hardtanh', choices=['hardtanh', 'relu', 'relu6', 'hardswish'])
    parser.add_argument('--img-size', type=int, default=128)
    parser.add_argument('--in-chans', type=int, default=1, choices=[1, 3])
    parser.add_argument(
        '--input-norm',
        type=str,
        default='minus_one_one',
        choices=['minus_one_one', 'zero_one', 'none'],
        help='Input normalization used by standalone test dataset. Default minus_one_one means x=(x-0.5)/0.5.',
    )
    parser.add_argument('--num-classes', type=int, default=2)
    parser.add_argument('--dropout', type=float, default=0.15)
    parser.add_argument('--pool-size', type=int, default=2)
    parser.add_argument('--extra-blocks', type=int, default=0)
    parser.add_argument('--head-type', type=str, default='multiscale_gap_spatial2')
    parser.add_argument('--use-residual', dest='use_residual', action='store_true', default=False, help='Deprecated/disabled: not part of the recovered FP32 mainline.')
    parser.add_argument('--no-use-residual', dest='use_residual', action='store_false')

    parser.add_argument('--batch-size', type=int, default=64)
    parser.add_argument('--num-workers', type=int, default=4)
    parser.add_argument('--device', type=str, default='auto')
    parser.add_argument('--save-visualization', action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument('--strict-load', action=argparse.BooleanOptionalAction, default=True, help='Strictly require checkpoint keys to match the recovered non-residual model.')
    parser.add_argument('--ignore-ckpt-config', action='store_true', help='Use CLI model/preprocess args instead of checkpoint config.')
    return parser.parse_args()


def _next_archive_dir(latest_dir: Path) -> Path:
    """Return a non-colliding timestamped archive path for an existing latest result dir."""
    timestamp = time.strftime('%Y%m%d_%H%M%S')
    archive_dir = latest_dir.with_name(f'{latest_dir.name}_{timestamp}')
    suffix = 1
    while archive_dir.exists():
        archive_dir = latest_dir.with_name(f'{latest_dir.name}_{timestamp}_{suffix:02d}')
        suffix += 1
    return archive_dir


def prepare_result_dir(result_root: Path, run_name: str, latest_run_name: str) -> tuple[Path, Dict[str, str] | None]:
    """Prepare result directory without overwriting old test outputs.

    Default behavior for the latest test:
        FP32/results/fp32_teacher/fp32_teacher_test
        -> FP32/results/fp32_teacher/fp32_teacher_test_YYYYMMDD_HHMMSS

    Then a fresh FP32/results/fp32_teacher/fp32_teacher_test is created for the
    current test.  The exact old->new path is returned and printed to the log.
    """
    result_root = ensure_dir(Path(result_root))
    result_dir = result_root / run_name
    archived_dir: Path | None = None

    if result_dir.exists():
        archived_dir = _next_archive_dir(result_dir)
        shutil.move(str(result_dir), str(archived_dir))

    result_dir.mkdir(parents=True, exist_ok=False)
    archived_info = {'from': str(result_dir), 'to': str(archived_dir)} if archived_dir is not None else None
    return result_dir, archived_info


def resolve_split_dir(data_root: Path, split: str) -> Path:
    candidates = [
        Path(data_root) / split,
        Path(data_root) / split.lower(),
        Path(data_root) / split.upper(),
    ]
    for candidate in candidates:
        if candidate.exists() and candidate.is_dir():
            return candidate
    raise FileNotFoundError(f'Cannot find split directory. Tried: {[str(p) for p in candidates]}')


def extract_state_dict(ckpt):
    if isinstance(ckpt, dict):
        for key in ('model_state_dict', 'state_dict', 'model'):
            if key in ckpt and isinstance(ckpt[key], dict):
                return ckpt[key]
    return ckpt


def checkpoint_brief(ckpt) -> Dict:
    """Return useful metadata saved in the checkpoint for sanity checking."""
    if not isinstance(ckpt, dict):
        return {}
    return {
        'epoch': ckpt.get('epoch'),
        'run_name': ckpt.get('run_name'),
        'saved_val_loss': ckpt.get('val_loss'),
        'saved_val_metrics': ckpt.get('val_metrics'),
        'saved_train_loss': ckpt.get('train_loss'),
        'saved_train_metrics': ckpt.get('train_metrics'),
    }


def _model_kwargs_from_checkpoint(args, ckpt: Dict) -> Dict:
    train_args = ckpt.get('args', {}) if isinstance(ckpt, dict) else {}
    model_config = ckpt.get('model_config', {}) if isinstance(ckpt, dict) else {}
    model_info = ckpt.get('model_info', {}) if isinstance(ckpt, dict) else {}
    if not model_config and isinstance(model_info, dict):
        model_config = model_info.get('model_config', {}) or {}

    if args.ignore_ckpt_config:
        train_args = {}
        model_config = {}

    return {
        'variant': train_args.get('variant', args.variant),
        'in_chans': model_config.get('in_chans', train_args.get('in_chans', args.in_chans)),
        'num_classes': model_config.get('num_classes', train_args.get('num_classes', args.num_classes)),
        'activation': model_config.get('activation', train_args.get('activation', args.activation)),
        'dropout': model_config.get('dropout', train_args.get('dropout', args.dropout)),
        'pool_size': model_config.get('pool_size', train_args.get('pool_size', args.pool_size)),
        'extra_blocks': model_config.get('extra_blocks', train_args.get('extra_blocks', args.extra_blocks)),
        'head_type': model_config.get('head_type', train_args.get('head_type', args.head_type)),
        # Important for v4 residual checkpoints. Old checkpoints do not contain this key,
        # so the default remains False to preserve compatibility with the original backbone.
        'use_residual': bool(model_config.get('use_residual', train_args.get('use_residual', args.use_residual))),
    }


def _preprocess_kwargs_from_checkpoint(args, ckpt: Dict) -> Dict:
    train_args = ckpt.get('args', {}) if isinstance(ckpt, dict) else {}
    model_config = ckpt.get('model_config', {}) if isinstance(ckpt, dict) else {}
    if args.ignore_ckpt_config:
        train_args = {}
        model_config = {}
    return {
        'img_size': int(train_args.get('img_size', args.img_size)),
        'in_chans': int(model_config.get('in_chans', train_args.get('in_chans', args.in_chans))),
        'input_norm': args.input_norm,
    }


def build_model(args, ckpt, device):
    kwargs = _model_kwargs_from_checkpoint(args, ckpt)
    if kwargs.get('use_residual'):
        raise ValueError(
            'This checkpoint/config requests use_residual=True, but the recovered FP32 mainline disables '
            'the residual path because it caused the 94%/91% regression. Use a non-residual checkpoint '
            'or retrain with the recovered train script.'
        )
    model = create_tiny_barcode_fp32_teacher(**kwargs).to(device)
    state_dict = extract_state_dict(ckpt)
    load_result = model.load_state_dict(state_dict, strict=args.strict_load)
    missing = list(getattr(load_result, 'missing_keys', []))
    unexpected = list(getattr(load_result, 'unexpected_keys', []))
    return model, kwargs, missing, unexpected


def fallback_metrics(y_true: List[int], y_pred: List[int], num_classes: int) -> Dict:
    correct = sum(int(t == p) for t, p in zip(y_true, y_pred))
    total = max(len(y_true), 1)
    cm = [[0 for _ in range(num_classes)] for _ in range(num_classes)]
    for t, p in zip(y_true, y_pred):
        cm[int(t)][int(p)] += 1
    recalls = []
    precisions = []
    f1s = []
    for i in range(num_classes):
        tp = cm[i][i]
        fn = sum(cm[i][j] for j in range(num_classes) if j != i)
        fp = sum(cm[j][i] for j in range(num_classes) if j != i)
        recall = tp / max(tp + fn, 1)
        precision = tp / max(tp + fp, 1)
        f1 = 2 * precision * recall / max(precision + recall, 1e-12)
        recalls.append(recall)
        precisions.append(precision)
        f1s.append(f1)
    return {
        'accuracy': correct / total * 100.0,
        'balanced_acc': sum(recalls) / max(num_classes, 1) * 100.0,
        'precision': sum(precisions) / max(num_classes, 1) * 100.0,
        'recall': sum(recalls) / max(num_classes, 1) * 100.0,
        'f1': sum(f1s) / max(num_classes, 1) * 100.0,
        'confusion_matrix': cm,
    }


def compute_metrics(y_true: List[int], y_pred: List[int], num_classes: int) -> Dict:
    if classification_metrics is not None:
        metrics = classification_metrics(y_true, y_pred, num_classes=num_classes)
        # Some project versions do not include confusion_matrix in classification_metrics.
        if 'confusion_matrix' not in metrics:
            metrics['confusion_matrix'] = fallback_metrics(y_true, y_pred, num_classes)['confusion_matrix']
        return metrics
    return fallback_metrics(y_true, y_pred, num_classes)


def init_visualization_dirs(result_dir: Path) -> Dict[str, Path]:
    vis_root = result_dir / 'visualization'
    if vis_root.exists():
        shutil.rmtree(vis_root)

    dirs = {
        'right_dm': vis_root / 'Right' / 'DM',
        'right_qr': vis_root / 'Right' / 'QR',
        'wrong_dm_to_qr': vis_root / 'Wrong' / 'DM_to_QR',
        'wrong_qr_to_dm': vis_root / 'Wrong' / 'QR_to_DM',
    }
    for path in dirs.values():
        path.mkdir(parents=True, exist_ok=True)
    return dirs


def copy_visualization_image(src_path: str, dst_dir: Path, index: int) -> None:
    src = Path(src_path)
    if not src.exists():
        return
    safe_name = f'{index:05d}_{src.name}'
    dst = dst_dir / safe_name
    suffix_idx = 1
    while dst.exists():
        dst = dst_dir / f'{index:05d}_{src.stem}_{suffix_idx}{src.suffix}'
        suffix_idx += 1
    shutil.copy2(src, dst)


def save_predictions_csv(rows: List[Dict], path: Path, class_names: List[str]) -> None:
    fieldnames = ['index', 'path', 'target_idx', 'target_name', 'pred_idx', 'pred_name', 'correct']
    for name in class_names:
        fieldnames.append(f'prob_{name}')

    with path.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, '') for k in fieldnames})


def save_wrong_csv(rows: List[Dict], path: Path, class_names: List[str]) -> None:
    wrong_rows = [row for row in rows if not row['correct']]
    save_predictions_csv(wrong_rows, path, class_names)


@torch.no_grad()
def run_test(args, device, result_dir: Path, archived_dir: Dict[str, str] | None):
    checkpoint_path = Path(args.checkpoint)
    if not checkpoint_path.exists():
        raise FileNotFoundError(f'Checkpoint not found: {checkpoint_path}')

    ckpt = torch.load(checkpoint_path, map_location=device)
    ckpt_brief = checkpoint_brief(ckpt)
    model, model_kwargs, missing, unexpected = build_model(args, ckpt, device)
    model.eval()

    preprocess_kwargs = _preprocess_kwargs_from_checkpoint(args, ckpt)
    split_dir = resolve_split_dir(Path(args.data_root), args.split)
    dataset = BarcodeTestDataset(
        split_dir=split_dir,
        img_size=preprocess_kwargs['img_size'],
        in_chans=preprocess_kwargs['in_chans'],
        class_names=DEFAULT_CLASS_NAMES,
        input_norm=preprocess_kwargs['input_norm'],
    )
    loader = DataLoader(
        dataset,
        batch_size=args.batch_size,
        shuffle=False,
        num_workers=args.num_workers,
        pin_memory=(str(device).startswith('cuda')),
    )

    criterion = nn.CrossEntropyLoss()
    total_loss = 0.0
    total_n = 0
    y_true: List[int] = []
    y_pred: List[int] = []
    rows: List[Dict] = []

    vis_dirs = init_visualization_dirs(result_dir) if args.save_visualization else None
    class_names = dataset.classes
    num_classes = len(class_names)

    print(f'Device: {device}')
    print(f'Checkpoint: {checkpoint_path}')
    if ckpt_brief:
        print(f'Checkpoint epoch: {ckpt_brief.get("epoch")}')
        print(f'Checkpoint saved val loss: {ckpt_brief.get("saved_val_loss")}')
        print(f'Checkpoint saved val metrics: {ckpt_brief.get("saved_val_metrics")}')
    print(f'Result dir: {result_dir}')
    if archived_dir is not None:
        print(f'Archived previous test result: {archived_dir["from"]} -> {archived_dir["to"]}')
    print(f'Data split dir: {split_dir}')
    print(f'Classes: {class_names}')
    print(f'Model kwargs: {model_kwargs}')
    print(f'Preprocess kwargs: {preprocess_kwargs}')
    print(f'Strict load: {args.strict_load}')
    if missing:
        print(f'Missing keys when loading checkpoint: {missing}')
    if unexpected:
        print(f'Unexpected keys when loading checkpoint: {unexpected}')

    sample_index = 0
    pbar = tqdm(
        loader,
        desc='Test',
        leave=False,
        file=tqdm_console_stream(),
        dynamic_ncols=True,
    )
    for images, targets, paths in pbar:
        images = images.to(device, non_blocking=True)
        targets = targets.to(device, non_blocking=True)
        logits = model(images)
        loss = criterion(logits, targets)
        probs = torch.softmax(logits, dim=1)
        preds = logits.argmax(dim=1)

        bs = images.size(0)
        total_loss += float(loss.item()) * bs
        total_n += bs

        targets_cpu = targets.detach().cpu().tolist()
        preds_cpu = preds.detach().cpu().tolist()
        probs_cpu = probs.detach().cpu().tolist()
        y_true.extend(targets_cpu)
        y_pred.extend(preds_cpu)

        for local_i in range(bs):
            target_idx = int(targets_cpu[local_i])
            pred_idx = int(preds_cpu[local_i])
            correct = target_idx == pred_idx
            target_name = class_names[target_idx] if target_idx < len(class_names) else str(target_idx)
            pred_name = class_names[pred_idx] if pred_idx < len(class_names) else str(pred_idx)
            path = paths[local_i]

            row = {
                'index': sample_index,
                'path': path,
                'target_idx': target_idx,
                'target_name': target_name,
                'pred_idx': pred_idx,
                'pred_name': pred_name,
                'correct': correct,
            }
            for class_idx, class_name in enumerate(class_names):
                row[f'prob_{class_name}'] = float(probs_cpu[local_i][class_idx])
            rows.append(row)

            if vis_dirs is not None:
                target_upper = target_name.upper()
                pred_upper = pred_name.upper()
                if correct and target_upper == 'DM':
                    copy_visualization_image(path, vis_dirs['right_dm'], sample_index)
                elif correct and target_upper == 'QR':
                    copy_visualization_image(path, vis_dirs['right_qr'], sample_index)
                elif target_upper == 'DM' and pred_upper == 'QR':
                    copy_visualization_image(path, vis_dirs['wrong_dm_to_qr'], sample_index)
                elif target_upper == 'QR' and pred_upper == 'DM':
                    copy_visualization_image(path, vis_dirs['wrong_qr_to_dm'], sample_index)

            sample_index += 1

        pbar.set_postfix(loss=f'{total_loss / max(total_n, 1):.4f}')

    metrics = compute_metrics(y_true, y_pred, num_classes=num_classes)
    test_loss = total_loss / max(total_n, 1)
    metrics_payload = {
        'split': args.split,
        'checkpoint': str(checkpoint_path),
        'result_dir': str(result_dir),
        'archived_previous_result_dir': archived_dir,
        'num_samples': total_n,
        'test_loss': test_loss,
        'metrics': metrics,
        'class_names': class_names,
        'model_kwargs': model_kwargs,
        'preprocess_kwargs': preprocess_kwargs,
        'checkpoint_brief': ckpt_brief,
    }

    save_json(metrics_payload, result_dir / 'test_metrics.json')
    save_predictions_csv(rows, result_dir / 'test_predictions.csv', class_names)
    save_wrong_csv(rows, result_dir / 'test_wrong_samples.csv', class_names)

    if vis_dirs is not None:
        vis_summary = {
            'Right/DM': len(list(vis_dirs['right_dm'].iterdir())),
            'Right/QR': len(list(vis_dirs['right_qr'].iterdir())),
            'Wrong/DM_to_QR': len(list(vis_dirs['wrong_dm_to_qr'].iterdir())),
            'Wrong/QR_to_DM': len(list(vis_dirs['wrong_qr_to_dm'].iterdir())),
        }
        save_json(vis_summary, result_dir / 'visualization_summary.json')

    print('')
    print('=' * 78)
    print(f'Test Loss           : {test_loss:.6f}')
    print(f'Test Accuracy       : {metrics["accuracy"]:.4f}%')
    print(f'Test BalancedAcc    : {metrics["balanced_acc"]:.4f}%')
    print(f'Test Precision      : {metrics["precision"]:.4f}%')
    print(f'Test Recall         : {metrics["recall"]:.4f}%')
    print(f'Test F1             : {metrics["f1"]:.4f}%')
    print(f'Confusion Matrix    : {metrics.get("confusion_matrix")}')
    print('=' * 78)
    print(f'Test metrics: {result_dir / "test_metrics.json"}')
    print(f'Predictions : {result_dir / "test_predictions.csv"}')
    print(f'Wrong samples: {result_dir / "test_wrong_samples.csv"}')
    if args.save_visualization:
        print(f'Visualization: {result_dir / "visualization"}')


def main():
    args = parse_args()
    device = get_device(args.device)

    run_name = args.latest_run_name if args.run_name is None else args.run_name
    result_dir, archived_dir = prepare_result_dir(
        result_root=Path(args.result_root),
        run_name=run_name,
        latest_run_name=args.latest_run_name,
    )
    log_path = result_dir / 'test_log.txt'

    with log_path.open('w', encoding='utf-8') as log_file:
        tee_stdout = TeeStream(sys.stdout, log_file)
        tee_stderr = TeeStream(sys.stderr, log_file)
        with redirect_stdout(tee_stdout), redirect_stderr(tee_stderr):
            try:
                run_test(args, device, result_dir, archived_dir)
            except Exception:
                import traceback

                traceback.print_exc()
                raise


if __name__ == '__main__':
    main()
