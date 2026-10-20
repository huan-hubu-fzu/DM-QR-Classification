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
import torch.nn.functional as F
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

from datasets.barcode_imagefolder import build_dataloaders
from FP32.models.tiny_barcode_fp32_teacher import create_tiny_barcode_fp32_teacher
from W1A1.models.tiny_barcode_w1a1 import (
    W1A1_LAYER_PRESETS,
    create_tiny_barcode_w1a1,
    describe_patha_strides,
    estimate_mixed_precision_size_mb,
    resolve_binary_layers,
)
from W1A1.tiny_barcode_w1a1.common import (
    TeeStream,
    clean_state_dict_keys,
    compute_metrics,
    ensure_dir,
    extract_state_dict,
    freeze_batchnorm,
    get_device,
    model_kwargs_from_checkpoint,
    prepare_run_dir,
    save_history_csv,
    save_json,
    set_seed,
    tqdm_console_stream,
)

try:
    from FP32.tiny_barcode_fp32_teacher.train_fp32_teacher import apply_real_capture_batch_augment
except Exception:
    apply_real_capture_batch_augment = None


def load_checkpoint(path: Path, device):
    try:
        return torch.load(path, map_location=device, weights_only=False)
    except TypeError:
        return torch.load(path, map_location=device)


def load_checkpoint_with_fallback(init_path: Path, fallback_path: Path | None, teacher_path: Path, device):
    for candidate in (init_path, fallback_path, teacher_path):
        if candidate is None:
            continue
        candidate = Path(candidate)
        if candidate.exists():
            return load_checkpoint(candidate, device), candidate
    raise FileNotFoundError(
        f"No init checkpoint found. Tried init={init_path}, fallback={fallback_path}, teacher={teacher_path}"
    )


def load_state_partial(model: torch.nn.Module, ckpt, verbose_limit: int = 30):
    """Load only keys that exist and have the same shape.

    This is safer than load_state_dict(strict=False) when changing binary layers,
    because an INT8 block and a W1A1 block may have different fake-quant/observer
    buffers even if the high-level layer name is the same.
    """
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
        "skipped_missing_in_model": skipped_missing[:verbose_limit],
        "skipped_shape_mismatch": skipped_shape[:verbose_limit],
        "num_skipped_missing_in_model": len(skipped_missing),
        "num_skipped_shape_mismatch": len(skipped_shape),
        "missing_keys_after_load": list(getattr(result, "missing_keys", []))[:verbose_limit],
        "unexpected_keys_after_load": list(getattr(result, "unexpected_keys", []))[:verbose_limit],
        "num_missing_keys_after_load": len(list(getattr(result, "missing_keys", []))),
        "num_unexpected_keys_after_load": len(list(getattr(result, "unexpected_keys", []))),
    }


def safe_model_config(model, bnn_kwargs: Dict) -> Dict:
    cfg = getattr(model, "model_config", None)
    if isinstance(cfg, dict):
        return cfg
    cfg = dict(bnn_kwargs)
    cfg["mainline"] = "tiny_barcode_w1a1_mixed_int8_w1a1"
    return cfg


def safe_binary_target_layers(model, bnn_kwargs: Dict):
    layers = getattr(model, "binary_target_layers", None)
    if layers is not None:
        return tuple(layers)
    raw = bnn_kwargs.get("binary_target_layers", "")
    if isinstance(raw, str):
        return tuple(x.strip() for x in raw.split(",") if x.strip())
    return tuple(raw)


def train_one_epoch(model, teacher, loader: DataLoader, optimizer, device, args, bn_frozen: bool):
    model.train()
    if bn_frozen:
        freeze_batchnorm(model)
    if teacher is not None:
        teacher.eval()

    total_loss = total_ce = total_kd = 0.0
    n = 0
    y_true: List[int] = []
    y_pred: List[int] = []
    pbar = tqdm(loader, desc="Train", leave=False, file=tqdm_console_stream(), dynamic_ncols=True)
    for images, targets, _paths in pbar:
        images = images.to(device, non_blocking=True)
        targets = targets.to(device, non_blocking=True)
        if args.real_capture_augment and apply_real_capture_batch_augment is not None:
            images = apply_real_capture_batch_augment(images, strength=args.capture_aug_strength)

        optimizer.zero_grad(set_to_none=True)
        student_logits = model(images)
        ce_loss = F.cross_entropy(student_logits, targets, label_smoothing=args.label_smoothing)
        kd_loss = torch.tensor(0.0, device=device)
        if teacher is not None and args.use_kd and args.kd_alpha > 0:
            with torch.no_grad():
                teacher_logits = teacher(images)
            t = float(args.kd_temperature)
            kd_loss = F.kl_div(
                F.log_softmax(student_logits / t, dim=1),
                F.softmax(teacher_logits / t, dim=1),
                reduction="batchmean",
            ) * (t * t)
            loss = (1.0 - args.kd_alpha) * ce_loss + args.kd_alpha * kd_loss
        else:
            loss = ce_loss

        loss.backward()
        if args.grad_clip > 0:
            torch.nn.utils.clip_grad_norm_(model.parameters(), args.grad_clip)
        optimizer.step()

        bs = images.size(0)
        total_loss += float(loss.item()) * bs
        total_ce += float(ce_loss.item()) * bs
        total_kd += float(kd_loss.item()) * bs
        n += bs
        preds = student_logits.argmax(dim=1)
        y_true.extend(targets.detach().cpu().tolist())
        y_pred.extend(preds.detach().cpu().tolist())
        pbar.set_postfix(loss=f"{total_loss / max(n, 1):.4f}")

    return total_loss / max(n, 1), total_ce / max(n, 1), total_kd / max(n, 1), compute_metrics(y_true, y_pred, 2)


@torch.no_grad()
def evaluate(model, loader: DataLoader, device):
    model.eval()
    criterion = nn.CrossEntropyLoss()
    total_loss = 0.0
    n = 0
    y_true: List[int] = []
    y_pred: List[int] = []
    pbar = tqdm(loader, desc="Val", leave=False, file=tqdm_console_stream(), dynamic_ncols=True)
    for images, targets, _paths in pbar:
        images = images.to(device, non_blocking=True)
        targets = targets.to(device, non_blocking=True)
        logits = model(images)
        loss = criterion(logits, targets)
        bs = images.size(0)
        total_loss += float(loss.item()) * bs
        n += bs
        preds = logits.argmax(dim=1)
        y_true.extend(targets.detach().cpu().tolist())
        y_pred.extend(preds.detach().cpu().tolist())
        pbar.set_postfix(loss=f"{total_loss / max(n, 1):.4f}")
    return total_loss / max(n, 1), compute_metrics(y_true, y_pred, 2)


def parse_args():
    parser = argparse.ArgumentParser(description="Train tiny_barcode W1A1 mixed INT8+BNN QAT")
    parser.add_argument("--data-root", type=str, default=_external_path("data"))
    parser.add_argument("--ckpt-root", type=str, default=_internal_path("W1A1/checkpoints/w1a1"))
    parser.add_argument("--exp-root", type=str, default=_internal_path("W1A1/experiments/w1a1"))
    parser.add_argument("--run-name", type=str, default=None)
    parser.add_argument("--latest-run-name", type=str, default="w1a1_mid_only_v1")

    parser.add_argument("--preset", type=str, default="mid_only", choices=sorted(W1A1_LAYER_PRESETS))
    parser.add_argument(
        "--binary-target-layers",
        type=str,
        default="default",
        help="default uses --preset. Example: stage2.0,stage2.1,stage2.2,stage3.0,stage3.1",
    )
    parser.add_argument("--activation-bits", type=int, default=1, choices=[1], help="Fixed to 1 for W1A1.")

    parser.add_argument("--fp32-teacher-checkpoint", type=str, default=_external_path("FP32/checkpoints/fp32_teacher/fp32_teacher/best_fp32_teacher.pth"))
    parser.add_argument("--init-checkpoint", type=str, default=_external_path("BNN/checkpoints/bnn_w1a2/bnn_w1a2/best_bnn_qat.pth"))
    parser.add_argument("--fallback-init-checkpoint", type=str, default="", help="Used if --init-checkpoint does not exist.")

    parser.add_argument("--variant", type=str, default="tiny", choices=["tiny", "small"])
    parser.add_argument("--activation", type=str, default="hardtanh", choices=["hardtanh", "relu", "relu6", "hardswish"])
    parser.add_argument("--img-size", type=int, default=128)
    parser.add_argument("--in-chans", type=int, default=1, choices=[1, 3])
    parser.add_argument("--num-classes", type=int, default=2)
    parser.add_argument("--dropout", type=float, default=0.15)
    parser.add_argument("--head-type", type=str, default="multiscale_gap_spatial2")
    parser.add_argument("--pool-size", type=int, default=2)
    parser.add_argument("--extra-blocks", type=int, default=0)
    parser.add_argument("--head-bn", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--use-residual", action=argparse.BooleanOptionalAction, default=False)
    parser.add_argument("--quantize-input", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--quantize-output", action=argparse.BooleanOptionalAction, default=False)
    parser.add_argument("--binary-weight-scale", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument(
        "--stage1-early-downsample",
        action=argparse.BooleanOptionalAction,
        default=False,
        help=(
            "Path-A FPGA-friendly topology: set stage1.0 stride=2 and stage2.0 stride=1. "
            "Weight shapes are unchanged, so old checkpoints can initialize the model."
        ),
    )

    parser.add_argument("--epochs", type=int, default=60)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--num-workers", type=int, default=4)
    parser.add_argument("--lr", type=float, default=2e-7)
    parser.add_argument("--weight-decay", type=float, default=1e-5)
    parser.add_argument("--label-smoothing", type=float, default=0.0)
    parser.add_argument("--augment", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--real-capture-augment", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--capture-aug-strength", type=float, default=0.65)
    parser.add_argument("--use-kd", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--kd-alpha", type=float, default=0.35)
    parser.add_argument("--kd-temperature", type=float, default=2.0)
    parser.add_argument("--freeze-bn-after", type=int, default=5)
    parser.add_argument("--freeze-observer-after", type=int, default=10)
    parser.add_argument("--grad-clip", type=float, default=1.0)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--device", type=str, default="auto")
    return parser.parse_args()


def make_bnn_kwargs(args, init_ckpt: Dict | None) -> Dict:
    binary_layers = resolve_binary_layers(args.preset, args.binary_target_layers)
    defaults = {
        "variant": args.variant,
        "in_chans": args.in_chans,
        "num_classes": args.num_classes,
        "activation": args.activation,
        "dropout": args.dropout,
        "pool_size": args.pool_size,
        "extra_blocks": args.extra_blocks,
        "head_type": args.head_type,
        "head_bn": args.head_bn,
        "use_residual": args.use_residual,
        "binary_target_layers": binary_layers,
        "activation_bits": 1,
        "quantize_input": args.quantize_input,
        "quantize_output": args.quantize_output,
        "binary_weight_scale": args.binary_weight_scale,
        "stage1_early_downsample": bool(args.stage1_early_downsample),
    }
    if isinstance(init_ckpt, dict):
        base = model_kwargs_from_checkpoint(init_ckpt, defaults)
    else:
        base = defaults
    # W1A1 control args must always come from this run, never from W1A2/W1A4 checkpoint metadata.
    base.update({
        "binary_target_layers": binary_layers,
        "activation_bits": 1,
        "quantize_input": args.quantize_input,
        "quantize_output": args.quantize_output,
        "binary_weight_scale": args.binary_weight_scale,
        "stage1_early_downsample": bool(args.stage1_early_downsample),
    })
    return base


def run_training(args, device, ckpt_dir: Path, exp_dir: Path):
    set_seed(args.seed)
    init_path = Path(args.init_checkpoint)
    fallback_path = Path(args.fallback_init_checkpoint) if args.fallback_init_checkpoint else None
    teacher_path = Path(args.fp32_teacher_checkpoint)
    init_ckpt, init_source = load_checkpoint_with_fallback(init_path, fallback_path, teacher_path, device)

    bnn_kwargs = make_bnn_kwargs(args, init_ckpt)
    model = create_tiny_barcode_w1a1(preset=args.preset, **bnn_kwargs).to(device)
    load_report = load_state_partial(model, init_ckpt)

    teacher = None
    if args.use_kd and teacher_path.exists():
        teacher_ckpt = load_checkpoint(teacher_path, device)
        teacher_kwargs = model_kwargs_from_checkpoint(teacher_ckpt, bnn_kwargs)
        teacher_kwargs = {k: teacher_kwargs[k] for k in [
            "variant", "in_chans", "num_classes", "activation", "dropout", "pool_size",
            "extra_blocks", "head_type", "head_bn", "use_residual",
        ]}
        teacher = create_tiny_barcode_fp32_teacher(**teacher_kwargs).to(device)
        load_state_partial(teacher, teacher_ckpt)
        teacher.eval()
        for p in teacher.parameters():
            p.requires_grad_(False)

    train_loader, val_loader = build_dataloaders(
        args.data_root,
        img_size=args.img_size,
        in_chans=bnn_kwargs["in_chans"],
        batch_size=args.batch_size,
        num_workers=args.num_workers,
        augment=args.augment,
    )

    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(args.epochs, 1))

    best_score = -1.0
    best_epoch = 0
    best_val_loss = float("inf")
    best_val_metrics = None
    history: List[Dict] = []
    binary_layers = safe_binary_target_layers(model, bnn_kwargs)
    model_config = safe_model_config(model, bnn_kwargs)

    print("=" * 78)
    print(f"Device                 : {device}")
    print(f"Run name               : {args.latest_run_name if args.run_name is None else args.run_name}")
    print(f"Preset                 : {args.preset}")
    print(f"Init checkpoint        : {init_source}")
    print(f"Fallback init          : {fallback_path}")
    print(f"FP32 teacher checkpoint: {teacher_path}")
    print(f"Checkpoint dir         : {ckpt_dir}")
    print(f"Experiment dir         : {exp_dir}")
    print(f"Model kwargs           : {bnn_kwargs}")
    print(f"Binary target layers   : {binary_layers}")
    print(f"Activation bits        : 1")
    print(f"Path-A early downsample: {bool(bnn_kwargs.get('stage1_early_downsample', False))}")
    print(f"Conv strides           : {describe_patha_strides(model)}")
    print(f"Estimated mixed size   : {estimate_mixed_precision_size_mb(model):.4f} MB")
    print(f"Loaded tensors         : {load_report['loaded']}")
    print(f"Skipped missing keys   : {load_report['num_skipped_missing_in_model']}")
    print(f"Skipped shape mismatch : {load_report['num_skipped_shape_mismatch']}")
    print(f"Missing after load     : {load_report['num_missing_keys_after_load']}")
    print(f"Unexpected after load  : {load_report['num_unexpected_keys_after_load']}")
    if load_report["skipped_shape_mismatch"]:
        print(f"Shape mismatch sample  : {load_report['skipped_shape_mismatch']}")
    print("=" * 78)

    for epoch in range(1, args.epochs + 1):
        observers_enabled = epoch <= args.freeze_observer_after
        bn_frozen = epoch > args.freeze_bn_after
        if observers_enabled:
            model.enable_observers()
        else:
            model.disable_observers()
        model.enable_fake_quant()

        lr_now = optimizer.param_groups[0]["lr"]
        print("")
        print("=" * 78)
        print(f"Epoch {epoch:03d}/{args.epochs} | LR {lr_now:.6e} | observers={observers_enabled} | bn_frozen={bn_frozen}")
        print("-" * 78)
        train_loss, train_ce, train_kd, train_metrics = train_one_epoch(model, teacher, train_loader, optimizer, device, args, bn_frozen)
        val_loss, val_metrics = evaluate(model, val_loader, device)
        scheduler.step()

        score = float(val_metrics["balanced_acc"])
        is_best = score > best_score or (abs(score - best_score) < 1e-12 and val_loss < best_val_loss)
        ckpt_obj = {
            "epoch": epoch,
            "run_name": args.latest_run_name if args.run_name is None else args.run_name,
            "preset": args.preset,
            "model_state_dict": model.state_dict(),
            "optimizer_state_dict": optimizer.state_dict(),
            "val_loss": val_loss,
            "val_metrics": val_metrics,
            "train_loss": train_loss,
            "train_metrics": train_metrics,
            "model_config": safe_model_config(model, bnn_kwargs),
            "bnn_config": {
                "binary_target_layers": list(safe_binary_target_layers(model, bnn_kwargs)),
                "activation_bits": 1,
                "stage1_early_downsample": bool(bnn_kwargs.get("stage1_early_downsample", False)),
                "downsample_policy": "pathA_stage1_0_s2_stage2_0_s1" if bool(bnn_kwargs.get("stage1_early_downsample", False)) else "original_stage1_s1_stage2_s2",
                "init_checkpoint": str(init_source),
                "fallback_init_checkpoint": str(fallback_path) if fallback_path else "",
                "fp32_teacher_checkpoint": str(teacher_path),
            },
            "args": vars(args),
        }
        if is_best:
            best_score = score
            best_epoch = epoch
            best_val_loss = val_loss
            best_val_metrics = val_metrics
            torch.save(ckpt_obj, ckpt_dir / "best_bnn_qat.pth")
        torch.save(ckpt_obj, ckpt_dir / "last_bnn_qat.pth")

        row = {
            "epoch": epoch,
            "lr": lr_now,
            "observers_enabled": observers_enabled,
            "bn_frozen": bn_frozen,
            "train_loss": train_loss,
            "train_ce": train_ce,
            "train_kd": train_kd,
            "train_acc": train_metrics["accuracy"],
            "train_balanced_acc": train_metrics["balanced_acc"],
            "val_loss": val_loss,
            "val_acc": val_metrics["accuracy"],
            "val_balanced_acc": val_metrics["balanced_acc"],
            "is_best": is_best,
        }
        history.append(row)
        save_history_csv(history, exp_dir / "history.csv")

        print(f"Train Loss      : {train_loss:.6f} | CE {train_ce:.6f} | KD {train_kd:.6f}")
        print(f"Train Accuracy  : {train_metrics['accuracy']:.4f}% | BalancedAcc {train_metrics['balanced_acc']:.4f}%")
        print(f"Val Loss        : {val_loss:.6f}")
        print(f"Val Accuracy    : {val_metrics['accuracy']:.4f}% | BalancedAcc {val_metrics['balanced_acc']:.4f}%")
        print(f"Best            : epoch {best_epoch}, Val BalancedAcc {best_score:.4f}%")
        print("=" * 78)

    save_json({
        "best_epoch": best_epoch,
        "best_val_loss": best_val_loss,
        "best_val_metrics": best_val_metrics,
        "model_config": model_config,
        "bnn_config": {
            "binary_target_layers": list(binary_layers),
            "activation_bits": 1,
            "stage1_early_downsample": bool(bnn_kwargs.get("stage1_early_downsample", False)),
            "downsample_policy": "pathA_stage1_0_s2_stage2_0_s1" if bool(bnn_kwargs.get("stage1_early_downsample", False)) else "original_stage1_s1_stage2_s2",
        },
        "estimated_mixed_precision_size_mb": estimate_mixed_precision_size_mb(model),
    }, exp_dir / "summary.json")
    print(f"Done. Best epoch: {best_epoch}, best Val BalancedAcc: {best_score:.4f}%")
    print(f"Best checkpoint: {ckpt_dir / 'best_bnn_qat.pth'}")


def main():
    args = parse_args()
    args.activation_bits = 1
    device = get_device(args.device)
    run_name = args.latest_run_name if args.run_name is None else args.run_name
    ckpt_dir, ckpt_archived = prepare_run_dir(args.ckpt_root, run_name)
    exp_dir, exp_archived = prepare_run_dir(args.exp_root, run_name)
    log_path = exp_dir / "train_log.txt"
    with log_path.open("w", encoding="utf-8") as log_file:
        tee_stdout = TeeStream(sys.stdout, log_file)
        tee_stderr = TeeStream(sys.stderr, log_file)
        with redirect_stdout(tee_stdout), redirect_stderr(tee_stderr):
            if ckpt_archived:
                print(f"Archived previous checkpoint dir: {ckpt_archived}")
            if exp_archived:
                print(f"Archived previous experiment dir: {exp_archived}")
            run_training(args, device, ckpt_dir, exp_dir)


if __name__ == "__main__":
    main()
