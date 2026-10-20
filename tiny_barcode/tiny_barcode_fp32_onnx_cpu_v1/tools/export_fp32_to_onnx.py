# -*- coding: utf-8 -*-
"""
Robust FP32 tiny_barcode -> ONNX exporter for the standalone CPU benchmark project.

Fixes:
1) Does not depend on a single hard-coded import path.
2) Searches project root, models/, FP32/models/, and the parent training project.
3) Writes logs internally without requiring bat redirection.
4) Uses strict single input shape [1, 1, 128, 128] by default.
"""
from __future__ import annotations

import argparse
import contextlib
import importlib
import importlib.util
import json
import os
import platform
import sys
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Optional, Tuple

import numpy as np
import torch

try:
    import onnx
except Exception as exc:  # pragma: no cover
    onnx = None
    ONNX_IMPORT_ERROR = exc
else:
    ONNX_IMPORT_ERROR = None

try:
    import onnxruntime as ort
except Exception as exc:  # pragma: no cover
    ort = None
    ORT_IMPORT_ERROR = exc
else:
    ORT_IMPORT_ERROR = None


DEFAULT_MODEL_KWARGS: Dict[str, Any] = {
    "variant": "tiny",
    "in_chans": 1,
    "num_classes": 2,
    "activation": "hardtanh",
    "dropout": 0.15,
    "head_type": "multiscale_gap_spatial2",
    "pool_size": 2,
    "extra_blocks": 0,
    "head_bn": True,
    "use_residual": False,
}


class Tee:
    def __init__(self, *streams):
        self.streams = streams

    def write(self, data):
        for s in self.streams:
            try:
                s.write(data)
                s.flush()
            except Exception:
                pass

    def flush(self):
        for s in self.streams:
            try:
                s.flush()
            except Exception:
                pass


@contextlib.contextmanager
def tee_to_log(log_path: Path):
    log_path.parent.mkdir(parents=True, exist_ok=True)
    f = None
    try:
        try:
            f = log_path.open("w", encoding="utf-8")
        except PermissionError:
            alt = log_path.with_name(f"{log_path.stem}_python_{os.getpid()}{log_path.suffix}")
            print(f"[warn] log is locked: {log_path}", file=sys.__stderr__)
            print(f"[warn] writing to alternative log: {alt}", file=sys.__stderr__)
            f = alt.open("w", encoding="utf-8")
        old_out, old_err = sys.stdout, sys.stderr
        sys.stdout, sys.stderr = Tee(old_out, f), Tee(old_err, f)
        yield
    finally:
        sys.stdout, sys.stderr = old_out, old_err
        if f is not None:
            f.close()


def add_search_paths(project_dir: Path) -> list[Path]:
    roots = [
        project_dir,
        project_dir / "models",
        project_dir / "FP32",
        project_dir / "FP32" / "models",
        project_dir.parent,
        project_dir.parent / "models",
        project_dir.parent / "FP32",
        project_dir.parent / "FP32" / "models",
    ]
    added = []
    for p in roots:
        if p.exists():
            sp = str(p.resolve())
            if sp not in sys.path:
                sys.path.insert(0, sp)
                added.append(p.resolve())
    return added


def _get_factory_from_module(mod: Any, origin: str) -> Callable[..., torch.nn.Module]:
    if hasattr(mod, "create_tiny_barcode_fp32_teacher"):
        print(f"Model factory : create_tiny_barcode_fp32_teacher from {origin}")
        return getattr(mod, "create_tiny_barcode_fp32_teacher")
    if hasattr(mod, "TinyBarcodeFP32Teacher"):
        cls = getattr(mod, "TinyBarcodeFP32Teacher")
        print(f"Model class   : TinyBarcodeFP32Teacher from {origin}")
        return lambda **kwargs: cls(**kwargs)
    raise AttributeError(
        f"{origin} exists, but it has neither create_tiny_barcode_fp32_teacher nor TinyBarcodeFP32Teacher"
    )


def import_model_factory(project_dir: Path) -> Callable[..., torch.nn.Module]:
    added = add_search_paths(project_dir)
    print("Python search paths added:")
    for p in added:
        print(f"  - {p}")

    module_names = [
        "tiny_barcode_fp32_teacher",
        "models.tiny_barcode_fp32_teacher",
        "FP32.models.tiny_barcode_fp32_teacher",
    ]
    errors = []
    for name in module_names:
        try:
            mod = importlib.import_module(name)
            return _get_factory_from_module(mod, name)
        except Exception as exc:
            errors.append((name, repr(exc)))

    candidate_files = [
        project_dir / "tiny_barcode_fp32_teacher.py",
        project_dir / "models" / "tiny_barcode_fp32_teacher.py",
        project_dir / "FP32" / "models" / "tiny_barcode_fp32_teacher.py",
        project_dir.parent / "tiny_barcode_fp32_teacher.py",
        project_dir.parent / "models" / "tiny_barcode_fp32_teacher.py",
        project_dir.parent / "FP32" / "models" / "tiny_barcode_fp32_teacher.py",
    ]
    print("Model file candidates:")
    for p in candidate_files:
        print(f"  - {p}  [{'FOUND' if p.exists() else 'missing'}]")

    for p in candidate_files:
        if not p.exists():
            continue
        try:
            # Put the file directory and its parents on sys.path so sibling imports can work.
            for q in [p.parent, p.parent.parent, p.parent.parent.parent]:
                try:
                    qs = str(q.resolve())
                    if qs not in sys.path:
                        sys.path.insert(0, qs)
                except Exception:
                    pass
            spec = importlib.util.spec_from_file_location("tiny_barcode_fp32_teacher_external", str(p))
            if spec is None or spec.loader is None:
                raise ImportError(f"Cannot create spec for {p}")
            mod = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = mod
            spec.loader.exec_module(mod)
            return _get_factory_from_module(mod, str(p))
        except Exception as exc:
            errors.append((str(p), repr(exc)))

    msg = [
        "Cannot import FP32 model definition.",
        "Please make sure tiny_barcode_fp32_teacher.py exists in one of these locations:",
        f"  1) {project_dir / 'models' / 'tiny_barcode_fp32_teacher.py'}",
        f"  2) {project_dir / 'tiny_barcode_fp32_teacher.py'}",
        f"  3) {project_dir.parent / 'FP32' / 'models' / 'tiny_barcode_fp32_teacher.py'}",
        "Import attempts:",
    ]
    for name, err in errors:
        msg.append(f"  - {name}: {err}")
    raise ImportError("\n".join(msg))


def load_checkpoint(path: Path) -> Tuple[Dict[str, torch.Tensor], Dict[str, Any], Optional[int], Any]:
    if not path.exists():
        raise FileNotFoundError(f"Checkpoint not found: {path}")
    ckpt = torch.load(str(path), map_location="cpu")
    epoch = None
    saved_metrics = None
    model_kwargs = dict(DEFAULT_MODEL_KWARGS)

    if isinstance(ckpt, dict):
        for k in ["model_kwargs", "kwargs", "arch_kwargs"]:
            if isinstance(ckpt.get(k), dict):
                model_kwargs.update(ckpt[k])
                break
        for k in ["epoch", "best_epoch"]:
            if k in ckpt:
                epoch = ckpt[k]
                break
        for k in ["val_metrics", "metrics", "best_val_metrics", "saved_val_metrics"]:
            if k in ckpt:
                saved_metrics = ckpt[k]
                break
        for k in ["model", "model_state_dict", "state_dict", "net", "teacher", "ema_model"]:
            v = ckpt.get(k)
            if isinstance(v, dict):
                state = v
                break
        else:
            # Some checkpoints are directly a state_dict-like dict.
            if all(torch.is_tensor(v) for v in ckpt.values()):
                state = ckpt
            else:
                raise KeyError(
                    "Cannot find state dict in checkpoint. Tried keys: "
                    "model, model_state_dict, state_dict, net, teacher, ema_model"
                )
    else:
        raise TypeError(f"Unsupported checkpoint type: {type(ckpt)}")

    cleaned = {}
    for k, v in state.items():
        nk = k
        for prefix in ["module.", "_orig_mod.", "model.", "teacher."]:
            if nk.startswith(prefix):
                nk = nk[len(prefix):]
        cleaned[nk] = v
    return cleaned, model_kwargs, epoch, saved_metrics


def count_params(model: torch.nn.Module) -> int:
    return int(sum(p.numel() for p in model.parameters()))


def make_ort_session(onnx_path: Path):
    if ort is None:
        raise RuntimeError(f"onnxruntime import failed: {ORT_IMPORT_ERROR}")
    so = ort.SessionOptions()
    so.intra_op_num_threads = 1
    so.inter_op_num_threads = 1
    so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    try:
        so.add_session_config_entry("session.intra_op.allow_spinning", "0")
        so.add_session_config_entry("session.inter_op.allow_spinning", "0")
    except Exception:
        pass
    return ort.InferenceSession(str(onnx_path), sess_options=so, providers=["CPUExecutionProvider"])


def export_onnx(model: torch.nn.Module, dummy: torch.Tensor, onnx_path: Path, opset: int, dynamic_batch: bool):
    onnx_path.parent.mkdir(parents=True, exist_ok=True)
    dynamic_axes = None
    if dynamic_batch:
        dynamic_axes = {"input": {0: "batch"}, "logits": {0: "batch"}}

    export_kwargs = dict(
        input_names=["input"],
        output_names=["logits"],
        opset_version=opset,
        do_constant_folding=True,
        dynamic_axes=dynamic_axes,
    )
    # Prefer legacy exporter for this small deployment model because it normally keeps weights in one .onnx file.
    try:
        torch.onnx.export(model, dummy, str(onnx_path), **export_kwargs, dynamo=False)
    except TypeError:
        torch.onnx.export(model, dummy, str(onnx_path), **export_kwargs)


def main_inner(args: argparse.Namespace):
    project_dir = Path(args.project_dir).resolve()
    ckpt_path = Path(args.checkpoint) if args.checkpoint else project_dir / "checkpoints" / "best_fp32_teacher.pth"
    onnx_path = Path(args.onnx) if args.onnx else project_dir / "onnx_models" / "tiny_barcode_fp32_teacher.onnx"
    result_dir = Path(args.result_dir) if args.result_dir else project_dir / "results" / "latest"
    result_dir.mkdir(parents=True, exist_ok=True)

    print(f"Project dir    : {project_dir}")
    print(f"Python         : {platform.python_version()}")
    print(f"Platform       : {sys.platform}")
    print(f"PyTorch        : {torch.__version__}")
    print(f"ONNX Runtime   : {getattr(ort, '__version__', 'IMPORT_FAILED')}")
    if ort is not None:
        print(f"ORT providers  : {ort.get_available_providers()}")
    print("")
    print(f"Checkpoint     : {ckpt_path}")
    print(f"ONNX output    : {onnx_path}")
    print(f"Opset requested: {args.opset}")
    print(f"Input shape    : {[1, args.in_chans, args.input_size, args.input_size]}")
    print(f"Dynamic batch  : {bool(args.dynamic_batch)}")

    factory = import_model_factory(project_dir)
    state, model_kwargs, epoch, saved_metrics = load_checkpoint(ckpt_path)
    print(f"Model kwargs   : {model_kwargs}")
    print(f"Checkpoint epoch: {epoch}")
    print(f"Saved val metrics: {saved_metrics}")

    try:
        model = factory(**model_kwargs)
    except TypeError as exc:
        print(f"[warn] factory(**model_kwargs) failed: {exc}")
        print("[warn] retry factory() with no kwargs")
        model = factory()

    missing, unexpected = model.load_state_dict(state, strict=False)
    if missing or unexpected:
        print(f"[warn] load_state_dict strict=False: missing={missing}, unexpected={unexpected}")
        # Retry strict to make the failure explicit when keys are materially wrong.
        if len(missing) > 0 or len(unexpected) > 0:
            raise RuntimeError(
                "Model definition and checkpoint do not match. "
                f"Missing keys: {missing}; unexpected keys: {unexpected}"
            )
    else:
        print("Load result    : <All keys matched successfully>")

    model.eval()
    params = count_params(model)
    print(f"Params         : {params:,}")
    print(f"FP32 param MB  : {params * 4 / (1024 * 1024):.6f}")

    dummy = torch.randn(1, args.in_chans, args.input_size, args.input_size, dtype=torch.float32)
    with torch.no_grad():
        torch_logits = model(dummy)
    print(f"PyTorch dummy logits shape: {tuple(torch_logits.shape)}")

    export_onnx(model, dummy, onnx_path, args.opset, bool(args.dynamic_batch))
    print(f"Exported ONNX  : {onnx_path}")
    print(f"ONNX size MB   : {onnx_path.stat().st_size / (1024 * 1024):.6f}")

    if onnx is None:
        raise RuntimeError(f"onnx import failed: {ONNX_IMPORT_ERROR}")
    m = onnx.load(str(onnx_path))
    onnx.checker.check_model(m)
    print("onnx.checker   : OK")
    print(f"ONNX graph nodes: {len(m.graph.node)}")

    sess = make_ort_session(onnx_path)
    input_name = sess.get_inputs()[0].name
    output_name = sess.get_outputs()[0].name
    ort_logits = sess.run([output_name], {input_name: dummy.numpy()})[0]
    diff = float(np.max(np.abs(ort_logits - torch_logits.detach().numpy())))
    print(f"ORT compare    : max_abs_diff={diff:.6e}")

    meta = {
        "project_dir": str(project_dir),
        "checkpoint": str(ckpt_path),
        "onnx": str(onnx_path),
        "opset_requested": args.opset,
        "input_shape": [1, args.in_chans, args.input_size, args.input_size],
        "dynamic_batch": bool(args.dynamic_batch),
        "model_kwargs": model_kwargs,
        "params": params,
        "fp32_param_mb": params * 4 / (1024 * 1024),
        "checkpoint_epoch": epoch,
        "saved_val_metrics": saved_metrics,
        "onnx_size_mb": onnx_path.stat().st_size / (1024 * 1024),
        "onnx_nodes": len(m.graph.node),
        "ort_compare_max_abs_diff": diff,
    }
    meta_path = result_dir / "onnx_export_meta.json"
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Meta saved     : {meta_path}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-dir", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--checkpoint", default=None)
    parser.add_argument("--onnx", default=None)
    parser.add_argument("--result-dir", default=None)
    parser.add_argument("--opset", type=int, default=17)
    parser.add_argument("--input-size", type=int, default=128)
    parser.add_argument("--in-chans", type=int, default=1)
    parser.add_argument("--dynamic-batch", action="store_true")
    return parser.parse_args()


def main():
    args = parse_args()
    result_dir = Path(args.result_dir) if args.result_dir else Path(args.project_dir).resolve() / "results" / "latest"
    result_dir.mkdir(parents=True, exist_ok=True)
    with tee_to_log(result_dir / "export_onnx_log.txt"):
        main_inner(args)


if __name__ == "__main__":
    main()
