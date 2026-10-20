from __future__ import annotations

import argparse
import csv
import json
import time
from collections import defaultdict
from pathlib import Path
from typing import Dict, List

import numpy as np

from common import DEFAULT_ONNX, IMG_SIZE, IN_CHANS, print_environment, resolve_result_dir, save_json, tee_to_log


def parse_args():
    p = argparse.ArgumentParser(description='Profile FP32 ONNX Runtime CPU execution.')
    p.add_argument('--onnx', type=str, default=str(DEFAULT_ONNX))
    p.add_argument('--result-dir', type=str, default=None)
    p.add_argument('--batch-size', type=int, default=1)
    p.add_argument('--img-size', type=int, default=IMG_SIZE)
    p.add_argument('--in-chans', type=int, default=IN_CHANS)
    p.add_argument('--warmup', type=int, default=50)
    p.add_argument('--repeat', type=int, default=200)
    p.add_argument('--mode', choices=['single_thread', 'ort_default'], default='ort_default')
    return p.parse_args()


def create_session(onnx_path: Path, mode: str, result_dir: Path):
    import onnxruntime as ort

    so = ort.SessionOptions()
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    so.enable_profiling = True
    so.profile_file_prefix = str(result_dir / f'onnxruntime_profile_{mode}')
    if mode == 'single_thread':
        so.intra_op_num_threads = 1
        so.inter_op_num_threads = 1
    so.optimized_model_filepath = str(result_dir / f'tiny_barcode_fp32_teacher_ort_optimized_profile_{mode}.onnx')
    return ort.InferenceSession(str(onnx_path), sess_options=so, providers=['CPUExecutionProvider'])


def summarize_profile(profile_json_path: Path, csv_path: Path) -> List[Dict]:
    events = json.loads(Path(profile_json_path).read_text(encoding='utf-8'))
    rows_by_node: Dict[str, Dict] = {}
    for ev in events:
        if ev.get('cat') != 'Node':
            continue
        dur_us = float(ev.get('dur', 0.0))
        args = ev.get('args', {}) or {}
        op_name = args.get('op_name', '')
        provider = args.get('provider', '')
        name = ev.get('name', '')
        key = f'{name}|{op_name}|{provider}'
        if key not in rows_by_node:
            rows_by_node[key] = {
                'node_name': name,
                'op_name': op_name,
                'provider': provider,
                'count': 0,
                'total_us': 0.0,
            }
        rows_by_node[key]['count'] += 1
        rows_by_node[key]['total_us'] += dur_us
    rows = list(rows_by_node.values())
    for r in rows:
        r['avg_us'] = r['total_us'] / max(r['count'], 1)
        r['avg_ms'] = r['avg_us'] / 1000.0
        r['total_ms'] = r['total_us'] / 1000.0
    rows.sort(key=lambda r: r['total_us'], reverse=True)
    with Path(csv_path).open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=['node_name', 'op_name', 'provider', 'count', 'avg_ms', 'total_ms'])
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r.get(k, '') for k in ['node_name', 'op_name', 'provider', 'count', 'avg_ms', 'total_ms']})
    return rows


def run_profile(args):
    onnx_path = Path(args.onnx)
    if not onnx_path.exists():
        raise FileNotFoundError(f'ONNX file not found: {onnx_path}. Run 00_export_onnx.bat first.')
    result_dir = resolve_result_dir(args.result_dir)
    print_environment()
    print('')
    print(f'ONNX          : {onnx_path}')
    print(f'ORT mode      : {args.mode}')
    print(f'Warmup        : {args.warmup}')
    print(f'Repeat        : {args.repeat}')
    print(f'Batch size    : {args.batch_size}')

    rng = np.random.default_rng(20260811)
    x = rng.uniform(-1.0, 1.0, size=(args.batch_size, args.in_chans, args.img_size, args.img_size)).astype(np.float32)
    sess = create_session(onnx_path, args.mode, result_dir)
    input_name = sess.get_inputs()[0].name
    output_name = sess.get_outputs()[0].name
    print(f'Provider      : {sess.get_providers()}')

    for _ in range(args.warmup):
        sess.run([output_name], {input_name: x})
    t0 = time.perf_counter()
    for _ in range(args.repeat):
        y = sess.run([output_name], {input_name: x})[0]
    total_ms = (time.perf_counter() - t0) * 1000.0
    profile_path = Path(sess.end_profiling())
    copied_profile = result_dir / 'onnx_profile_events.json'
    copied_profile.write_text(profile_path.read_text(encoding='utf-8'), encoding='utf-8')

    rows = summarize_profile(copied_profile, result_dir / 'onnx_profile_nodes.csv')
    avg_ms = total_ms / max(args.repeat * args.batch_size, 1)
    print(f'Logits        : DM={float(y[0,0]):.8f} QR={float(y[0,1]):.8f}')
    print(f'Average       : {avg_ms:.6f} ms/image')
    print(f'Throughput    : {1000.0 / max(avg_ms, 1e-12):.2f} images/s')
    print(f'Profile JSON  : {copied_profile}')
    print(f'Profile CSV   : {result_dir / "onnx_profile_nodes.csv"}')
    print('')
    print('Top ONNX Runtime nodes by total time')
    print(f'{"op_name":<20} {"avg_ms":>12} {"count":>8} {"node_name"}')
    for r in rows[:20]:
        print(f'{r["op_name"]:<20} {r["avg_ms"]:>12.6f} {r["count"]:>8} {r["node_name"]}')

    save_json(
        {
            'onnx': str(onnx_path),
            'mode': args.mode,
            'warmup': args.warmup,
            'repeat': args.repeat,
            'batch_size': args.batch_size,
            'average_ms_per_image': avg_ms,
            'throughput_images_per_s': 1000.0 / max(avg_ms, 1e-12),
            'profile_json': str(copied_profile),
            'profile_csv': str(result_dir / 'onnx_profile_nodes.csv'),
        },
        result_dir / 'onnx_profile_summary.json',
    )


def main():
    args = parse_args()
    result_dir = resolve_result_dir(args.result_dir)
    with tee_to_log(result_dir / 'onnx_profile.txt'):
        run_profile(args)


if __name__ == '__main__':
    main()
