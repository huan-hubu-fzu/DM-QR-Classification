#!/usr/bin/env python3
# -*- coding: utf-8 -*-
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
EXTERNAL_ROOT = PROJECT_ROOT.parent
for _p in (PROJECT_ROOT, EXTERNAL_ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))


def _internal_path(rel: str) -> str:
    return str((PROJECT_ROOT / rel).resolve())


def _external_path(rel: str) -> str:
    """Prefer sibling resources under the tinybarcode root, fallback to package-local."""
    parent_candidate = EXTERNAL_ROOT / rel
    package_candidate = PROJECT_ROOT / rel
    if parent_candidate.exists():
        return str(parent_candidate.resolve())
    return str(package_candidate.resolve())

from W1A1.models.tiny_barcode_w1a1 import create_tiny_barcode_w1a1, describe_patha_strides, estimate_mixed_precision_size_mb
from W1A1.tiny_barcode_w1a1.common import (
    BarcodeTestDataset,
    DEFAULT_CLASS_NAMES,
    TeeStream,
    checkpoint_brief,
    clean_state_dict_keys,
    compute_metrics,
    copy_visualization,
    extract_state_dict,
    get_device,
    init_visualization_dirs,
    model_kwargs_from_checkpoint,
    prepare_run_dir,
    resolve_split_dir,
    save_json,
    save_predictions_csv,
    save_wrong_csv,
    tqdm_console_stream,
)


W1A1_MODEL_KEYS = (
    "variant", "in_chans", "num_classes", "activation", "dropout",
    "head_type", "pool_size", "extra_blocks", "head_bn", "use_residual",
    "binary_target_layers", "activation_bits", "quantize_input", "quantize_output",
    "binary_weight_scale", "stage1_early_downsample", "downsample_policy",
)


def restore_w1a1_model_kwargs_from_checkpoint(ckpt) -> Dict:
    """Restore W1A1 structure metadata reliably from old/new checkpoints.

    The Path-A experiment changes only stride attributes, so a wrong structure can
    load all tensors without shape mismatch. Therefore test must explicitly recover
    stage1_early_downsample/downsample_policy from checkpoint metadata.
    """
    model_kwargs = model_kwargs_from_checkpoint(ckpt)

    for field in ("model_config", "bnn_config", "args"):
        cfg = ckpt.get(field, None) if isinstance(ckpt, dict) else None
        if not isinstance(cfg, dict):
            continue
        for key in W1A1_MODEL_KEYS:
            if key in cfg:
                model_kwargs[key] = cfg[key]

    policy = str(model_kwargs.get("downsample_policy", ""))
    if policy == "pathA_stage1_0_s2_stage2_0_s1":
        model_kwargs["stage1_early_downsample"] = True

    # W1A1 test must always use A1, regardless of a W1A2/W1A4 init checkpoint.
    model_kwargs["activation_bits"] = 1
    return model_kwargs


def load_checkpoint(path: Path, device):
    try:
        return torch.load(path, map_location=device, weights_only=False)
    except TypeError:
        return torch.load(path, map_location=device)


def load_state_partial(model: torch.nn.Module, ckpt, verbose_limit: int = 30):
    src = clean_state_dict_keys(extract_state_dict(ckpt))
    dst = model.state_dict()
    matched, skipped_missing, skipped_shape = {}, [], []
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
        "num_missing_keys_after_load": len(list(getattr(result, "missing_keys", []))),
        "num_unexpected_keys_after_load": len(list(getattr(result, "unexpected_keys", []))),
        "skipped_shape_mismatch": skipped_shape[:verbose_limit],
    }


def parse_args():
    parser = argparse.ArgumentParser(description="Test tiny_barcode W1A1 mixed INT8+BNN fake-quant model")
    parser.add_argument("--data-root", type=str, default=_external_path("data"))
    parser.add_argument("--split", type=str, default="test")
    parser.add_argument("--checkpoint", type=str, default=_internal_path("W1A1/checkpoints/w1a1_mid_only/w1a1_mid_only_v4_pathA_downsample/best_bnn_qat.pth"))
    parser.add_argument("--result-root", type=str, default=_internal_path("W1A1/results/w1a1_mid_only"))
    parser.add_argument("--run-name", type=str, default=None)
    parser.add_argument("--latest-run-name", type=str, default="w1a1_mid_only_v4_pathA_downsample_test")
    parser.add_argument("--img-size", type=int, default=128)
    parser.add_argument("--input-norm", type=str, default="minus_one_one", choices=["minus_one_one", "zero_one", "none"])
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--num-workers", type=int, default=4)
    parser.add_argument("--device", type=str, default="auto")
    parser.add_argument("--save-visualization", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--disable-fake-quant", action="store_true", help="Debug only: evaluate real-valued shadow model.")
    return parser.parse_args()


@torch.no_grad()
def run_test(args, device, result_dir: Path, archived_dir: Dict[str, str] | None):
    checkpoint_path = Path(args.checkpoint)
    if not checkpoint_path.exists():
        raise FileNotFoundError(f"Checkpoint not found: {checkpoint_path}")
    ckpt = load_checkpoint(checkpoint_path, device)
    ckpt_brief = checkpoint_brief(ckpt)
    model_kwargs = restore_w1a1_model_kwargs_from_checkpoint(ckpt)
    model = create_tiny_barcode_w1a1(**model_kwargs).to(device)
    load_report = load_state_partial(model, ckpt)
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
        in_chans=int(model_kwargs.get("in_chans", 1)),
        class_names=DEFAULT_CLASS_NAMES,
        input_norm=args.input_norm,
    )
    loader = DataLoader(
        dataset,
        batch_size=args.batch_size,
        shuffle=False,
        num_workers=args.num_workers,
        pin_memory=(str(device).startswith("cuda")),
    )
    criterion = nn.CrossEntropyLoss()
    total_loss = 0.0
    total_n = 0
    y_true: List[int] = []
    y_pred: List[int] = []
    rows: List[Dict] = []
    vis_dirs = init_visualization_dirs(result_dir) if args.save_visualization else None
    class_names = dataset.classes

    print(f"Device          : {device}")
    print(f"Checkpoint      : {checkpoint_path}")
    print(f"Checkpoint brief: {ckpt_brief}")
    print(f"Result dir      : {result_dir}")
    if archived_dir is not None:
        print(f"Archived previous result: {archived_dir['from']} -> {archived_dir['to']}")
    print(f"Data split dir  : {split_dir}")
    print(f"Classes         : {class_names}")
    print(f"Model kwargs    : {model_kwargs}")
    print(f"Estimated size  : {estimate_mixed_precision_size_mb(model):.4f} MB")
    print(f"Path-A downsample: {bool(model_kwargs.get('stage1_early_downsample', False))}")
    print(f"Conv strides    : {describe_patha_strides(model)}")
    print(f"Load report     : {load_report}")
    print(f"Fake quant      : {not args.disable_fake_quant}")

    sample_index = 0
    pbar = tqdm(loader, desc="Test", leave=False, file=tqdm_console_stream(), dynamic_ncols=True)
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
                "index": sample_index,
                "path": paths[i],
                "target": target,
                "pred": pred,
                "target_name": class_names[target],
                "pred_name": class_names[pred],
                "correct": int(target == pred),
                "loss": float(nn.functional.cross_entropy(logits[i:i + 1], targets[i:i + 1]).item()),
                "prob_DM": float(probs_cpu[i][0]),
                "prob_QR": float(probs_cpu[i][1]),
                "logit_DM": float(logits_cpu[i][0]),
                "logit_QR": float(logits_cpu[i][1]),
            }
            rows.append(row)
            if vis_dirs is not None:
                copy_visualization(paths[i], target, pred, sample_index, vis_dirs, class_names)
            sample_index += 1
        pbar.set_postfix(loss=f"{total_loss / max(total_n, 1):.4f}")

    metrics = compute_metrics(y_true, y_pred, num_classes=len(class_names))
    test_loss = total_loss / max(total_n, 1)
    save_json({
        "split": args.split,
        "checkpoint": str(checkpoint_path),
        "result_dir": str(result_dir),
        "num_samples": total_n,
        "test_loss": test_loss,
        "metrics": metrics,
        "class_names": class_names,
        "model_kwargs": model_kwargs,
        "checkpoint_brief": ckpt_brief,
        "estimated_mixed_precision_size_mb": estimate_mixed_precision_size_mb(model),
    }, result_dir / "test_metrics.json")
    save_predictions_csv(rows, result_dir / "test_predictions.csv", class_names)
    save_wrong_csv(rows, result_dir / "test_wrong_samples.csv", class_names)
    if vis_dirs is not None:
        save_json({k: len(list(v.iterdir())) for k, v in vis_dirs.items()}, result_dir / "visualization_summary.json")

    print("")
    print("=" * 78)
    print(f"Test Loss        : {test_loss:.6f}")
    print(f"Test Accuracy    : {metrics['accuracy']:.4f}%")
    print(f"Test BalancedAcc : {metrics['balanced_acc']:.4f}%")
    print(f"Test Precision   : {metrics['precision']:.4f}%")
    print(f"Test Recall      : {metrics['recall']:.4f}%")
    print(f"Test F1          : {metrics['f1']:.4f}%")
    print(f"Confusion Matrix : {metrics.get('confusion_matrix')}")
    print("=" * 78)
    print(f"Test metrics     : {result_dir / 'test_metrics.json'}")
    print(f"Predictions      : {result_dir / 'test_predictions.csv'}")
    print(f"Wrong samples    : {result_dir / 'test_wrong_samples.csv'}")
    if args.save_visualization:
        print(f"Visualization    : {result_dir / 'visualization'}")


def main():
    args = parse_args()
    device = get_device(args.device)
    run_name = args.latest_run_name if args.run_name is None else args.run_name
    result_dir, archived_dir = prepare_run_dir(args.result_root, run_name)
    log_path = result_dir / "test_log.txt"
    with log_path.open("w", encoding="utf-8") as log_file:
        tee_stdout = TeeStream(sys.stdout, log_file)
        tee_stderr = TeeStream(sys.stderr, log_file)
        with redirect_stdout(tee_stdout), redirect_stderr(tee_stderr):
            run_test(args, device, result_dir, archived_dir)


if __name__ == "__main__":
    main()
