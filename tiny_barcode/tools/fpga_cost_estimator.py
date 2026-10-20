#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FPGA-oriented cost estimator for tiny_barcode FP32 / INT8 / INT8+W1A1 models.

What this script does:
  1) Builds your existing models by reusing tools/benchmark_cpu_latency.py when possible.
  2) Runs one dummy forward pass and records Conv/Linear-like layer shapes via hooks.
  3) Estimates bit-level compute/storage cost and simple FPGA proxy cycles.
  4) Exports per-layer CSV and summary JSON.

Important:
  - This is NOT a real FPGA timing report.
  - It is much closer to FPGA reasoning than PyTorch CPU latency because it models
    W1A1 layers as XNOR-popcount style bit-parallel layers.
  - Final numbers depend heavily on PE/SIMD/clock assumptions. Tune them to match
    your intended FPGA resource budget.
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import inspect
import json
import math
import os
import sys
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import torch
import torch.nn as nn


# -----------------------------
# Utilities
# -----------------------------


def _as_path(p: Optional[str]) -> Optional[Path]:
    if p is None or str(p).strip() == "":
        return None
    return Path(p).expanduser().resolve()


def _parse_shape(s: str) -> Tuple[int, int, int, int]:
    parts = [int(x.strip()) for x in s.replace("x", ",").split(",") if x.strip()]
    if len(parts) == 3:
        return (1, parts[0], parts[1], parts[2])
    if len(parts) == 4:
        return tuple(parts)  # type: ignore[return-value]
    raise ValueError("--input-shape must be C,H,W or N,C,H,W, e.g. 1,128,128 or 1,1,128,128")


def _split_csv(s: str) -> List[str]:
    if s is None:
        return []
    return [x.strip() for x in s.split(",") if x.strip()]


def _ceil_div(a: int, b: int) -> int:
    if b <= 0:
        raise ValueError("division parameter must be > 0")
    return int(math.ceil(float(a) / float(b)))


def _numel_shape(shape: Sequence[int]) -> int:
    n = 1
    for v in shape:
        n *= int(v)
    return int(n)


def _format_int(x: int) -> str:
    return f"{int(x):,}"


def _format_float(x: float, ndigits: int = 4) -> str:
    return f"{float(x):.{ndigits}f}"


def _safe_getattr(obj: Any, names: Iterable[str], default: Any = None) -> Any:
    for name in names:
        if hasattr(obj, name):
            return getattr(obj, name)
    return default


def _module_is_leaf(module: nn.Module) -> bool:
    return len(list(module.children())) == 0


def _first_tensor(x: Any) -> Optional[torch.Tensor]:
    if isinstance(x, torch.Tensor):
        return x
    if isinstance(x, (list, tuple)):
        for item in x:
            t = _first_tensor(item)
            if t is not None:
                return t
    if isinstance(x, dict):
        for item in x.values():
            t = _first_tensor(item)
            if t is not None:
                return t
    return None


def _module_class_name(module: nn.Module) -> str:
    return module.__class__.__name__


# -----------------------------
# Model loading
# -----------------------------


def _import_python_file(module_name: str, file_path: Path):
    spec = importlib.util.spec_from_file_location(module_name, str(file_path))
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot import {file_path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = mod
    spec.loader.exec_module(mod)
    return mod



def _load_checkpoint_object(checkpoint: Any, device: torch.device) -> Any:
    """Load .pth/.pt checkpoint paths before passing them to project builders."""
    if checkpoint is None:
        return None
    if isinstance(checkpoint, (str, os.PathLike, Path)):
        ckpt_path = Path(checkpoint).expanduser().resolve()
        if not ckpt_path.exists():
            raise FileNotFoundError(f"Checkpoint does not exist: {ckpt_path}")
        # PyTorch versions differ on weights_only support/defaults, so keep this tolerant.
        try:
            return torch.load(str(ckpt_path), map_location=device, weights_only=False)
        except TypeError:
            return torch.load(str(ckpt_path), map_location=device)
    return checkpoint


def _normalize_builder_output(out: Any, fn: Any) -> Tuple[nn.Module, Dict[str, Any]]:
    """Normalize build_fp32/build_w1a1 returns to (model, meta)."""
    if isinstance(out, tuple):
        if len(out) == 3:
            model, meta, load_info = out
            return model, {"builder_meta": meta, "load_info": load_info}
        if len(out) == 2:
            model, meta = out
            if isinstance(meta, dict):
                return model, meta
            return model, {"builder_meta": meta}
    raise RuntimeError(f"Unexpected builder return format from {fn}: {type(out)}")


def _call_builder(fn, checkpoint, device, channels_last, disable_fake_quant=False):
    """
    Compatible wrapper for tools/benchmark_cpu_latency.py builders.

    Known local signatures:
      build_fp32(ckpt, device, channels_last)
      build_w1a1(ckpt, device, channels_last, disable_fake_quant)
    """
    ckpt_obj = _load_checkpoint_object(checkpoint, device)
    sig = inspect.signature(fn)
    params = list(sig.parameters.keys())

    kwargs = {}
    for name in params:
        lname = name.lower()
        if lname in ("checkpoint", "checkpoint_path", "ckpt", "ckpt_path"):
            kwargs[name] = ckpt_obj
        elif lname == "device":
            kwargs[name] = device
        elif lname == "channels_last":
            kwargs[name] = channels_last
        elif lname in ("disable_fake_quant", "disable_quant", "fake_quant_off"):
            kwargs[name] = disable_fake_quant

    errors = []
    try:
        return _normalize_builder_output(fn(**kwargs), fn)
    except TypeError as e:
        errors.append(e)

    candidates = [
        (ckpt_obj, device, channels_last, disable_fake_quant),
        (ckpt_obj, device, channels_last),
        (ckpt_obj, device),
    ]

    for args in candidates:
        try:
            return _normalize_builder_output(fn(*args), fn)
        except TypeError as e:
            errors.append(e)

    raise RuntimeError(f"Could not call builder {fn}. Last errors: {errors[-3:]}")


def build_model_from_project(
    project_root: Path,
    kind: str,
    checkpoint: Optional[Path],
    device: torch.device,
    channels_last: bool,
    disable_fake_quant: bool,
):
    """Reuse the user's existing benchmark script if available."""
    sys.path.insert(0, str(project_root))
    sys.path.insert(0, str(project_root / "tools"))

    bench_path = project_root / "tools" / "benchmark_cpu_latency.py"
    if not bench_path.exists():
        raise FileNotFoundError(
            f"Cannot find {bench_path}. Put this script under tools/ or pass the correct --project-root."
        )

    bench = _import_python_file("tiny_barcode_benchmark_cpu_latency_for_estimator", bench_path)

    if kind == "fp32":
        if not hasattr(bench, "build_fp32"):
            raise AttributeError("tools/benchmark_cpu_latency.py has no build_fp32 function")
        model, meta = _call_builder(bench.build_fp32, checkpoint, device, channels_last, disable_fake_quant=False)
    elif kind == "w1a1":
        if not hasattr(bench, "build_w1a1"):
            raise AttributeError("tools/benchmark_cpu_latency.py has no build_w1a1 function")
        model, meta = _call_builder(bench.build_w1a1, checkpoint, device, channels_last, disable_fake_quant=disable_fake_quant)
    else:
        raise ValueError(f"Unknown kind: {kind}")

    model.eval().to(device)
    if channels_last:
        model = model.to(memory_format=torch.channels_last)

    # For shape tracing, fake quant on/off should not affect layer shapes. Disabling it often makes tracing faster.
    if disable_fake_quant:
        for meth in ["disable_fake_quant", "disable_quant", "disable_observer"]:
            if hasattr(model, meth):
                try:
                    getattr(model, meth)()
                except Exception:
                    pass
        for m in model.modules():
            for meth in ["disable_fake_quant", "disable_observer"]:
                if hasattr(m, meth):
                    try:
                        getattr(m, meth)()
                    except Exception:
                        pass

    return model, meta


# -----------------------------
# Layer tracing and estimation
# -----------------------------


@dataclass
class LayerRecord:
    index: int
    name: str
    module_type: str
    layer_kind: str  # conv2d / linear
    precision: str  # fp32 / int8 / w1a1
    input_shape: str
    output_shape: str
    cin: int
    cout: int
    groups: int
    kernel_h: int
    kernel_w: int
    stride_h: int
    stride_w: int
    hout: int
    wout: int
    reduction: int
    ops_per_image: int
    weight_params: int
    weight_bits: int
    input_activation_bits_per_image: int
    output_activation_bits_per_image: int
    pe: int
    simd: int
    estimated_cycles_per_image: int
    estimated_latency_ms: float
    note: str


def _looks_conv_like(module: nn.Module, inp: torch.Tensor, out: torch.Tensor) -> bool:
    w = getattr(module, "weight", None)
    return isinstance(w, torch.Tensor) and w.ndim == 4 and inp.ndim == 4 and out.ndim == 4


def _looks_linear_like(module: nn.Module, inp: torch.Tensor, out: torch.Tensor) -> bool:
    w = getattr(module, "weight", None)
    return isinstance(w, torch.Tensor) and w.ndim == 2 and out.ndim in (2, 3)


def _name_matches_any(name: str, patterns: Sequence[str]) -> bool:
    if not patterns:
        return False
    lname = name.lower()
    for p in patterns:
        p = p.strip().lower()
        if p and p in lname:
            return True
    return False


def _infer_precision(
    model_kind: str,
    name: str,
    module: nn.Module,
    binary_layers: Sequence[str],
    force_all_w1a1: bool,
) -> str:
    if model_kind == "fp32":
        return "fp32"

    if force_all_w1a1:
        return "w1a1"

    cls = _module_class_name(module).lower()
    if _name_matches_any(name, binary_layers):
        return "w1a1"
    if "binary" in cls or "binar" in cls or "w1a1" in cls or "xnor" in cls:
        return "w1a1"

    # Attribute-based fallback. Avoid trusting only one attr; many fake-quant modules use different names.
    attr_candidates = [
        "weight_bits", "w_bits", "w_bit", "bit_width", "weight_bit_width",
        "activation_bits", "a_bits", "a_bit", "act_bit_width",
    ]
    vals = []
    for a in attr_candidates:
        if hasattr(module, a):
            try:
                v = getattr(module, a)
                if isinstance(v, torch.Tensor):
                    v = int(v.item())
                if isinstance(v, (int, float)):
                    vals.append(int(v))
            except Exception:
                pass
    if vals and min(vals) <= 1:
        return "w1a1"

    return "int8"


def _precision_bits(precision: str) -> Tuple[int, int]:
    if precision == "fp32":
        return 32, 32
    if precision == "int8":
        return 8, 8
    if precision == "w1a1":
        return 1, 1
    raise ValueError(f"Unknown precision {precision}")


def _pe_simd_for_precision(
    precision: str,
    args: argparse.Namespace,
) -> Tuple[int, int]:
    if precision == "fp32":
        return int(args.fp32_pe), int(args.fp32_simd)
    if precision == "int8":
        return int(args.int8_pe), int(args.int8_simd)
    if precision == "w1a1":
        return int(args.bnn_pe), int(args.bnn_simd)
    raise ValueError(f"Unknown precision {precision}")


def _estimate_cycles_conv(hout: int, wout: int, cout: int, reduction: int, pe: int, simd: int) -> int:
    # FINN-style folded dataflow proxy:
    # cycles ~= spatial positions * folded output-channel groups * folded input-reduction groups.
    return int(hout * wout * _ceil_div(cout, pe) * _ceil_div(reduction, simd))


def _estimate_cycles_linear(cout: int, reduction: int, pe: int, simd: int) -> int:
    return int(_ceil_div(cout, pe) * _ceil_div(reduction, simd))


def trace_and_estimate(
    model: nn.Module,
    model_kind: str,
    input_shape: Tuple[int, int, int, int],
    device: torch.device,
    args: argparse.Namespace,
) -> List[LayerRecord]:
    records: List[LayerRecord] = []
    handles = []
    binary_layers = _split_csv(args.binary_layers)

    def make_hook(name: str):
        def hook(module: nn.Module, inputs: Tuple[Any, ...], output: Any):
            inp = _first_tensor(inputs)
            out = _first_tensor(output)
            if inp is None or out is None:
                return
            if not isinstance(inp, torch.Tensor) or not isinstance(out, torch.Tensor):
                return

            layer_kind: Optional[str] = None
            if isinstance(module, nn.Conv2d) or _looks_conv_like(module, inp, out):
                layer_kind = "conv2d"
            elif isinstance(module, nn.Linear) or _looks_linear_like(module, inp, out):
                layer_kind = "linear"
            else:
                return

            precision = _infer_precision(
                model_kind=model_kind,
                name=name,
                module=module,
                binary_layers=binary_layers,
                force_all_w1a1=bool(args.force_all_w1a1),
            )
            w_bits, a_bits = _precision_bits(precision)
            pe, simd = _pe_simd_for_precision(precision, args)

            weight = getattr(module, "weight", None)
            if not isinstance(weight, torch.Tensor):
                return

            in_shape = tuple(int(x) for x in inp.shape)
            out_shape = tuple(int(x) for x in out.shape)
            batch = int(out_shape[0]) if len(out_shape) >= 1 else 1
            batch = max(batch, 1)

            if layer_kind == "conv2d":
                cout = int(weight.shape[0])
                cin_per_group = int(weight.shape[1])
                kh = int(weight.shape[2])
                kw = int(weight.shape[3])
                groups = int(getattr(module, "groups", 1))
                cin = cin_per_group * groups
                hout = int(out_shape[2])
                wout = int(out_shape[3])
                stride = getattr(module, "stride", (1, 1))
                if isinstance(stride, int):
                    stride_h, stride_w = stride, stride
                else:
                    stride_h, stride_w = int(stride[0]), int(stride[1])

                reduction = int(cin_per_group * kh * kw)
                ops_per_image = int(hout * wout * cout * reduction)
                cycles = _estimate_cycles_conv(hout, wout, cout, reduction, pe, simd)
                note = "depthwise/grouped conv" if groups != 1 else ""

            else:  # linear
                cout = int(weight.shape[0])
                cin = int(weight.shape[1])
                groups = 1
                kh = kw = stride_h = stride_w = 1
                hout = wout = 1
                reduction = cin
                # If output is [N, T, C], count T positions per image.
                extra_positions = 1
                if len(out_shape) == 3:
                    extra_positions = int(out_shape[1])
                ops_per_image = int(extra_positions * cout * reduction)
                cycles = int(extra_positions * _estimate_cycles_linear(cout, reduction, pe, simd))
                note = ""

            weight_params = int(weight.numel())
            weight_bits = int(weight_params * w_bits)
            input_act_per_image = int(_numel_shape(in_shape[1:]) * a_bits) if len(in_shape) >= 2 else 0
            output_act_per_image = int(_numel_shape(out_shape[1:]) * a_bits) if len(out_shape) >= 2 else 0
            latency_ms = float(cycles) / (float(args.clock_mhz) * 1_000_000.0) * 1000.0

            records.append(
                LayerRecord(
                    index=len(records),
                    name=name,
                    module_type=_module_class_name(module),
                    layer_kind=layer_kind,
                    precision=precision,
                    input_shape=str(in_shape),
                    output_shape=str(out_shape),
                    cin=cin,
                    cout=cout,
                    groups=groups,
                    kernel_h=kh,
                    kernel_w=kw,
                    stride_h=stride_h,
                    stride_w=stride_w,
                    hout=hout,
                    wout=wout,
                    reduction=reduction,
                    ops_per_image=ops_per_image,
                    weight_params=weight_params,
                    weight_bits=weight_bits,
                    input_activation_bits_per_image=input_act_per_image,
                    output_activation_bits_per_image=output_act_per_image,
                    pe=pe,
                    simd=simd,
                    estimated_cycles_per_image=cycles,
                    estimated_latency_ms=latency_ms,
                    note=note,
                )
            )

        return hook

    for name, module in model.named_modules():
        if name == "":
            continue
        # Count actual Conv/Linear-like modules even if they contain fake-quant/binary helper children.
        # In your W1A1 model, QuantConv2d/BinaryConv2d/QuantLinear are not leaf modules because
        # they contain weight_fake_quant/binary_weight children, so requiring _module_is_leaf(module)
        # makes the INT8+W1A1 side count 0 layers.
        weight = getattr(module, "weight", None)
        if isinstance(weight, torch.Tensor) and weight.ndim in (2, 4):
            handles.append(module.register_forward_hook(make_hook(name)))

    try:
        x = torch.randn(*input_shape, device=device)
        if bool(args.channels_last):
            x = x.to(memory_format=torch.channels_last)
        with torch.no_grad():
            _ = model(x)
    finally:
        for h in handles:
            h.remove()

    return records


# -----------------------------
# Reporting
# -----------------------------


def summarize_records(records: List[LayerRecord], clock_mhz: float) -> Dict[str, Any]:
    total_cycles = int(sum(r.estimated_cycles_per_image for r in records))
    bottleneck_cycles = int(max((r.estimated_cycles_per_image for r in records), default=0))
    total_ops = int(sum(r.ops_per_image for r in records))
    total_weight_bits = int(sum(r.weight_bits for r in records))
    peak_input_act_bits = int(max((r.input_activation_bits_per_image for r in records), default=0))
    peak_output_act_bits = int(max((r.output_activation_bits_per_image for r in records), default=0))

    by_precision: Dict[str, Dict[str, Any]] = {}
    for p in ["fp32", "int8", "w1a1"]:
        subset = [r for r in records if r.precision == p]
        by_precision[p] = {
            "num_layers": len(subset),
            "ops_per_image": int(sum(r.ops_per_image for r in subset)),
            "weight_bits": int(sum(r.weight_bits for r in subset)),
            "estimated_cycles_per_image": int(sum(r.estimated_cycles_per_image for r in subset)),
        }

    clock_hz = float(clock_mhz) * 1_000_000.0
    serial_latency_ms = total_cycles / clock_hz * 1000.0 if clock_hz > 0 else 0.0
    dataflow_frame_interval_ms = bottleneck_cycles / clock_hz * 1000.0 if clock_hz > 0 else 0.0
    ideal_dataflow_fps = clock_hz / bottleneck_cycles if bottleneck_cycles > 0 else 0.0

    top_bottlenecks = sorted(records, key=lambda r: r.estimated_cycles_per_image, reverse=True)[:10]

    return {
        "num_counted_layers": len(records),
        "total_ops_per_image": total_ops,
        "total_weight_bits": total_weight_bits,
        "total_weight_kib": total_weight_bits / 8.0 / 1024.0,
        "peak_input_activation_bits_per_image": peak_input_act_bits,
        "peak_output_activation_bits_per_image": peak_output_act_bits,
        "total_cycles_serial_per_image": total_cycles,
        "serial_latency_ms_at_clock": serial_latency_ms,
        "bottleneck_layer_cycles": bottleneck_cycles,
        "ideal_dataflow_frame_interval_ms_at_clock": dataflow_frame_interval_ms,
        "ideal_dataflow_fps_at_clock": ideal_dataflow_fps,
        "by_precision": by_precision,
        "top_bottlenecks": [
            {
                "rank": i + 1,
                "name": r.name,
                "precision": r.precision,
                "layer_kind": r.layer_kind,
                "ops_per_image": r.ops_per_image,
                "estimated_cycles_per_image": r.estimated_cycles_per_image,
                "estimated_latency_ms": r.estimated_latency_ms,
                "output_shape": r.output_shape,
                "pe": r.pe,
                "simd": r.simd,
            }
            for i, r in enumerate(top_bottlenecks)
        ],
    }


def write_csv(path: Path, records: List[LayerRecord]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(asdict(records[0]).keys()) if records else list(LayerRecord.__dataclass_fields__.keys())
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in records:
            writer.writerow(asdict(r))


def write_json(path: Path, obj: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def print_summary(title: str, summary: Dict[str, Any]) -> None:
    print("=" * 100)
    print(title)
    print("=" * 100)
    print(f"counted layers                 : {summary['num_counted_layers']}")
    print(f"total ops/image                : {_format_int(summary['total_ops_per_image'])}")
    print(f"estimated weight size          : {_format_float(summary['total_weight_kib'], 3)} KiB")
    print(f"total serial cycles/image      : {_format_int(summary['total_cycles_serial_per_image'])}")
    print(f"serial latency @ clock         : {_format_float(summary['serial_latency_ms_at_clock'], 6)} ms")
    print(f"dataflow frame interval @ clock: {_format_float(summary['ideal_dataflow_frame_interval_ms_at_clock'], 6)} ms")
    print(f"ideal dataflow throughput      : {_format_float(summary['ideal_dataflow_fps_at_clock'], 2)} FPS")
    print("-" * 100)
    print("precision breakdown:")
    for p, v in summary["by_precision"].items():
        print(
            f"  {p:<5} layers={v['num_layers']:<3} "
            f"ops={_format_int(v['ops_per_image']):>15} "
            f"weight_bits={_format_int(v['weight_bits']):>15} "
            f"cycles={_format_int(v['estimated_cycles_per_image']):>15}"
        )
    print("-" * 100)
    print("top bottleneck layers:")
    for item in summary["top_bottlenecks"][:8]:
        print(
            f"  #{item['rank']:<2} {item['name']:<45} "
            f"{item['precision']:<5} cycles={_format_int(item['estimated_cycles_per_image']):>12} "
            f"shape={item['output_shape']} PE={item['pe']} SIMD={item['simd']}"
        )


def compare_summaries(fp32: Dict[str, Any], w1a1: Dict[str, Any]) -> Dict[str, Any]:
    def ratio(a: float, b: float) -> Optional[float]:
        if b == 0:
            return None
        return a / b

    return {
        "fp32_serial_latency_ms": fp32["serial_latency_ms_at_clock"],
        "w1a1_serial_latency_ms": w1a1["serial_latency_ms_at_clock"],
        "serial_latency_speedup_fp32_over_w1a1": ratio(fp32["serial_latency_ms_at_clock"], w1a1["serial_latency_ms_at_clock"]),
        "fp32_dataflow_frame_interval_ms": fp32["ideal_dataflow_frame_interval_ms_at_clock"],
        "w1a1_dataflow_frame_interval_ms": w1a1["ideal_dataflow_frame_interval_ms_at_clock"],
        "dataflow_throughput_speedup_w1a1_over_fp32": ratio(w1a1["ideal_dataflow_fps_at_clock"], fp32["ideal_dataflow_fps_at_clock"]),
        "fp32_weight_kib": fp32["total_weight_kib"],
        "w1a1_weight_kib": w1a1["total_weight_kib"],
        "weight_compression_fp32_over_w1a1": ratio(fp32["total_weight_kib"], w1a1["total_weight_kib"]),
    }


# -----------------------------
# Main
# -----------------------------


def main() -> None:
    parser = argparse.ArgumentParser(description="FPGA proxy cost estimator for tiny_barcode models")
    parser.add_argument("--project-root", type=str, default=".", help="Path to D:/tiny_barcode")
    parser.add_argument("--fp32-checkpoint", type=str, default="", help="FP32 checkpoint path")
    parser.add_argument("--w1a1-checkpoint", type=str, default="", help="INT8+W1A1 checkpoint path")
    parser.add_argument("--mode", type=str, default="both", choices=["fp32", "w1a1", "both"])
    parser.add_argument("--input-shape", type=str, default="1,1,128,128", help="N,C,H,W. Must match training input size.")
    parser.add_argument("--out-dir", type=str, default="reports/fpga_cost_estimator")
    parser.add_argument("--channels-last", action="store_true")
    parser.add_argument("--disable-fake-quant", action="store_true", default=True, help="Disable fake quant during shape tracing; default true.")

    # Binary layer recognition. You can add more layers later, e.g. stage3.2,stage3.3.
    parser.add_argument(
        "--binary-layers",
        type=str,
        default="stage2.1,stage2.2,stage3.1",
        help="Comma-separated name patterns treated as W1A1 in the mixed model.",
    )
    parser.add_argument("--force-all-w1a1", action="store_true", help="Debug: treat all counted W1A1-model compute layers as W1A1")

    # FPGA assumptions. Tune these based on your target FPGA resources.
    parser.add_argument("--clock-mhz", type=float, default=100.0)
    parser.add_argument("--fp32-pe", type=int, default=1, help="FP32 output-channel parallelism assumption")
    parser.add_argument("--fp32-simd", type=int, default=1, help="FP32 reduction parallelism assumption")
    parser.add_argument("--int8-pe", type=int, default=8, help="INT8 output-channel parallelism assumption")
    parser.add_argument("--int8-simd", type=int, default=16, help="INT8 reduction parallelism assumption")
    parser.add_argument("--bnn-pe", type=int, default=8, help="W1A1 output-channel parallelism assumption")
    parser.add_argument("--bnn-simd", type=int, default=64, help="W1A1 bit-level reduction parallelism assumption")

    args = parser.parse_args()

    project_root = _as_path(args.project_root) or Path(".").resolve()
    fp32_ckpt = _as_path(args.fp32_checkpoint)
    w1a1_ckpt = _as_path(args.w1a1_checkpoint)
    out_dir = project_root / args.out_dir
    input_shape = _parse_shape(args.input_shape)

    device = torch.device("cpu")
    torch.set_num_threads(1)

    print("=" * 100)
    print("FPGA proxy cost estimator")
    print(f"project_root : {project_root}")
    print(f"input_shape  : {input_shape}")
    print(f"clock_mhz    : {args.clock_mhz}")
    print(f"binary_layers: {_split_csv(args.binary_layers)}")
    print(f"parallelism  : FP32 PE/SIMD={args.fp32_pe}/{args.fp32_simd}, "
          f"INT8 PE/SIMD={args.int8_pe}/{args.int8_simd}, "
          f"W1A1 PE/SIMD={args.bnn_pe}/{args.bnn_simd}")
    print("=" * 100)

    summaries: Dict[str, Dict[str, Any]] = {}

    if args.mode in ("fp32", "both"):
        if fp32_ckpt is None:
            raise ValueError("--fp32-checkpoint is required for --mode fp32/both")
        model, meta = build_model_from_project(
            project_root=project_root,
            kind="fp32",
            checkpoint=fp32_ckpt,
            device=device,
            channels_last=bool(args.channels_last),
            disable_fake_quant=bool(args.disable_fake_quant),
        )
        records = trace_and_estimate(model, "fp32", input_shape, device, args)
        summary = summarize_records(records, args.clock_mhz)
        summary["model_meta"] = meta
        summaries["fp32"] = summary
        write_csv(out_dir / "fp32_layer_summary.csv", records)
        write_json(out_dir / "fp32_summary.json", summary)
        print_summary("FP32 FPGA proxy summary", summary)

    if args.mode in ("w1a1", "both"):
        if w1a1_ckpt is None:
            raise ValueError("--w1a1-checkpoint is required for --mode w1a1/both")
        model, meta = build_model_from_project(
            project_root=project_root,
            kind="w1a1",
            checkpoint=w1a1_ckpt,
            device=device,
            channels_last=bool(args.channels_last),
            disable_fake_quant=bool(args.disable_fake_quant),
        )
        records = trace_and_estimate(model, "w1a1", input_shape, device, args)
        summary = summarize_records(records, args.clock_mhz)
        summary["model_meta"] = meta
        summaries["w1a1"] = summary
        write_csv(out_dir / "w1a1_layer_summary.csv", records)
        write_json(out_dir / "w1a1_summary.json", summary)
        print_summary("INT8+W1A1 FPGA proxy summary", summary)

    if args.mode == "both":
        comparison = compare_summaries(summaries["fp32"], summaries["w1a1"])
        write_json(out_dir / "comparison_summary.json", comparison)
        print("=" * 100)
        print("Comparison: FP32 vs INT8+W1A1, under current PE/SIMD assumptions")
        print("=" * 100)
        for k, v in comparison.items():
            if isinstance(v, float):
                print(f"{k:<45}: {_format_float(v, 6)}")
            else:
                print(f"{k:<45}: {v}")

    print("=" * 100)
    print(f"Reports saved to: {out_dir}")
    print("Files:")
    for p in sorted(out_dir.glob("*")):
        print(f"  - {p}")
    print("=" * 100)
    print("Note: Use CSV bottleneck layers to tune --bnn-pe/--bnn-simd/--int8-pe/--int8-simd.")
    print("      These numbers are proxy estimates, not post-synthesis or board measurements.")


if __name__ == "__main__":
    main()
