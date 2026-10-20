from __future__ import annotations

import argparse
import csv
import json
import statistics
import time
from pathlib import Path
from typing import List, Tuple

import numpy as np
from PIL import Image

from common import print_env_report, save_json, tee_to_log


IMG_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}
CLASS_NAMES = ["DM", "QR"]


def preprocess_image(path: Path, img_size: int = 128, in_chans: int = 1, input_norm: str = "minus_one_one") -> np.ndarray:
    image = Image.open(path)
    image = image.convert("L" if in_chans == 1 else "RGB")
    image = image.resize((img_size, img_size), Image.BILINEAR)
    arr = np.asarray(image).astype(np.float32) / 255.0
    if in_chans == 1:
        arr = arr[None, :, :]
    else:
        arr = arr.transpose(2, 0, 1)
    if input_norm in {"minus_one_one", "neg1_pos1"}:
        arr = (arr - 0.5) / 0.5
    elif input_norm in {"zero_one", "none"}:
        pass
    else:
        raise ValueError(f"Unsupported input_norm: {input_norm}")
    return arr[None, :, :, :].astype(np.float32, copy=False)


def collect_samples(data_root: Path, split: str, class_names: List[str]) -> Tuple[List[Tuple[Path, int]], List[str]]:
    split_dir_candidates = [data_root / split, data_root / split.lower(), data_root / split.upper()]
    split_dir = None
    for p in split_dir_candidates:
        if p.exists() and p.is_dir():
            split_dir = p
            break
    if split_dir is None:
        raise FileNotFoundError(f"Cannot find split directory. Tried: {[str(p) for p in split_dir_candidates]}")

    existing_dirs = {p.name.lower(): p for p in split_dir.iterdir() if p.is_dir()}
    classes = []
    class_dirs = []
    for name in class_names:
        p = existing_dirs.get(name.lower())
        if p is not None:
            classes.append(name.upper() if name.lower() in {"dm", "qr"} else p.name)
            class_dirs.append(p)
    if not classes:
        for p in sorted([p for p in split_dir.iterdir() if p.is_dir()], key=lambda x: x.name.lower()):
            classes.append(p.name)
            class_dirs.append(p)
    if not classes:
        raise FileNotFoundError(f"No class subdirectories found under: {split_dir}")

    samples: List[Tuple[Path, int]] = []
    for idx, class_dir in enumerate(class_dirs):
        for img_path in sorted(class_dir.rglob("*")):
            if img_path.is_file() and img_path.suffix.lower() in IMG_EXTENSIONS:
                samples.append((img_path, idx))
    if not samples:
        raise FileNotFoundError(f"No image files found under: {split_dir}")
    return samples, classes


def create_single_thread_session(onnx_path: Path, optimized_model_path: Path | None = None):
    import onnxruntime as ort

    so = ort.SessionOptions()
    so.intra_op_num_threads = 1
    so.inter_op_num_threads = 1
    so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    if optimized_model_path is not None:
        optimized_model_path.parent.mkdir(parents=True, exist_ok=True)
        so.optimized_model_filepath = str(optimized_model_path)
    # Disable spinning to make the measurement closer to an industrial "one core allocated" setting.
    # Some ORT versions may not support these keys; then the rest of strict single-thread setup still applies.
    try:
        so.add_session_config_entry("session.intra_op.allow_spinning", "0")
        so.add_session_config_entry("session.inter_op.allow_spinning", "0")
    except Exception:
        pass
    return ort.InferenceSession(str(onnx_path), sess_options=so, providers=["CPUExecutionProvider"])


def percentile(values: List[float], pct: float) -> float:
    if not values:
        return 0.0
    arr = sorted(values)
    k = (len(arr) - 1) * pct
    f = int(np.floor(k))
    c = int(np.ceil(k))
    if f == c:
        return float(arr[f])
    return float(arr[f] * (c - k) + arr[c] * (k - f))


def classification_metrics(y_true: List[int], y_pred: List[int], num_classes: int = 2) -> dict:
    cm = [[0 for _ in range(num_classes)] for _ in range(num_classes)]
    for t, p in zip(y_true, y_pred):
        cm[int(t)][int(p)] += 1
    total = sum(sum(row) for row in cm)
    correct = sum(cm[i][i] for i in range(num_classes))
    acc = correct / total * 100.0 if total else 0.0
    recalls = []
    precisions = []
    f1s = []
    for i in range(num_classes):
        tp = cm[i][i]
        fn = sum(cm[i][j] for j in range(num_classes) if j != i)
        fp = sum(cm[j][i] for j in range(num_classes) if j != i)
        recall = tp / (tp + fn) if tp + fn > 0 else 0.0
        precision = tp / (tp + fp) if tp + fp > 0 else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall > 0 else 0.0
        recalls.append(recall)
        precisions.append(precision)
        f1s.append(f1)
    return {
        "accuracy": acc,
        "balanced_acc": float(np.mean(recalls) * 100.0),
        "precision": float(np.mean(precisions) * 100.0),
        "recall": float(np.mean(recalls) * 100.0),
        "f1": float(np.mean(f1s) * 100.0),
        "confusion_matrix": cm,
    }


def run_random_benchmark(sess, input_name: str, output_name: str, shape: Tuple[int, ...], warmup: int, repeat: int) -> dict:
    rng = np.random.default_rng(12345)
    x = rng.standard_normal(shape).astype(np.float32)
    for _ in range(warmup):
        sess.run([output_name], {input_name: x})
    times_ms: List[float] = []
    last = None
    for _ in range(repeat):
        t0 = time.perf_counter()
        last = sess.run([output_name], {input_name: x})[0]
        t1 = time.perf_counter()
        times_ms.append((t1 - t0) * 1000.0 / shape[0])
    avg = float(statistics.mean(times_ms))
    result = {
        "mode": "strict_single_thread_random_bench",
        "warmup": warmup,
        "repeat": repeat,
        "batch_size": shape[0],
        "avg_ms_per_image": avg,
        "p50_ms_per_image": percentile(times_ms, 0.50),
        "p90_ms_per_image": percentile(times_ms, 0.90),
        "p99_ms_per_image": percentile(times_ms, 0.99),
        "throughput_images_per_s": 1000.0 / avg if avg > 0 else 0.0,
        "last_logits": last.reshape(-1).astype(float).tolist() if last is not None else [],
    }
    return result


def run_dataset_eval(sess, input_name: str, output_name: str, args, result_dir: Path) -> dict:
    data_root = Path(args.data_root)
    if not data_root.is_absolute():
        data_root = Path(args.project_dir) / data_root
    samples, classes = collect_samples(data_root, args.split, CLASS_NAMES)

    print(f"Data root     : {data_root}")
    print(f"Split         : {args.split}")
    print(f"Classes       : {classes}")
    print(f"Samples       : {len(samples)}")
    print("Timing note   : image decode/resize/normalize is reported separately; model latency excludes preprocessing.")

    x_list = []
    pre_t0 = time.perf_counter()
    for path, _target in samples:
        x_list.append(preprocess_image(path, args.img_size, args.in_chans, args.input_norm))
    pre_t1 = time.perf_counter()
    preprocess_ms = (pre_t1 - pre_t0) * 1000.0

    y_true: List[int] = []
    y_pred: List[int] = []
    pred_rows = []
    wrong_rows = []
    infer_times: List[float] = []

    # One warmup pass on the first real sample.
    for _ in range(args.eval_warmup):
        sess.run([output_name], {input_name: x_list[0]})

    infer_total_t0 = time.perf_counter()
    for (path, target), x in zip(samples, x_list):
        t0 = time.perf_counter()
        logits = sess.run([output_name], {input_name: x})[0][0]
        t1 = time.perf_counter()
        dt_ms = (t1 - t0) * 1000.0
        infer_times.append(dt_ms)
        pred = int(np.argmax(logits))
        target = int(target)
        y_true.append(target)
        y_pred.append(pred)
        row = {
            "path": str(path),
            "target": target,
            "target_name": classes[target],
            "pred": pred,
            "pred_name": classes[pred],
            "logit_DM": float(logits[0]),
            "logit_QR": float(logits[1]),
            "latency_ms": float(dt_ms),
        }
        pred_rows.append(row)
        if pred != target:
            wrong_rows.append(row)
    infer_total_t1 = time.perf_counter()

    metrics = classification_metrics(y_true, y_pred, num_classes=len(classes))
    avg_ms = float(statistics.mean(infer_times)) if infer_times else 0.0
    eval_result = {
        **metrics,
        "mode": "strict_single_thread_dataset_eval",
        "samples": len(samples),
        "classes": classes,
        "preprocess_total_ms": preprocess_ms,
        "preprocess_ms_per_image": preprocess_ms / max(len(samples), 1),
        "infer_total_ms_sum_individual": float(sum(infer_times)),
        "infer_total_ms_wall": float((infer_total_t1 - infer_total_t0) * 1000.0),
        "avg_ms_per_image": avg_ms,
        "p50_ms_per_image": percentile(infer_times, 0.50),
        "p90_ms_per_image": percentile(infer_times, 0.90),
        "p99_ms_per_image": percentile(infer_times, 0.99),
        "throughput_images_per_s": 1000.0 / avg_ms if avg_ms > 0 else 0.0,
    }

    pred_csv = result_dir / "onnx_eval_predictions.csv"
    wrong_csv = result_dir / "onnx_eval_wrong_samples.csv"
    with pred_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(pred_rows[0].keys()))
        writer.writeheader()
        writer.writerows(pred_rows)
    with wrong_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(pred_rows[0].keys()))
        writer.writeheader()
        writer.writerows(wrong_rows)

    save_json(eval_result, result_dir / "onnx_eval_metrics.json")
    print()
    print("=" * 78)
    print(f"Accuracy      : {eval_result['accuracy']:.4f}%")
    print(f"BalancedAcc   : {eval_result['balanced_acc']:.4f}%")
    print(f"Precision     : {eval_result['precision']:.4f}%")
    print(f"Recall        : {eval_result['recall']:.4f}%")
    print(f"F1            : {eval_result['f1']:.4f}%")
    print(f"Confusion     : {eval_result['confusion_matrix']}")
    print(f"Infer total   : {eval_result['infer_total_ms_sum_individual']:.3f} ms")
    print(f"Average       : {eval_result['avg_ms_per_image']:.6f} ms/image")
    print(f"P50/P90/P99   : {eval_result['p50_ms_per_image']:.6f} / {eval_result['p90_ms_per_image']:.6f} / {eval_result['p99_ms_per_image']:.6f} ms/image")
    print(f"Throughput    : {eval_result['throughput_images_per_s']:.2f} images/s")
    print(f"Preprocess    : {eval_result['preprocess_total_ms']:.3f} ms total, {eval_result['preprocess_ms_per_image']:.6f} ms/image")
    print("=" * 78)
    print(f"Metrics JSON  : {result_dir / 'onnx_eval_metrics.json'}")
    print(f"Predictions   : {pred_csv}")
    print(f"Wrong samples : {wrong_csv}")
    return eval_result


def parse_args():
    p = argparse.ArgumentParser(description="Strict single-thread ONNX Runtime CPU benchmark/eval")
    p.add_argument("--project-dir", type=str, default=None)
    p.add_argument("--onnx", type=str, default="onnx_models/tiny_barcode_fp32_teacher.onnx")
    p.add_argument("--result-dir", type=str, default="results/latest")
    p.add_argument("--data-root", type=str, default="data")
    p.add_argument("--split", type=str, default="test")
    p.add_argument("--img-size", type=int, default=128)
    p.add_argument("--in-chans", type=int, default=1)
    p.add_argument("--input-norm", type=str, default="minus_one_one")
    p.add_argument("--warmup", type=int, default=200)
    p.add_argument("--repeat", type=int, default=2000)
    p.add_argument("--eval-warmup", type=int, default=50)
    return p.parse_args()


def main_inner(args) -> None:
    import onnxruntime as ort

    project_dir = Path(args.project_dir).resolve() if args.project_dir else Path(__file__).resolve().parents[1]
    args.project_dir = str(project_dir)
    result_dir = (project_dir / args.result_dir).resolve() if not Path(args.result_dir).is_absolute() else Path(args.result_dir)
    result_dir.mkdir(parents=True, exist_ok=True)
    onnx_path = (project_dir / args.onnx).resolve() if not Path(args.onnx).is_absolute() else Path(args.onnx)
    if not onnx_path.exists():
        raise FileNotFoundError(f"ONNX model not found: {onnx_path}. Run 01_export_onnx.bat first.")

    print_env_report(project_dir)
    print()
    print(f"ONNX          : {onnx_path}")
    print(f"ONNX size MB  : {onnx_path.stat().st_size / 1024 / 1024:.6f}")
    print("ORT mode      : STRICT single_thread")
    print("Thread config : intra_op=1, inter_op=1, ORT_SEQUENTIAL, spinning=0")
    print("Provider      : CPUExecutionProvider only")
    print(f"Warmup        : {args.warmup}")
    print(f"Repeat        : {args.repeat}")

    optimized_model = result_dir / "tiny_barcode_fp32_teacher_ort_optimized_single_thread.onnx"
    sess = create_single_thread_session(onnx_path, optimized_model)
    print(f"Provider used : {sess.get_providers()}")
    input_name = sess.get_inputs()[0].name
    output_name = sess.get_outputs()[0].name
    shape = (1, args.in_chans, args.img_size, args.img_size)
    print(f"Input name    : {input_name}")
    print(f"Output name   : {output_name}")
    print(f"Input shape   : {shape}")

    bench = run_random_benchmark(sess, input_name, output_name, shape, args.warmup, args.repeat)
    save_json(bench, result_dir / "onnx_bench_single_thread.json")
    with (result_dir / "onnx_bench_single_thread.txt").open("w", encoding="utf-8") as f:
        for k, v in bench.items():
            f.write(f"{k}: {v}\n")

    print()
    print("=" * 78)
    print("Random input benchmark")
    print(f"Average       : {bench['avg_ms_per_image']:.6f} ms/image")
    print(f"P50           : {bench['p50_ms_per_image']:.6f} ms/image")
    print(f"P90           : {bench['p90_ms_per_image']:.6f} ms/image")
    print(f"P99           : {bench['p99_ms_per_image']:.6f} ms/image")
    print(f"Throughput    : {bench['throughput_images_per_s']:.2f} images/s")
    if len(bench.get("last_logits", [])) >= 2:
        logits = bench["last_logits"]
        print(f"Last logits   : DM={logits[0]:.8f} QR={logits[1]:.8f} pred={int(np.argmax(logits))}")
    print(f"JSON saved    : {result_dir / 'onnx_bench_single_thread.json'}")

    eval_result = run_dataset_eval(sess, input_name, output_name, args, result_dir)

    summary = {
        "strict_single_thread": True,
        "provider": sess.get_providers(),
        "onnx_path": str(onnx_path),
        "optimized_model_path": str(optimized_model),
        "random_bench": bench,
        "dataset_eval": eval_result,
    }
    save_json(summary, result_dir / "fp32_onnx_single_thread_summary.json")
    print(f"Summary JSON  : {result_dir / 'fp32_onnx_single_thread_summary.json'}")


def main() -> None:
    args = parse_args()
    project_dir = Path(args.project_dir).resolve() if args.project_dir else Path(__file__).resolve().parents[1]
    result_dir = (project_dir / args.result_dir).resolve() if not Path(args.result_dir).is_absolute() else Path(args.result_dir)
    result_dir.mkdir(parents=True, exist_ok=True)
    with tee_to_log(result_dir / "fp32_onnx_single_thread_log.txt"):
        main_inner(args)


if __name__ == "__main__":
    main()
