from __future__ import annotations

import argparse
import statistics
import time
from pathlib import Path
from typing import Dict, List

import numpy as np

from common import DEFAULT_ONNX, IMG_SIZE, IN_CHANS, print_environment, resolve_result_dir, save_json, tee_to_log


def parse_args():
    p = argparse.ArgumentParser(description='Benchmark FP32 ONNX model on CPU with ONNX Runtime.')
    p.add_argument('--onnx', type=str, default=str(DEFAULT_ONNX))
    p.add_argument('--result-dir', type=str, default=None)
    p.add_argument('--batch-size', type=int, default=1)
    p.add_argument('--img-size', type=int, default=IMG_SIZE)
    p.add_argument('--in-chans', type=int, default=IN_CHANS)
    p.add_argument('--warmup', type=int, default=200)
    p.add_argument('--repeat', type=int, default=2000)
    p.add_argument('--mode', choices=['single_thread', 'ort_default', 'both'], default='both')
    p.add_argument('--save-optimized-model', action='store_true', default=True)
    return p.parse_args()


def create_session(onnx_path: Path, mode: str, result_dir: Path, save_optimized_model: bool):
    import onnxruntime as ort

    so = ort.SessionOptions()
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    # For this small fixed-shape CNN, sequential execution avoids inter-op scheduling overhead.
    so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    if mode == 'single_thread':
        so.intra_op_num_threads = 1
        so.inter_op_num_threads = 1
    elif mode == 'ort_default':
        # Leave ORT threading defaults untouched. ORT generally chooses fast CPU defaults.
        pass
    else:
        raise ValueError(mode)
    if save_optimized_model:
        so.optimized_model_filepath = str(result_dir / f'tiny_barcode_fp32_teacher_ort_optimized_{mode}.onnx')
    return ort.InferenceSession(str(onnx_path), sess_options=so, providers=['CPUExecutionProvider'])


def bench_one_mode(args, mode: str, x: np.ndarray, result_dir: Path) -> Dict:
    onnx_path = Path(args.onnx)
    sess = create_session(onnx_path, mode, result_dir, args.save_optimized_model)
    input_name = sess.get_inputs()[0].name
    output_name = sess.get_outputs()[0].name

    print('')
    print('=' * 78)
    print(f'Mode          : {mode}')
    print(f'Provider      : {sess.get_providers()}')
    print(f'Input name    : {input_name}')
    print(f'Output name   : {output_name}')
    print(f'Warmup        : {args.warmup}')
    print(f'Repeat        : {args.repeat}')
    print(f'Batch size    : {args.batch_size}')

    for _ in range(args.warmup):
        sess.run([output_name], {input_name: x})

    times_ms: List[float] = []
    last_logits = None
    start_all = time.perf_counter()
    for _ in range(args.repeat):
        t0 = time.perf_counter()
        last_logits = sess.run([output_name], {input_name: x})[0]
        t1 = time.perf_counter()
        times_ms.append((t1 - t0) * 1000.0)
    total_ms = (time.perf_counter() - start_all) * 1000.0

    per_call_avg = total_ms / max(args.repeat, 1)
    per_image_avg = per_call_avg / max(args.batch_size, 1)
    p50 = statistics.median(times_ms) / max(args.batch_size, 1)
    p90 = float(np.percentile(times_ms, 90)) / max(args.batch_size, 1)
    p99 = float(np.percentile(times_ms, 99)) / max(args.batch_size, 1)
    throughput = 1000.0 / max(per_image_avg, 1e-12)
    pred = int(np.argmax(last_logits[0])) if last_logits is not None else -1

    print(f'Last logits   : DM={float(last_logits[0,0]):.8f} QR={float(last_logits[0,1]):.8f} pred={pred}')
    print(f'Average       : {per_image_avg:.6f} ms/image')
    print(f'P50           : {p50:.6f} ms/image')
    print(f'P90           : {p90:.6f} ms/image')
    print(f'P99           : {p99:.6f} ms/image')
    print(f'Throughput    : {throughput:.2f} images/s')

    return {
        'mode': mode,
        'providers': sess.get_providers(),
        'warmup': args.warmup,
        'repeat': args.repeat,
        'batch_size': args.batch_size,
        'total_ms': total_ms,
        'average_ms_per_image': per_image_avg,
        'p50_ms_per_image': p50,
        'p90_ms_per_image': p90,
        'p99_ms_per_image': p99,
        'throughput_images_per_s': throughput,
        'last_logits': last_logits[0].astype(float).tolist() if last_logits is not None else None,
        'pred_idx': pred,
    }


def run_bench(args):
    onnx_path = Path(args.onnx)
    if not onnx_path.exists():
        raise FileNotFoundError(f'ONNX file not found: {onnx_path}. Run 00_export_onnx.bat first.')
    result_dir = resolve_result_dir(args.result_dir)
    print_environment()
    print('')
    print(f'ONNX          : {onnx_path}')
    print(f'ONNX size MB  : {onnx_path.stat().st_size / 1024 / 1024:.6f}')
    rng = np.random.default_rng(20260811)
    x = rng.uniform(-1.0, 1.0, size=(args.batch_size, args.in_chans, args.img_size, args.img_size)).astype(np.float32)

    modes = ['single_thread', 'ort_default'] if args.mode == 'both' else [args.mode]
    results = [bench_one_mode(args, m, x, result_dir) for m in modes]
    save_json({'onnx': str(onnx_path), 'results': results}, result_dir / 'onnx_bench.json')
    print('')
    print(f'JSON saved     : {result_dir / "onnx_bench.json"}')


def main():
    args = parse_args()
    result_dir = resolve_result_dir(args.result_dir)
    with tee_to_log(result_dir / 'onnx_bench.txt'):
        run_bench(args)


if __name__ == '__main__':
    main()
