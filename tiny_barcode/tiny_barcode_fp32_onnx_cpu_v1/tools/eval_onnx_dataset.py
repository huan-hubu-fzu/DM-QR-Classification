from __future__ import annotations

import argparse
import time
from pathlib import Path
from typing import Dict, List

import numpy as np

from common import (
    CLASS_NAMES,
    DEFAULT_ONNX,
    IMG_SIZE,
    IN_CHANS,
    INPUT_NORM,
    classification_metrics,
    discover_samples,
    preprocess_image,
    print_environment,
    resolve_data_root,
    resolve_result_dir,
    resolve_split_dir,
    save_json,
    softmax_np,
    tee_to_log,
    write_predictions_csv,
)


def parse_args():
    p = argparse.ArgumentParser(description='Evaluate FP32 ONNX model on DM/QR dataset with ONNX Runtime CPU.')
    p.add_argument('--onnx', type=str, default=str(DEFAULT_ONNX))
    p.add_argument('--data-root', type=str, default=None)
    p.add_argument('--split', type=str, default='test')
    p.add_argument('--result-dir', type=str, default=None)
    p.add_argument('--batch-size', type=int, default=1, help='Default 1 is latency-comparable with native C++ eval. Use larger values only if the ONNX was exported with dynamic batch or matching static batch.')
    p.add_argument('--img-size', type=int, default=IMG_SIZE)
    p.add_argument('--in-chans', type=int, default=IN_CHANS)
    p.add_argument('--input-norm', type=str, default=INPUT_NORM, choices=['minus_one_one', 'zero_one', 'none'])
    p.add_argument('--mode', choices=['single_thread', 'ort_default'], default='ort_default')
    return p.parse_args()


def create_session(onnx_path: Path, mode: str, result_dir: Path):
    import onnxruntime as ort

    so = ort.SessionOptions()
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    if mode == 'single_thread':
        so.intra_op_num_threads = 1
        so.inter_op_num_threads = 1
    so.optimized_model_filepath = str(result_dir / f'tiny_barcode_fp32_teacher_ort_optimized_eval_{mode}.onnx')
    return ort.InferenceSession(str(onnx_path), sess_options=so, providers=['CPUExecutionProvider'])


def batched(items, bs: int):
    for i in range(0, len(items), bs):
        yield i, items[i:i + bs]


def run_eval(args):
    onnx_path = Path(args.onnx)
    if not onnx_path.exists():
        raise FileNotFoundError(f'ONNX file not found: {onnx_path}. Run 00_export_onnx.bat first.')
    result_dir = resolve_result_dir(args.result_dir)
    data_root = resolve_data_root(args.data_root)
    split_dir = resolve_split_dir(data_root, args.split)
    samples, class_names = discover_samples(split_dir, CLASS_NAMES)

    print_environment()
    print('')
    print(f'ONNX          : {onnx_path}')
    print(f'Data root     : {data_root}')
    print(f'Split dir     : {split_dir}')
    print(f'Classes       : {class_names}')
    print(f'Samples       : {len(samples)}')
    print(f'Batch size    : {args.batch_size}')
    print(f'ORT mode      : {args.mode}')
    print('Timing note   : image decode/resize/normalize is reported separately; model latency excludes preprocessing.')

    t_pre0 = time.perf_counter()
    tensors: List[np.ndarray] = []
    targets: List[int] = []
    paths: List[Path] = []
    for p, target in samples:
        tensors.append(preprocess_image(p, args.img_size, args.in_chans, args.input_norm))
        targets.append(int(target))
        paths.append(p)
    preprocess_ms = (time.perf_counter() - t_pre0) * 1000.0
    print(f'Preprocess    : {preprocess_ms:.3f} ms total, {preprocess_ms / len(samples):.6f} ms/image')

    sess = create_session(onnx_path, args.mode, result_dir)
    input_name = sess.get_inputs()[0].name
    output_name = sess.get_outputs()[0].name
    print(f'Provider      : {sess.get_providers()}')
    print(f'Input name    : {input_name}')
    print(f'Output name   : {output_name}')

    # Warm up with the first sample/batch. Warmup is excluded from dataset timing.
    first_batch = np.stack(tensors[: max(1, min(args.batch_size, len(tensors)))], axis=0).astype(np.float32, copy=False)
    for _ in range(20):
        sess.run([output_name], {input_name: first_batch})

    y_pred: List[int] = []
    rows: List[Dict] = []
    total_infer_ms = 0.0
    for start_idx, chunk in batched(list(range(len(tensors))), args.batch_size):
        x = np.stack([tensors[i] for i in chunk], axis=0).astype(np.float32, copy=False)
        t0 = time.perf_counter()
        logits = sess.run([output_name], {input_name: x})[0]
        t1 = time.perf_counter()
        total_infer_ms += (t1 - t0) * 1000.0
        probs = softmax_np(logits)
        preds = np.argmax(logits, axis=1).astype(np.int64)
        for local_i, idx in enumerate(chunk):
            target_idx = int(targets[idx])
            pred_idx = int(preds[local_i])
            y_pred.append(pred_idx)
            row = {
                'index': idx,
                'path': str(paths[idx]),
                'target_idx': target_idx,
                'target_name': class_names[target_idx] if target_idx < len(class_names) else str(target_idx),
                'pred_idx': pred_idx,
                'pred_name': class_names[pred_idx] if pred_idx < len(class_names) else str(pred_idx),
                'correct': target_idx == pred_idx,
            }
            for ci, name in enumerate(class_names):
                row[f'prob_{name}'] = float(probs[local_i, ci])
            rows.append(row)

    metrics = classification_metrics(targets, y_pred, num_classes=len(class_names))
    avg_ms = total_infer_ms / max(len(samples), 1)
    throughput = 1000.0 / max(avg_ms, 1e-12)

    print('')
    print('=' * 78)
    print(f'Accuracy      : {metrics["accuracy"]:.4f}%')
    print(f'BalancedAcc   : {metrics["balanced_acc"]:.4f}%')
    print(f'Precision     : {metrics["precision"]:.4f}%')
    print(f'Recall        : {metrics["recall"]:.4f}%')
    print(f'F1            : {metrics["f1"]:.4f}%')
    print(f'Confusion     : {metrics["confusion_matrix"]}')
    print(f'Infer total   : {total_infer_ms:.3f} ms')
    print(f'Average       : {avg_ms:.6f} ms/image')
    print(f'Throughput    : {throughput:.2f} images/s')
    print(f'Preprocess    : {preprocess_ms:.3f} ms total, {preprocess_ms / len(samples):.6f} ms/image')
    print('=' * 78)

    write_predictions_csv(rows, result_dir / 'onnx_eval_predictions.csv', class_names)
    wrong_rows = [r for r in rows if not r['correct']]
    write_predictions_csv(wrong_rows, result_dir / 'onnx_eval_wrong_samples.csv', class_names)
    payload = {
        'onnx': str(onnx_path),
        'data_root': str(data_root),
        'split_dir': str(split_dir),
        'num_samples': len(samples),
        'batch_size': args.batch_size,
        'ort_mode': args.mode,
        'metrics': metrics,
        'infer_total_ms': total_infer_ms,
        'average_ms_per_image': avg_ms,
        'throughput_images_per_s': throughput,
        'preprocess_total_ms': preprocess_ms,
        'preprocess_ms_per_image': preprocess_ms / max(len(samples), 1),
    }
    save_json(payload, result_dir / 'onnx_eval_metrics.json')
    print(f'Metrics JSON  : {result_dir / "onnx_eval_metrics.json"}')
    print(f'Predictions   : {result_dir / "onnx_eval_predictions.csv"}')
    print(f'Wrong samples : {result_dir / "onnx_eval_wrong_samples.csv"}')


def main():
    args = parse_args()
    result_dir = resolve_result_dir(args.result_dir)
    with tee_to_log(result_dir / 'onnx_eval.txt'):
        run_eval(args)


if __name__ == '__main__':
    main()
