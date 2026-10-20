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
    fields = list(rows[0].keys())
    with path.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def get_device(device: str):
    if device == 'auto':
        return torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    return torch.device(device)


def set_seed(seed: int) -> None:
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


def prepare_fresh_dir(root: str | Path, run_name: str) -> tuple[Path, Dict[str, str] | None]:
    root = ensure_dir(root)
    result_dir = root / run_name
    archived_info = None
    if result_dir.exists():
        archive_dir = _next_archive_dir(result_dir)
        shutil.move(str(result_dir), str(archive_dir))
        archived_info = {'from': str(result_dir), 'to': str(archive_dir)}
    result_dir.mkdir(parents=True, exist_ok=False)
    return result_dir, archived_info


def resolve_split_dir(data_root: str | Path, split: str) -> Path:
    candidates = [Path(data_root) / split, Path(data_root) / split.lower(), Path(data_root) / split.upper()]
    for candidate in candidates:
        if candidate.exists() and candidate.is_dir():
            return candidate
    raise FileNotFoundError(f'Cannot find split directory. Tried: {[str(p) for p in candidates]}')


class BarcodeEvalDataset(Dataset):
    """Standalone evaluation dataset compatible with the FP32 test preprocessing."""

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
    try:
        from utils.metrics import classification_metrics

        metrics = classification_metrics(y_true, y_pred, num_classes=num_classes)
        if 'confusion_matrix' not in metrics:
            metrics['confusion_matrix'] = fallback_metrics(y_true, y_pred, num_classes)['confusion_matrix']
        return metrics
    except Exception:
        return fallback_metrics(y_true, y_pred, num_classes)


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
    save_predictions_csv([row for row in rows if not row['correct']], path, class_names)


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
    dst = dst_dir / f'{index:05d}_{src.name}'
    suffix_idx = 1
    while dst.exists():
        dst = dst_dir / f'{index:05d}_{src.stem}_{suffix_idx}{src.suffix}'
        suffix_idx += 1
    shutil.copy2(src, dst)
