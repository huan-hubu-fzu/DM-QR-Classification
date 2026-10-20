from __future__ import annotations

import argparse
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Dict, List

import torch
import torch.nn as nn
from torch.utils.data import DataLoader
from tqdm import tqdm

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from BNN.models.tiny_barcode_bnn_qat import create_tiny_barcode_bnn_qat, estimate_mixed_precision_size_mb
from BNN.tiny_barcode_bnn.common import (
    BarcodeTestDataset,
    DEFAULT_CLASS_NAMES,
    TeeStream,
    checkpoint_brief,
    compute_metrics,
    copy_visualization,
    ensure_dir,
    get_device,
    init_visualization_dirs,
    load_state_flexible,
    model_kwargs_from_checkpoint,
    prepare_run_dir,
    resolve_split_dir,
    save_json,
    save_predictions_csv,
    save_wrong_csv,
    tqdm_console_stream,
)


def load_checkpoint(path: Path, device):
    try:
        return torch.load(path, map_location=device, weights_only=False)
    except TypeError:
        return torch.load(path, map_location=device)


def parse_args():
    parser = argparse.ArgumentParser(description='Test W1A4 mixed INT8+BNN fake-quant model')
    parser.add_argument('--data-root', type=str, default='data')
    parser.add_argument('--split', type=str, default='test')
    parser.add_argument('--checkpoint', type=str, default='BNN/checkpoints/bnn_w1a4/bnn_w1a4/best_bnn_qat.pth')
    parser.add_argument('--result-root', type=str, default='BNN/results/bnn_w1a4')
    parser.add_argument('--run-name', type=str, default=None)
    parser.add_argument('--latest-run-name', type=str, default='bnn_w1a4_test')
    parser.add_argument('--img-size', type=int, default=128)
    parser.add_argument('--input-norm', type=str, default='minus_one_one', choices=['minus_one_one', 'zero_one', 'none'])
    parser.add_argument('--batch-size', type=int, default=64)
    parser.add_argument('--num-workers', type=int, default=4)
    parser.add_argument('--device', type=str, default='auto')
    parser.add_argument('--save-visualization', action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument('--disable-fake-quant', action='store_true', help='Debug only: evaluate real-valued shadow model.')
    return parser.parse_args()


@torch.no_grad()
def run_test(args, device, result_dir: Path, archived_dir: Dict[str, str] | None):
    checkpoint_path = Path(args.checkpoint)
    if not checkpoint_path.exists():
        raise FileNotFoundError(f'Checkpoint not found: {checkpoint_path}')
    ckpt = load_checkpoint(checkpoint_path, device)
    ckpt_brief = checkpoint_brief(ckpt)
    model_kwargs = model_kwargs_from_checkpoint(ckpt)
    model = create_tiny_barcode_bnn_qat(**model_kwargs).to(device)
    load_result = load_state_flexible(model, ckpt, strict=False)
    missing = list(getattr(load_result, 'missing_keys', []))
    unexpected = list(getattr(load_result, 'unexpected_keys', []))
    model.eval()
    model.disable_observers()
    if args.disable_fake_quant:
        model.disable_fake_quant()
    else:
        model.enable_fake_quant()

    split_dir = resolve_split_dir(Path(args.data_root), args.split)
    dataset = BarcodeTestDataset(
        split_dir=split_dir,
        img_size=int(args.img_size),
        in_chans=int(model_kwargs.get('in_chans', 1)),
        class_names=DEFAULT_CLASS_NAMES,
        input_norm=args.input_norm,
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

    print(f'Device          : {device}')
    print(f'Checkpoint      : {checkpoint_path}')
    print(f'Checkpoint brief: {ckpt_brief}')
    print(f'Result dir      : {result_dir}')
    if archived_dir is not None:
        print(f'Archived previous result: {archived_dir["from"]} -> {archived_dir["to"]}')
    print(f'Data split dir  : {split_dir}')
    print(f'Classes         : {class_names}')
    print(f'Model kwargs    : {model_kwargs}')
    print(f'Estimated size  : {estimate_mixed_precision_size_mb(model):.4f} MB')
    print(f'Missing keys    : {len(missing)}')
    print(f'Unexpected keys : {len(unexpected)}')
    print(f'Fake quant      : {not args.disable_fake_quant}')

    sample_index = 0
    pbar = tqdm(loader, desc='Test', leave=False, file=tqdm_console_stream(), dynamic_ncols=True)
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
        logits_cpu = logits.detach().cpu().tolist()
        y_true.extend(targets_cpu)
        y_pred.extend(preds_cpu)

        for i in range(bs):
            target = int(targets_cpu[i])
            pred = int(preds_cpu[i])
            row = {
                'index': sample_index,
                'path': paths[i],
                'target': target,
                'pred': pred,
                'target_name': class_names[target],
                'pred_name': class_names[pred],
                'correct': int(target == pred),
                'loss': float(nn.functional.cross_entropy(logits[i:i + 1], targets[i:i + 1]).item()),
                'prob_DM': float(probs_cpu[i][0]),
                'prob_QR': float(probs_cpu[i][1]),
                'logit_DM': float(logits_cpu[i][0]),
                'logit_QR': float(logits_cpu[i][1]),
            }
            rows.append(row)
            if vis_dirs is not None:
                copy_visualization(paths[i], target, pred, sample_index, vis_dirs, class_names)
            sample_index += 1
        pbar.set_postfix(loss=f'{total_loss / max(total_n, 1):.4f}')

    metrics = compute_metrics(y_true, y_pred, num_classes=len(class_names))
    test_loss = total_loss / max(total_n, 1)
    save_json({
        'split': args.split,
        'checkpoint': str(checkpoint_path),
        'result_dir': str(result_dir),
        'num_samples': total_n,
        'test_loss': test_loss,
        'metrics': metrics,
        'class_names': class_names,
        'model_kwargs': model_kwargs,
        'checkpoint_brief': ckpt_brief,
        'estimated_mixed_precision_size_mb': estimate_mixed_precision_size_mb(model),
    }, result_dir / 'test_metrics.json')
    save_predictions_csv(rows, result_dir / 'test_predictions.csv', class_names)
    save_wrong_csv(rows, result_dir / 'test_wrong_samples.csv', class_names)

    if vis_dirs is not None:
        save_json({k: len(list(v.iterdir())) for k, v in vis_dirs.items()}, result_dir / 'visualization_summary.json')

    print('')
    print('=' * 78)
    print(f'Test Loss        : {test_loss:.6f}')
    print(f'Test Accuracy    : {metrics["accuracy"]:.4f}%')
    print(f'Test BalancedAcc : {metrics["balanced_acc"]:.4f}%')
    print(f'Test Precision   : {metrics["precision"]:.4f}%')
    print(f'Test Recall      : {metrics["recall"]:.4f}%')
    print(f'Test F1          : {metrics["f1"]:.4f}%')
    print(f'Confusion Matrix : {metrics.get("confusion_matrix")}')
    print('=' * 78)
    print(f'Test metrics     : {result_dir / "test_metrics.json"}')
    print(f'Predictions      : {result_dir / "test_predictions.csv"}')
    print(f'Wrong samples    : {result_dir / "test_wrong_samples.csv"}')
    if args.save_visualization:
        print(f'Visualization    : {result_dir / "visualization"}')


def main():
    args = parse_args()
    device = get_device(args.device)
    run_name = args.latest_run_name if args.run_name is None else args.run_name
    result_dir, archived_dir = prepare_run_dir(args.result_root, run_name)
    log_path = result_dir / 'test_log.txt'
    with log_path.open('w', encoding='utf-8') as log_file:
        tee_stdout = TeeStream(sys.stdout, log_file)
        tee_stderr = TeeStream(sys.stderr, log_file)
        with redirect_stdout(tee_stdout), redirect_stderr(tee_stderr):
            run_test(args, device, result_dir, archived_dir)


if __name__ == '__main__':
    main()
