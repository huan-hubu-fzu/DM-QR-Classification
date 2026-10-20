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

# Run from project root:
# python INT8/tiny_barcode_int8/test_int8_fakequant.py
PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from INT8.models.tiny_barcode_int8_qat import create_tiny_barcode_int8_qat
from INT8.quantization.int8_checkpoint import checkpoint_brief, preprocess_kwargs_from_checkpoint
from INT8.tiny_barcode_int8.common import (
    DEFAULT_CLASS_NAMES,
    BarcodeEvalDataset,
    TeeStream,
    compute_metrics,
    copy_visualization_image,
    get_device,
    init_visualization_dirs,
    prepare_fresh_dir,
    resolve_split_dir,
    save_json,
    save_predictions_csv,
    save_wrong_csv,
    tqdm_console_stream,
)


def parse_args():
    parser = argparse.ArgumentParser(description='Test INT8 fake-quant tiny barcode model')
    parser.add_argument('--data-root', type=str, default='data')
    parser.add_argument('--split', type=str, default='test')
    parser.add_argument('--checkpoint', type=str, default='INT8/checkpoints/int8_qat/int8_qat/best_int8_qat.pth')
    parser.add_argument('--result-root', type=str, default='INT8/results/int8_qat')
    parser.add_argument('--run-name', type=str, default=None)
    parser.add_argument('--latest-run-name', type=str, default='int8_qat_test')
    parser.add_argument('--img-size', type=int, default=128)
    parser.add_argument('--in-chans', type=int, default=1, choices=[1, 3])
    parser.add_argument('--input-norm', type=str, default='minus_one_one', choices=['minus_one_one', 'zero_one', 'none'])
    parser.add_argument('--batch-size', type=int, default=64)
    parser.add_argument('--num-workers', type=int, default=4)
    parser.add_argument('--device', type=str, default='auto')
    parser.add_argument('--save-visualization', action=argparse.BooleanOptionalAction, default=True)
    return parser.parse_args()


def model_kwargs_from_int8_ckpt(ckpt: Dict) -> Dict:
    kwargs = ckpt.get('model_kwargs') or {}
    if kwargs:
        return dict(kwargs)
    cfg = ckpt.get('model_config') or {}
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
def run_test(args, device, result_dir: Path, archived_dir: Dict[str, str] | None):
    checkpoint_path = Path(args.checkpoint)
    if not checkpoint_path.exists():
        raise FileNotFoundError(f'INT8 checkpoint not found: {checkpoint_path}')
    ckpt = torch.load(checkpoint_path, map_location=device)
    model_kwargs = model_kwargs_from_int8_ckpt(ckpt)
    model = create_tiny_barcode_int8_qat(**model_kwargs).to(device)
    load_result = model.load_state_dict(ckpt['model_state_dict'], strict=True)
    model.eval()
    model.freeze_bn()
    model.disable_observers()
    model.enable_fake_quant()

    preprocess_kwargs = preprocess_kwargs_from_checkpoint(
        ckpt,
        defaults={'img_size': args.img_size, 'in_chans': args.in_chans},
        input_norm=args.input_norm,
        ignore_ckpt_config=False,
    )
    # QAT checkpoint args may contain img_size; prefer it if present.
    train_args = ckpt.get('args', {}) if isinstance(ckpt, dict) else {}
    preprocess_kwargs['img_size'] = int(train_args.get('img_size', preprocess_kwargs['img_size']))
    preprocess_kwargs['in_chans'] = int(model_kwargs.get('in_chans', preprocess_kwargs['in_chans']))

    split_dir = resolve_split_dir(args.data_root, args.split)
    dataset = BarcodeEvalDataset(
        split_dir=split_dir,
        img_size=preprocess_kwargs['img_size'],
        in_chans=preprocess_kwargs['in_chans'],
        class_names=DEFAULT_CLASS_NAMES,
        input_norm=preprocess_kwargs['input_norm'],
    )
    loader = DataLoader(dataset, batch_size=args.batch_size, shuffle=False, num_workers=args.num_workers, pin_memory=str(device).startswith('cuda'))

    criterion = nn.CrossEntropyLoss()
    total_loss = 0.0
    total_n = 0
    y_true: List[int] = []
    y_pred: List[int] = []
    rows: List[Dict] = []
    class_names = dataset.classes
    vis_dirs = init_visualization_dirs(result_dir) if args.save_visualization else None

    print(f'Device          : {device}')
    print(f'Checkpoint      : {checkpoint_path}')
    print(f'Checkpoint brief: {checkpoint_brief(ckpt)}')
    print(f'Result dir      : {result_dir}')
    if archived_dir is not None:
        print(f'Archived previous test result: {archived_dir["from"]} -> {archived_dir["to"]}')
    print(f'Data split dir  : {split_dir}')
    print(f'Classes         : {class_names}')
    print(f'Model kwargs    : {model_kwargs}')
    print(f'Preprocess      : {preprocess_kwargs}')
    if list(getattr(load_result, 'missing_keys', [])) or list(getattr(load_result, 'unexpected_keys', [])):
        print(f'Load result: {load_result}')

    sample_index = 0
    for images, targets, paths in tqdm(loader, desc='Test INT8 fake-quant', leave=False, file=tqdm_console_stream(), dynamic_ncols=True):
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

    metrics = compute_metrics(y_true, y_pred, num_classes=len(class_names))
    test_loss = total_loss / max(total_n, 1)
    payload = {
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
        'checkpoint_brief': checkpoint_brief(ckpt),
    }
    save_json(payload, result_dir / 'test_metrics.json')
    save_predictions_csv(rows, result_dir / 'test_predictions.csv', class_names)
    save_wrong_csv(rows, result_dir / 'test_wrong_samples.csv', class_names)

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
    result_dir, archived_dir = prepare_fresh_dir(args.result_root, run_name)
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
