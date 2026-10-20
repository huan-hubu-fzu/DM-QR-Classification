from __future__ import annotations

import csv
import json
import shutil
import sys
import time
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import torch
from PIL import Image
from torch.utils.data import Dataset


PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

IMG_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.bmp', '.tif', '.tiff', '.webp'}
DEFAULT_CLASS_NAMES = ['DM', 'QR']


class TeeStream:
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
    return getattr(sys, '__stderr__', None) or sys.stderr


def ensure_dir(path: str | Path) -> Path:
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_json(obj, path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def save_history_csv(rows: List[Dict], path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text('', encoding='utf-8')
        return
    keys = list(rows[0].keys())
    with path.open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=keys)
        writer.writeheader()
        writer.writerows(rows)


def get_device(device: str = 'auto') -> torch.device:
    if device == 'auto':
        return torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    return torch.device(device)


def set_seed(seed: int = 42) -> None:
    import random
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


def _next_archive_dir(latest_dir: Path) -> Path:
    timestamp = time.strftime('%Y%m%d_%H%M%S')
    archive_dir = latest_dir.with_name(f'{latest_dir.name}_{timestamp}')
    suffix = 1
    while archive_dir.exists():
        archive_dir = latest_dir.with_name(f'{latest_dir.name}_{timestamp}_{suffix:02d}')
        suffix += 1
    return archive_dir


def prepare_run_dir(root: str | Path, run_name: str) -> tuple[Path, Dict[str, str] | None]:
    root = ensure_dir(root)
    run_dir = root / run_name
    archived = None
    if run_dir.exists():
        archive_dir = _next_archive_dir(run_dir)
        shutil.move(str(run_dir), str(archive_dir))
        archived = {'from': str(run_dir), 'to': str(archive_dir)}
    run_dir.mkdir(parents=True, exist_ok=False)
    return run_dir, archived


def resolve_split_dir(data_root: str | Path, split: str) -> Path:
    candidates = [Path(data_root) / split, Path(data_root) / split.lower(), Path(data_root) / split.upper()]
    for candidate in candidates:
        if candidate.exists() and candidate.is_dir():
            return candidate
    raise FileNotFoundError(f'Cannot find split directory. Tried: {[str(p) for p in candidates]}')


def extract_state_dict(ckpt):
    if isinstance(ckpt, dict):
        for key in ('model_state_dict', 'student_state_dict', 'state_dict', 'model'):
            val = ckpt.get(key)
            if isinstance(val, dict):
                return val
    return ckpt


def clean_state_dict_keys(state_dict: Dict[str, torch.Tensor]) -> Dict[str, torch.Tensor]:
    cleaned = {}
    for k, v in state_dict.items():
        if k.startswith('module.'):
            k = k[len('module.'):]
        cleaned[k] = v
    return cleaned


def load_state_flexible(model: torch.nn.Module, ckpt, strict: bool = False):
    state = clean_state_dict_keys(extract_state_dict(ckpt))
    return model.load_state_dict(state, strict=strict)


def checkpoint_brief(ckpt) -> Dict:
    if not isinstance(ckpt, dict):
        return {}
    return {
        'epoch': ckpt.get('epoch'),
        'run_name': ckpt.get('run_name'),
        'saved_val_loss': ckpt.get('val_loss'),
        'saved_val_metrics': ckpt.get('val_metrics'),
        'saved_train_loss': ckpt.get('train_loss'),
        'saved_train_metrics': ckpt.get('train_metrics'),
        'model_config': ckpt.get('model_config'),
        'bnn_config': ckpt.get('bnn_config'),
    }


def model_kwargs_from_checkpoint(ckpt: Dict, defaults: Dict | None = None) -> Dict:
    defaults = defaults or {}
    train_args = ckpt.get('args', {}) if isinstance(ckpt, dict) else {}
    model_config = ckpt.get('model_config', {}) if isinstance(ckpt, dict) else {}
    bnn_config = ckpt.get('bnn_config', {}) if isinstance(ckpt, dict) else {}
    model_info = ckpt.get('model_info', {}) if isinstance(ckpt, dict) else {}
    if not model_config and isinstance(model_info, dict):
        model_config = model_info.get('model_config', {}) or {}

    # Width is implied by variant in the factory.  If a checkpoint only stores width=32/48,
    # map it back to variant.
    width = model_config.get('width', defaults.get('width'))
    variant_default = 'small' if width == 48 else 'tiny'
    return {
        'variant': train_args.get('variant', defaults.get('variant', variant_default)),
        'in_chans': model_config.get('in_chans', train_args.get('in_chans', defaults.get('in_chans', 1))),
        'num_classes': model_config.get('num_classes', train_args.get('num_classes', defaults.get('num_classes', 2))),
        'activation': model_config.get('activation', train_args.get('activation', defaults.get('activation', 'hardtanh'))),
        'dropout': model_config.get('dropout', train_args.get('dropout', defaults.get('dropout', 0.15))),
        'pool_size': model_config.get('pool_size', train_args.get('pool_size', defaults.get('pool_size', 2))),
        'extra_blocks': model_config.get('extra_blocks', train_args.get('extra_blocks', defaults.get('extra_blocks', 0))),
        'head_type': model_config.get('head_type', train_args.get('head_type', defaults.get('head_type', 'multiscale_gap_spatial2'))),
        'head_bn': model_config.get('head_bn', train_args.get('head_bn', defaults.get('head_bn', True))),
        'use_residual': bool(model_config.get('use_residual', train_args.get('use_residual', defaults.get('use_residual', False)))),
        'binary_target_layers': bnn_config.get('binary_target_layers', model_config.get('binary_target_layers', defaults.get('binary_target_layers', 'default'))),
        'activation_bits': int(bnn_config.get('activation_bits', model_config.get('activation_bits', defaults.get('activation_bits', 8)))),
        'quantize_input': bool(model_config.get('quantize_input', defaults.get('quantize_input', True))),
        'quantize_output': bool(model_config.get('quantize_output', defaults.get('quantize_output', False))),
        'binary_weight_scale': bool(model_config.get('binary_weight_scale', defaults.get('binary_weight_scale', True))),
    }


def fallback_metrics(y_true: List[int], y_pred: List[int], num_classes: int = 2) -> Dict:
    correct = sum(int(t == p) for t, p in zip(y_true, y_pred))
    total = max(len(y_true), 1)
    cm = [[0 for _ in range(num_classes)] for _ in range(num_classes)]
    for t, p in zip(y_true, y_pred):
        cm[int(t)][int(p)] += 1
    recalls, precisions, f1s = [], [], []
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


def compute_metrics(y_true: List[int], y_pred: List[int], num_classes: int = 2) -> Dict:
    try:
        from utils.metrics import classification_metrics
        metrics = classification_metrics(y_true, y_pred, num_classes=num_classes)
        if 'confusion_matrix' not in metrics:
            metrics['confusion_matrix'] = fallback_metrics(y_true, y_pred, num_classes)['confusion_matrix']
        return metrics
    except Exception:
        return fallback_metrics(y_true, y_pred, num_classes)


class BarcodeTestDataset(Dataset):
    def __init__(self, split_dir: Path, img_size: int = 128, in_chans: int = 1, class_names: List[str] | None = None, input_norm: str = 'minus_one_one') -> None:
        self.split_dir = Path(split_dir)
        self.img_size = int(img_size)
        self.in_chans = int(in_chans)
        self.input_norm = str(input_norm)
        requested_names = class_names or DEFAULT_CLASS_NAMES
        existing_dirs = {p.name.lower(): p for p in self.split_dir.iterdir() if p.is_dir()}
        classes, class_dirs = [], []
        for name in requested_names:
            matched = existing_dirs.get(name.lower())
            if matched is not None:
                classes.append(name.upper() if name.lower() in {'dm', 'qr'} else matched.name)
                class_dirs.append(matched)
        if not classes:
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
        image = image.convert('L' if self.in_chans == 1 else 'RGB')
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


def save_predictions_csv(rows: List[Dict], path: Path, class_names: List[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        'index', 'path', 'target', 'pred', 'target_name', 'pred_name',
        'correct', 'loss', 'prob_DM', 'prob_QR', 'logit_DM', 'logit_QR',
    ]
    with path.open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def save_wrong_csv(rows: List[Dict], path: Path, class_names: List[str]) -> None:
    wrong = [r for r in rows if not bool(r['correct'])]
    save_predictions_csv(wrong, path, class_names)


def init_visualization_dirs(result_dir: Path) -> Dict[str, Path]:
    root = ensure_dir(result_dir / 'visualization')
    dirs = {
        'right_dm': root / 'Right' / 'DM',
        'right_qr': root / 'Right' / 'QR',
        'wrong_dm_to_qr': root / 'Wrong' / 'DM_to_QR',
        'wrong_qr_to_dm': root / 'Wrong' / 'QR_to_DM',
    }
    for p in dirs.values():
        p.mkdir(parents=True, exist_ok=True)
    return dirs


def copy_visualization(path: str, target: int, pred: int, index: int, vis_dirs: Dict[str, Path], class_names: List[str]) -> None:
    src = Path(path)
    if target == pred:
        dst_dir = vis_dirs['right_dm'] if class_names[target].upper() == 'DM' else vis_dirs['right_qr']
    else:
        if class_names[target].upper() == 'DM' and class_names[pred].upper() == 'QR':
            dst_dir = vis_dirs['wrong_dm_to_qr']
        elif class_names[target].upper() == 'QR' and class_names[pred].upper() == 'DM':
            dst_dir = vis_dirs['wrong_qr_to_dm']
        else:
            dst_dir = vis_dirs['wrong_dm_to_qr']
    dst_name = f'{index:05d}_{src.name}'
    try:
        shutil.copy2(src, dst_dir / dst_name)
    except Exception:
        pass


def freeze_batchnorm(module: torch.nn.Module) -> None:
    for m in module.modules():
        if isinstance(m, (torch.nn.BatchNorm1d, torch.nn.BatchNorm2d)):
            m.eval()
            for p in m.parameters():
                p.requires_grad_(False)
