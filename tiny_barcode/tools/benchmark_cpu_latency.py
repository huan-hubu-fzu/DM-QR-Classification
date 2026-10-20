#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Benchmark FP32 tiny_barcode vs mixed INT8+W1A1 tiny_barcode on CPU.

Usage from project root, for example:
    python tools/benchmark_cpu_latency.py \
      --fp32-checkpoint FP32/checkpoints/fp32_teacher/fp32_teacher/best_fp32_teacher.pth \
      --w1a1-checkpoint W1A1/checkpoints/w1a1_mid_only/w1a1_mid_only_v3_refine/best_bnn_qat.pth \
      --batch-sizes 1,8,32,64 --threads 1 --warmup 50 --iters 300

Important:
    This measures PyTorch CPU latency of the current model implementation.
    If W1A1 is still implemented with fake-quant / float Tensor ops, this is NOT a
    true bitpacked XNOR-popcount BNN deployment benchmark.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import platform
import statistics
import sys
import time
from pathlib import Path
from typing import Any, Dict, Iterable, Tuple

import torch
import torch.nn as nn


FP32_DEFAULT_KWARGS: Dict[str, Any] = {
    "variant": "tiny",
    "in_chans": 1,
    "num_classes": 2,
    "activation": "hardtanh",
    "dropout": 0.15,
    "pool_size": 2,
    "extra_blocks": 0,
    "head_type": "multiscale_gap_spatial2",
    "head_bn": True,
    "use_residual": False,
}

W1A1_DEFAULT_KWARGS: Dict[str, Any] = {
    "variant": "tiny",
    "in_chans": 1,
    "num_classes": 2,
    "activation": "hardtanh",
    "dropout": 0.15,
    "pool_size": 2,
    "extra_blocks": 0,
    "head_type": "multiscale_gap_spatial2",
    "head_bn": True,
    "use_residual": False,
    "binary_target_layers": ["stage2.1", "stage2.2", "stage3.1"],
    "activation_bits": 1,
    "quantize_input": True,
    "quantize_output": False,
    "binary_weight_scale": True,
}


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="CPU latency benchmark: FP32 vs mixed INT8+W1A1 tiny_barcode")
    p.add_argument("--project-root", type=str, default=".", help="tiny_barcode project root")
    p.add_argument("--fp32-checkpoint", type=str, required=True)
    p.add_argument("--w1a1-checkpoint", type=str, required=True)
    p.add_argument("--batch-sizes", type=str, default="1,8,32,64", help="comma-separated batch sizes")
    p.add_argument("--img-size", type=int, default=128)
    p.add_argument("--in-chans", type=int, default=1)
    p.add_argument("--warmup", type=int, default=50)
    p.add_argument("--iters", type=int, default=300)
    p.add_argument("--threads", type=int, default=1, help="torch intra-op threads; use 1 for stable single-request latency")
    p.add_argument("--inter-op-threads", type=int, default=1)
    p.add_argument("--output-csv", type=str, default="cpu_latency_compare.csv")
    p.add_argument("--save-json", type=str, default="cpu_latency_compare.json")
    p.add_argument("--channels-last", action="store_true", help="also put input/model in channels_last memory format")
    p.add_argument("--disable-w1a1-fake-quant", action="store_true", help="debug only: measure real-valued shadow path if supported")
    return p.parse_args()


def add_project_root(project_root: Path) -> None:
    root = project_root.resolve()
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))


def load_checkpoint(path: Path, device: torch.device) -> Any:
    try:
        return torch.load(path, map_location=device, weights_only=False)
    except TypeError:
        return torch.load(path, map_location=device)


def extract_state_dict(ckpt: Any) -> Dict[str, torch.Tensor]:
    if isinstance(ckpt, dict):
        for key in ("state_dict", "model_state_dict", "model", "net"):
            value = ckpt.get(key)
            if isinstance(value, dict):
                return value
        # Some checkpoints are themselves state_dict-like.
        if all(torch.is_tensor(v) for v in ckpt.values() if not isinstance(v, (dict, list, tuple))):
            return ckpt
    if isinstance(ckpt, nn.Module):
        return ckpt.state_dict()
    raise TypeError(f"Cannot extract state_dict from checkpoint type: {type(ckpt)}")


def clean_state_dict_keys(sd: Dict[str, torch.Tensor]) -> Dict[str, torch.Tensor]:
    cleaned: Dict[str, torch.Tensor] = {}
    prefixes = ("module.", "model.")
    for k, v in sd.items():
        nk = str(k)
        changed = True
        while changed:
            changed = False
            for prefix in prefixes:
                if nk.startswith(prefix):
                    nk = nk[len(prefix):]
                    changed = True
        cleaned[nk] = v
    return cleaned


def load_state_partial(model: nn.Module, ckpt: Any) -> Dict[str, Any]:
    src = clean_state_dict_keys(extract_state_dict(ckpt))
    dst = model.state_dict()
    matched: Dict[str, torch.Tensor] = {}
    skipped_missing = []
    skipped_shape = []
    for k, v in src.items():
        if k not in dst:
            skipped_missing.append(k)
            continue
        if tuple(v.shape) != tuple(dst[k].shape):
            skipped_shape.append((k, tuple(v.shape), tuple(dst[k].shape)))
            continue
        matched[k] = v
    result = model.load_state_dict(matched, strict=False)
    return {
        "loaded": len(matched),
        "num_skipped_missing_in_model": len(skipped_missing),
        "num_skipped_shape_mismatch": len(skipped_shape),
        "num_missing_keys_after_load": len(getattr(result, "missing_keys", [])),
        "num_unexpected_keys_after_load": len(getattr(result, "unexpected_keys", [])),
    }


def checkpoint_model_config(ckpt: Any, defaults: Dict[str, Any], kind: str) -> Dict[str, Any]:
    """Build a safe model-construction kwargs dict from checkpoint metadata.

    Several earlier checkpoints stored bookkeeping fields such as ``width`` or a
    stale ``use_residual=True`` flag.  The current FP32 factory intentionally
    disables the residual branch, so this benchmark must normalize those fields
    before calling the factory.
    """
    cfg = dict(defaults)
    if isinstance(ckpt, dict):
        raw = ckpt.get("model_config") or ckpt.get("config") or ckpt.get("model_kwargs")
        if isinstance(raw, dict):
            cfg.update(raw)

    # Older checkpoints may store width instead of variant.  Your tiny_barcode
    # mapping is width=32 -> tiny, width=48 -> small.
    width = cfg.get("width", None)
    if cfg.get("variant", None) in (None, "") and width is not None:
        try:
            cfg["variant"] = "small" if int(width) == 48 else "tiny"
        except Exception:
            cfg["variant"] = defaults.get("variant", "tiny")

    # Never pass width/mainline into the factories used by this benchmark.
    cfg.pop("width", None)
    cfg.pop("mainline", None)

    if kind == "fp32":
        # Your current FP32 teacher implementation explicitly rejects
        # use_residual=True.  Force the non-residual mainline so the benchmark
        # follows the supported FP32 teacher path.
        cfg["use_residual"] = False
        allowed = set(FP32_DEFAULT_KWARGS.keys())
    else:
        # W1A1 must remain activation_bits=1 for every binary target layer.
        cfg["activation_bits"] = 1
        allowed = set(W1A1_DEFAULT_KWARGS.keys())

    return {k: v for k, v in cfg.items() if k in allowed}


def build_fp32(ckpt: Any, device: torch.device, channels_last: bool) -> Tuple[nn.Module, Dict[str, Any], Dict[str, Any]]:
    from FP32.models.tiny_barcode_fp32_teacher import create_tiny_barcode_fp32_teacher

    kwargs = checkpoint_model_config(ckpt, FP32_DEFAULT_KWARGS, "fp32")
    model = create_tiny_barcode_fp32_teacher(**kwargs).to(device)
    load_report = load_state_partial(model, ckpt)
    model.eval()
    if channels_last:
        model = model.to(memory_format=torch.channels_last)
    return model, kwargs, load_report


def build_w1a1(ckpt: Any, device: torch.device, channels_last: bool, disable_fake_quant: bool) -> Tuple[nn.Module, Dict[str, Any], Dict[str, Any]]:
    from W1A1.models.tiny_barcode_w1a1 import create_tiny_barcode_w1a1

    kwargs = checkpoint_model_config(ckpt, W1A1_DEFAULT_KWARGS, "w1a1")
    kwargs["activation_bits"] = 1
    model = create_tiny_barcode_w1a1(**kwargs).to(device)
    load_report = load_state_partial(model, ckpt)
    model.eval()
    if hasattr(model, "disable_observers"):
        model.disable_observers()
    if disable_fake_quant and hasattr(model, "disable_fake_quant"):
        model.disable_fake_quant()
    elif hasattr(model, "enable_fake_quant"):
        model.enable_fake_quant()
    if channels_last:
        model = model.to(memory_format=torch.channels_last)
    return model, kwargs, load_report


def percentile(values: Iterable[float], p: float) -> float:
    xs = sorted(values)
    if not xs:
        return float("nan")
    k = (len(xs) - 1) * p / 100.0
    lo = int(k)
    hi = min(lo + 1, len(xs) - 1)
    w = k - lo
    return xs[lo] * (1.0 - w) + xs[hi] * w


def bench_model(model: nn.Module, x: torch.Tensor, warmup: int, iters: int) -> Dict[str, float]:
    # Stabilize CPU benchmark by avoiding autograd and timing only model forward.
    with torch.inference_mode():
        for _ in range(max(0, warmup)):
            _ = model(x)

        times_ms = []
        for _ in range(max(1, iters)):
            t0 = time.perf_counter()
            _ = model(x)
            t1 = time.perf_counter()
            times_ms.append((t1 - t0) * 1000.0)

    bsz = int(x.shape[0])
    median_ms = statistics.median(times_ms)
    mean_ms = statistics.fmean(times_ms)
    p90_ms = percentile(times_ms, 90)
    p95_ms = percentile(times_ms, 95)
    return {
        "batch": bsz,
        "median_batch_ms": median_ms,
        "mean_batch_ms": mean_ms,
        "p90_batch_ms": p90_ms,
        "p95_batch_ms": p95_ms,
        "median_image_ms": median_ms / bsz,
        "mean_image_ms": mean_ms / bsz,
        "median_fps": 1000.0 * bsz / median_ms if median_ms > 0 else float("inf"),
    }


def main() -> None:
    args = parse_args()
    project_root = Path(args.project_root)
    add_project_root(project_root)

    os.environ.setdefault("OMP_NUM_THREADS", str(args.threads))
    os.environ.setdefault("MKL_NUM_THREADS", str(args.threads))
    torch.set_num_threads(int(args.threads))
    try:
        torch.set_num_interop_threads(int(args.inter_op_threads))
    except RuntimeError:
        pass

    device = torch.device("cpu")
    fp32_ckpt = load_checkpoint(Path(args.fp32_checkpoint), device)
    w1a1_ckpt = load_checkpoint(Path(args.w1a1_checkpoint), device)

    fp32_model, fp32_kwargs, fp32_load = build_fp32(fp32_ckpt, device, args.channels_last)
    w1a1_model, w1a1_kwargs, w1a1_load = build_w1a1(w1a1_ckpt, device, args.channels_last, args.disable_w1a1_fake_quant)

    batch_sizes = [int(x.strip()) for x in args.batch_sizes.split(",") if x.strip()]
    rows = []

    print("=" * 100)
    print("CPU latency benchmark: FP32 vs mixed INT8+W1A1")
    print(f"Python                 : {platform.python_version()}")
    print(f"PyTorch                : {torch.__version__}")
    print(f"CPU                    : {platform.processor() or platform.machine()}")
    print(f"torch num_threads      : {torch.get_num_threads()}")
    print(f"channels_last          : {args.channels_last}")
    print(f"W1A1 fake quant disabled: {args.disable_w1a1_fake_quant}")
    print(f"FP32 kwargs            : {fp32_kwargs}")
    print(f"FP32 load              : {fp32_load}")
    print(f"W1A1 kwargs            : {w1a1_kwargs}")
    print(f"W1A1 load              : {w1a1_load}")
    print("=" * 100)

    for bsz in batch_sizes:
        x = torch.rand(bsz, int(args.in_chans), int(args.img_size), int(args.img_size), device=device)
        # Match your default test preprocessing range [-1, 1].
        x = x.mul(2.0).sub(1.0)
        if args.channels_last:
            x = x.contiguous(memory_format=torch.channels_last)

        fp = bench_model(fp32_model, x, args.warmup, args.iters)
        bw = bench_model(w1a1_model, x, args.warmup, args.iters)
        speedup = fp["median_batch_ms"] / bw["median_batch_ms"] if bw["median_batch_ms"] > 0 else float("inf")
        size_ratio_vs_fp32 = 1.2816 / 0.1335
        row = {
            "batch": bsz,
            "fp32_median_batch_ms": fp["median_batch_ms"],
            "w1a1_median_batch_ms": bw["median_batch_ms"],
            "speedup_fp32_over_w1a1": speedup,
            "fp32_median_image_ms": fp["median_image_ms"],
            "w1a1_median_image_ms": bw["median_image_ms"],
            "fp32_median_fps": fp["median_fps"],
            "w1a1_median_fps": bw["median_fps"],
            "fp32_p95_batch_ms": fp["p95_batch_ms"],
            "w1a1_p95_batch_ms": bw["p95_batch_ms"],
            "model_size_ratio_fp32_over_w1a1_from_logs": size_ratio_vs_fp32,
        }
        rows.append(row)
        print(
            f"batch={bsz:<4d} | "
            f"FP32 median={row['fp32_median_batch_ms']:.4f} ms "
            f"({row['fp32_median_image_ms']:.4f} ms/img) | "
            f"W1A1 median={row['w1a1_median_batch_ms']:.4f} ms "
            f"({row['w1a1_median_image_ms']:.4f} ms/img) | "
            f"speedup={row['speedup_fp32_over_w1a1']:.3f}x"
        )

    out_csv = Path(args.output_csv)
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    out_json = Path(args.save_json)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    with out_json.open("w", encoding="utf-8") as f:
        json.dump({"args": vars(args), "rows": rows}, f, ensure_ascii=False, indent=2)

    print("=" * 100)
    print(f"Saved CSV : {out_csv}")
    print(f"Saved JSON: {out_json}")
    print("Note: W1A1 PyTorch fake-quant latency is not the same as true bitpacked XNOR-popcount deployment latency.")


if __name__ == "__main__":
    main()
