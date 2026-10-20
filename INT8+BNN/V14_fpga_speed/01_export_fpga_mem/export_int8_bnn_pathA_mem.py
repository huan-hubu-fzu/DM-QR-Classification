#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Export the user's tiny_barcode Path-A INT8+BNN checkpoint to FPGA-friendly .mem files.

Source model schedule, copied from the native C++ implementation:
    input 128x128 qint8 CHW
    stem      INT8 conv 3x3 s2 p1 -> u8 HWC 64x64x32
    stage1.0  INT8 conv 3x3 s2 p1 -> u8 HWC 32x32x32
    stage1.1  INT8 conv 3x3 s1 p1 -> u8 HWC 32x32x32
    stage2.0  INT8 conv 3x3 s1 p1 -> accumulator threshold -> W1A1 bits 32x32x64
    stage2.1  W1A1 3x3 -> threshold -> W1A1 bits 32x32x64
    stage2.2  W1A1 3x3 -> fixed-point BN/requant -> u8 HWC 32x32x64
    stage3.0  INT8 conv 3x3 s2 p1 -> accumulator threshold -> W1A1 bits 16x16x128
    stage3.1  W1A1 3x3 -> fixed-point BN/requant -> u8 HWC 16x16x128
    head       multiscale average features -> int8 BN -> int8 FC -> q20 logits

The .mem files are hex, one scalar per line. Signed values use two's complement.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import torch

INPUT_H = 128
INPUT_W = 128
EPS = 1e-5


def load_state_dict(checkpoint: Path) -> dict[str, torch.Tensor]:
    ckpt = torch.load(checkpoint, map_location="cpu", weights_only=False)
    sd = ckpt.get("model_state_dict", ckpt)
    return {k: v.detach().cpu() if torch.is_tensor(v) else v for k, v in sd.items()}


def tensor(sd: dict[str, Any], name: str) -> np.ndarray:
    return sd[name].detach().cpu().float().numpy()


def scalar(sd: dict[str, Any], name: str) -> float:
    return float(tensor(sd, name).reshape(-1)[0])


def round_half_away_from_zero(x: float) -> int:
    # C++ std::llround semantics for positive/negative half cases.
    return int(math.floor(x + 0.5)) if x >= 0 else int(math.ceil(x - 0.5))


def round_shift_i64(v: int, shift: int) -> int:
    if shift <= 0:
        return int(v << (-shift))
    off = 1 << (shift - 1)
    if v >= 0:
        return int((v + off) >> shift)
    return -int(((-v) + off) >> shift)


def clamp(v: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, int(v)))


def make_affine_param(real_multiplier: float, real_bias: float, shift: int) -> tuple[int, int, int]:
    mul = round_half_away_from_zero(real_multiplier * float(1 << shift))
    bias = round_half_away_from_zero(real_bias * float(1 << shift))
    if mul < -(2**31) or mul > 2**31 - 1:
        raise ValueError(f"multiplier out of int32 range: {mul}")
    if bias < -(2**63) or bias > 2**63 - 1:
        raise ValueError(f"bias out of int64 range: {bias}")
    return int(mul), int(bias), int(shift)


def requant_u8(acc: int, mul: int, bias: int, shift: int) -> int:
    return clamp(round_shift_i64(int(acc) * int(mul) + int(bias), int(shift)), 0, 255)


def requant_s8_from_u8(q: int, mul: int, bias: int, shift: int) -> int:
    return clamp(round_shift_i64(int(q) * int(mul) + int(bias), int(shift)), -128, 127)


def fold_conv_bn(sd: dict[str, Any], prefix: str) -> tuple[np.ndarray, np.ndarray]:
    w = tensor(sd, f"{prefix}.conv_bn.conv.weight")
    gamma = tensor(sd, f"{prefix}.conv_bn.bn.weight")
    beta = tensor(sd, f"{prefix}.conv_bn.bn.bias")
    mean = tensor(sd, f"{prefix}.conv_bn.bn.running_mean")
    var = tensor(sd, f"{prefix}.conv_bn.bn.running_var")
    invstd = 1.0 / np.sqrt(var + EPS)
    mul = gamma * invstd
    wf = w * mul[:, None, None, None]
    bf = beta - mean * mul
    return wf.astype(np.float32), bf.astype(np.float32)


def quant_per_oc_s8(wf: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    out_c = wf.shape[0]
    flat = wf.reshape(out_c, -1)
    scales = np.max(np.abs(flat), axis=1) / 127.0
    scales = np.where(scales == 0, 1.0, scales).astype(np.float32)
    q = np.round(flat / scales[:, None]).clip(-127, 127).astype(np.int8).reshape(wf.shape)
    return q, scales


def oihw_to_ohwi_3x3(w_oihw: np.ndarray) -> np.ndarray:
    oc, ic, kh, kw = w_oihw.shape
    assert kh == 3 and kw == 3
    out = np.zeros((oc, 9, ic), dtype=np.int8)
    for o in range(oc):
        for ky in range(3):
            for kx in range(3):
                out[o, ky * 3 + kx, :] = w_oihw[o, :, ky, kx]
    return out.reshape(-1)


def bnn_params(sd: dict[str, Any], prefix: str, use_alpha: bool = True) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    w = tensor(sd, f"{prefix}.conv_bn.conv.weight")
    gamma = tensor(sd, f"{prefix}.conv_bn.bn.weight")
    beta = tensor(sd, f"{prefix}.conv_bn.bn.bias")
    mean = tensor(sd, f"{prefix}.conv_bn.bn.running_mean")
    var = tensor(sd, f"{prefix}.conv_bn.bn.running_var")
    invstd = 1.0 / np.sqrt(var + EPS)
    alpha = np.mean(np.abs(w.reshape(w.shape[0], -1)), axis=1).astype(np.float32) if use_alpha else np.ones(w.shape[0], np.float32)
    bn_mul = (alpha * gamma * invstd).astype(np.float32)
    bn_add = (beta - mean * gamma * invstd).astype(np.float32)
    return pack_bits_oihw(w), bn_mul, bn_add


def pack_bits_oihw(w: np.ndarray) -> np.ndarray:
    # Layout [oc][ky][kx][cword], bit=1 means +1, bit=0 means -1.
    oc, ic, kh, kw = w.shape
    cwords = (ic + 63) // 64
    arr = np.zeros((oc, kh, kw, cwords), dtype=np.uint64)
    for o in range(oc):
        for ky in range(kh):
            for kx in range(kw):
                for i in range(ic):
                    if w[o, i, ky, kx] >= 0:
                        arr[o, ky, kx, i // 64] |= np.uint64(1) << np.uint64(i % 64)
    return arr.reshape(-1)


def pre_threshold(sd: dict[str, Any], prefix: str, q8_scale: float) -> np.ndarray:
    beta = tensor(sd, f"{prefix}.pre_quant.beta").reshape(-1)
    return np.ceil(beta / q8_scale).clip(0, 255).astype(np.int32)


def q_from_dot(dot: int, mul: float, add: float, out_scale: float) -> int:
    real = mul * float(dot) + add
    q = np.rint(real / out_scale)
    return int(np.clip(q, 0, 255))


def dot_threshold_from_prev(prev_mul: np.ndarray, prev_add: np.ndarray, next_pre_thr: np.ndarray, out_scale: float, in_c: int) -> tuple[np.ndarray, np.ndarray]:
    maxd = 9 * in_c
    th = np.zeros_like(next_pre_thr, dtype=np.int32)
    direction = np.ones_like(next_pre_thr, dtype=np.int32)
    for oc in range(len(next_pre_thr)):
        mul = float(prev_mul[oc])
        add = float(prev_add[oc])
        target = int(next_pre_thr[oc])
        vals = []
        for d in range(-maxd, maxd + 1):
            if q_from_dot(d, mul, add, out_scale) >= target:
                vals.append(d)
        if mul >= 0:
            direction[oc] = 1
            th[oc] = min(vals) if vals else maxd + 1
        else:
            direction[oc] = -1
            th[oc] = max(vals) if vals else -maxd - 1
    return th, direction


def init_conv_rq(w_scale: np.ndarray, bias: np.ndarray, in_scale: float, out_scale: float, shift: int = 30) -> tuple[np.ndarray, np.ndarray]:
    muls, biases = [], []
    for s, b in zip(w_scale.reshape(-1), bias.reshape(-1)):
        m, qbias, _ = make_affine_param(float(in_scale) * float(s) / float(out_scale), float(b) / float(out_scale), shift)
        muls.append(m)
        biases.append(qbias)
    return np.array(muls, dtype=np.int32), np.array(biases, dtype=np.int64)


def init_bnn_u8_rq(bn_mul: np.ndarray, bn_add: np.ndarray, out_scale: float, shift: int = 20) -> tuple[np.ndarray, np.ndarray]:
    muls, biases = [], []
    for m0, b0 in zip(bn_mul.reshape(-1), bn_add.reshape(-1)):
        m, qbias, _ = make_affine_param(float(m0) / float(out_scale), float(b0) / float(out_scale), shift)
        muls.append(m)
        biases.append(qbias)
    return np.array(muls, dtype=np.int32), np.array(biases, dtype=np.int64)


def find_acc_threshold_for_u8_threshold(rq_mul: int, rq_bias: int, shift: int, q_threshold: int, max_abs_acc: int) -> int:
    if q_threshold <= 0:
        return -(2**31)
    if q_threshold > 255:
        return 2**31 - 1
    if rq_mul <= 0:
        raise RuntimeError("conv-to-bits accumulator threshold expects positive multiplier")

    def ok(acc: int) -> bool:
        return requant_u8(acc, rq_mul, rq_bias, shift) >= q_threshold

    lo0, hi0 = -max_abs_acc, max_abs_acc
    if ok(lo0):
        return lo0
    if not ok(hi0):
        return hi0 + 1
    lo, hi = lo0, hi0
    while lo + 1 < hi:
        mid = lo + (hi - lo) // 2
        if ok(mid):
            hi = mid
        else:
            lo = mid
    return hi


def acc_thresholds_from_u8(rq_mul: np.ndarray, rq_bias: np.ndarray, q_thr: np.ndarray, in_c: int) -> np.ndarray:
    max_abs_acc = 9 * in_c * 255 * 127
    out = []
    for oc in range(len(q_thr)):
        out.append(find_acc_threshold_for_u8_threshold(int(rq_mul[oc]), int(rq_bias[oc]), 30, int(q_thr[oc]), max_abs_acc))
    return np.array(out, dtype=np.int32)


def init_head_norm_rq(sd: dict[str, Any], head_feat_scale: float, head_norm_scale: float) -> tuple[np.ndarray, np.ndarray]:
    weight = tensor(sd, "head.norm.weight")
    bias = tensor(sd, "head.norm.bias")
    mean = tensor(sd, "head.norm.running_mean")
    var = tensor(sd, "head.norm.running_var")
    muls, biases = [], []
    for i in range(weight.size):
        invstd = 1.0 / math.sqrt(float(var[i]) + EPS)
        a = float(head_feat_scale) * invstd * float(weight[i]) / float(head_norm_scale)
        b = (-float(mean[i]) * invstd * float(weight[i]) + float(bias[i])) / float(head_norm_scale)
        m, qb, _ = make_affine_param(a, b, 20)
        muls.append(m)
        biases.append(qb)
    return np.array(muls, dtype=np.int32), np.array(biases, dtype=np.int64)


def quant_fc(sd: dict[str, Any]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    w = tensor(sd, "head.fc.weight")
    out_c = w.shape[0]
    scales = np.max(np.abs(w), axis=1) / 127.0
    scales = np.where(scales == 0, 1.0, scales).astype(np.float32)
    q = np.round(w / scales[:, None]).clip(-127, 127).astype(np.int8)
    bias = tensor(sd, "head.fc.bias").astype(np.float32)
    return q, scales, bias


def load_gray_128(path: Path) -> np.ndarray:
    try:
        from PIL import Image
        img = Image.open(path).convert("L").resize((INPUT_W, INPUT_H), Image.BILINEAR)
        return np.asarray(img, dtype=np.float32)
    except Exception as pil_err:
        try:
            import cv2
            img = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
            if img is None:
                raise RuntimeError(f"cv2 failed to read {path}")
            img = cv2.resize(img, (INPUT_W, INPUT_H), interpolation=cv2.INTER_LINEAR)
            return img.astype(np.float32)
        except Exception as cv_err:
            raise RuntimeError(f"failed to read {path}: PIL={pil_err}; cv2={cv_err}")


def image_to_i8(gray: np.ndarray) -> np.ndarray:
    q = np.rint((gray / 127.5 - 1.0) * 128.0)
    return np.clip(q, -128, 127).astype(np.int8).reshape(-1)


def write_hex_mem(path: Path, arr: np.ndarray, width_bits: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    flat = np.asarray(arr).reshape(-1)
    mask = (1 << width_bits) - 1
    nhex = (width_bits + 3) // 4
    with path.open("w", encoding="ascii", newline="\n") as f:
        for x in flat:
            f.write(f"{int(x) & mask:0{nhex}X}\n")


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkpoint", default=str(root / "00_source_model" / "best_bnn_qat.pth"))
    ap.add_argument("--sample-image", default=str(root / "00_source_model" / "sample_DM_000000.jpg"))
    ap.add_argument("--out-dir", default=str(root / "02_mem"))
    args = ap.parse_args()

    checkpoint = Path(args.checkpoint)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    sd = load_state_dict(checkpoint)

    input_scale = scalar(sd, "input_quant.fake_quant.scale")
    q8_scale = scalar(sd, "stem.post_quant.scale")
    head_feat_scale = scalar(sd, "head.feat_quant.scale")
    head_norm_scale = scalar(sd, "head.norm_quant.scale")
    s22_post_scale = scalar(sd, "stage2.2.post_quant.scale")
    s31_post_scale = scalar(sd, "stage3.1.post_quant.scale")
    head_features = int(sd["head.fc.weight"].shape[1])

    conv_prefixes = {
        "stem": "stem",
        "stage1_0": "stage1.0",
        "stage1_1": "stage1.1",
        "stage2_0": "stage2.0",
        "stage3_0": "stage3.0",
    }
    conv_q: dict[str, np.ndarray] = {}
    conv_scale: dict[str, np.ndarray] = {}
    conv_bias: dict[str, np.ndarray] = {}
    conv_rq_mul: dict[str, np.ndarray] = {}
    conv_rq_bias: dict[str, np.ndarray] = {}

    in_scales = {
        "stem": input_scale,
        "stage1_0": q8_scale,
        "stage1_1": q8_scale,
        "stage2_0": q8_scale,
        "stage3_0": q8_scale,
    }
    for name, prefix in conv_prefixes.items():
        wf, bf = fold_conv_bn(sd, prefix)
        q, sc = quant_per_oc_s8(wf)
        conv_q[name] = q
        conv_scale[name] = sc
        conv_bias[name] = bf
        rq_m, rq_b = init_conv_rq(sc, bf, in_scales[name], q8_scale, 30)
        conv_rq_mul[name] = rq_m
        conv_rq_bias[name] = rq_b

    s21_bits, s21_bn_mul, s21_bn_add = bnn_params(sd, "stage2.1")
    s22_bits, s22_bn_mul, s22_bn_add = bnn_params(sd, "stage2.2")
    s31_bits, s31_bn_mul, s31_bn_add = bnn_params(sd, "stage3.1")

    s21_pre_thr = pre_threshold(sd, "stage2.1", q8_scale)
    s22_pre_thr = pre_threshold(sd, "stage2.2", q8_scale)
    s31_pre_thr = pre_threshold(sd, "stage3.1", q8_scale)
    s21_to_s22_dot_thr, s21_to_s22_dir = dot_threshold_from_prev(s21_bn_mul, s21_bn_add, s22_pre_thr, q8_scale, 64)

    s20_acc_thr = acc_thresholds_from_u8(conv_rq_mul["stage2_0"], conv_rq_bias["stage2_0"], s21_pre_thr, 32)
    s30_acc_thr = acc_thresholds_from_u8(conv_rq_mul["stage3_0"], conv_rq_bias["stage3_0"], s31_pre_thr, 64)

    s22_rq_mul, s22_rq_bias = init_bnn_u8_rq(s22_bn_mul, s22_bn_add, s22_post_scale, 20)
    s31_rq_mul, s31_rq_bias = init_bnn_u8_rq(s31_bn_mul, s31_bn_add, s31_post_scale, 20)
    head_norm_rq_mul, head_norm_rq_bias = init_head_norm_rq(sd, head_feat_scale, head_norm_scale)
    head_fc_w_i8, head_fc_w_scale, head_fc_bias = quant_fc(sd)

    fc_out_mul_q30 = np.array([round_half_away_from_zero(float(head_norm_scale) * float(s) * float(1 << 30)) for s in head_fc_w_scale], dtype=np.int64)
    fc_out_bias_q20 = np.array([round_half_away_from_zero(float(b) * float(1 << 20)) for b in head_fc_bias], dtype=np.int64)

    s2_sum_to_feat_q30 = round_half_away_from_zero(float(q8_scale) / float(32 * 32) / float(head_feat_scale) * float(1 << 30))
    s3_global_sum_to_feat_q30 = round_half_away_from_zero(float(q8_scale) / float(16 * 16) / float(head_feat_scale) * float(1 << 30))
    s3_pool_sum_to_feat_q30 = round_half_away_from_zero(float(q8_scale) / float(8 * 8) / float(head_feat_scale) * float(1 << 30))

    # Weights: stem keeps OIHW, other INT8 convs are exported as OHWI to match the RTL MAC schedule.
    write_hex_mem(out_dir / "stem_w_i8.mem", conv_q["stem"].reshape(-1), 8)
    write_hex_mem(out_dir / "stage1_0_w_ohwi_i8.mem", oihw_to_ohwi_3x3(conv_q["stage1_0"]), 8)
    write_hex_mem(out_dir / "stage1_1_w_ohwi_i8.mem", oihw_to_ohwi_3x3(conv_q["stage1_1"]), 8)
    write_hex_mem(out_dir / "stage2_0_w_ohwi_i8.mem", oihw_to_ohwi_3x3(conv_q["stage2_0"]), 8)
    write_hex_mem(out_dir / "stage3_0_w_ohwi_i8.mem", oihw_to_ohwi_3x3(conv_q["stage3_0"]), 8)

    for name in conv_prefixes:
        write_hex_mem(out_dir / f"{name}_rq_mul_i32.mem", conv_rq_mul[name], 32)
        write_hex_mem(out_dir / f"{name}_rq_bias_i64.mem", conv_rq_bias[name], 64)

    write_hex_mem(out_dir / "stage2_0_acc_threshold_i32.mem", s20_acc_thr, 32)
    write_hex_mem(out_dir / "stage3_0_acc_threshold_i32.mem", s30_acc_thr, 32)
    write_hex_mem(out_dir / "stage2_1_w_bits_u64.mem", s21_bits, 64)
    write_hex_mem(out_dir / "stage2_1_dot_threshold_i32.mem", s21_to_s22_dot_thr, 32)
    write_hex_mem(out_dir / "stage2_1_direction_i32.mem", s21_to_s22_dir, 32)
    write_hex_mem(out_dir / "stage2_2_w_bits_u64.mem", s22_bits, 64)
    write_hex_mem(out_dir / "stage2_2_rq_mul_i32.mem", s22_rq_mul, 32)
    write_hex_mem(out_dir / "stage2_2_rq_bias_i64.mem", s22_rq_bias, 64)
    write_hex_mem(out_dir / "stage3_1_w_bits_u64.mem", s31_bits, 64)
    write_hex_mem(out_dir / "stage3_1_rq_mul_i32.mem", s31_rq_mul, 32)
    write_hex_mem(out_dir / "stage3_1_rq_bias_i64.mem", s31_rq_bias, 64)

    write_hex_mem(out_dir / "head_norm_rq_mul_i32.mem", head_norm_rq_mul, 32)
    write_hex_mem(out_dir / "head_norm_rq_bias_i64.mem", head_norm_rq_bias, 64)
    write_hex_mem(out_dir / "head_fc_w_i8.mem", head_fc_w_i8.reshape(-1), 8)
    write_hex_mem(out_dir / "head_fc_out_mul_q30_i64.mem", fc_out_mul_q30, 64)
    write_hex_mem(out_dir / "head_fc_out_bias_q20_i64.mem", fc_out_bias_q20, 64)
    write_hex_mem(out_dir / "head_sum_mul_q30_i64.mem", np.array([s2_sum_to_feat_q30, s3_global_sum_to_feat_q30, s3_pool_sum_to_feat_q30], dtype=np.int64), 64)

    sample_image = Path(args.sample_image)
    if sample_image.exists():
        input_i8 = image_to_i8(load_gray_128(sample_image))
    else:
        # Fallback deterministic test pattern; useful when only the checkpoint is copied.
        yy, xx = np.meshgrid(np.arange(INPUT_H), np.arange(INPUT_W), indexing="ij")
        gray = ((xx * 3 + yy * 5) & 255).astype(np.float32)
        input_i8 = image_to_i8(gray)
    write_hex_mem(out_dir / "input_sample_i8.mem", input_i8, 8)

    summary = {
        "model": "tiny_barcode Path-A INT8+BNN mixed precision",
        "source_checkpoint": str(checkpoint),
        "input_h": INPUT_H,
        "input_w": INPUT_W,
        "input_layout": "CHW qint8, one grayscale channel",
        "input_scale": input_scale,
        "q8_scale": q8_scale,
        "head_feat_scale": head_feat_scale,
        "head_norm_scale": head_norm_scale,
        "head_features": head_features,
        "schedule": [
            "stem: int8 conv s2 p1 -> u8 64x64x32",
            "stage1.0: int8 conv s2 p1 -> u8 32x32x32",
            "stage1.1: int8 conv s1 p1 -> u8 32x32x32",
            "stage2.0: int8 conv s1 p1 -> accumulator threshold -> bits 32x32x64",
            "stage2.1: W1A1 XNOR-popcount -> threshold -> bits 32x32x64",
            "stage2.2: W1A1 XNOR-popcount -> fixed-point requant -> u8 32x32x64",
            "stage3.0: int8 conv s2 p1 -> accumulator threshold -> bits 16x16x128",
            "stage3.1: W1A1 XNOR-popcount -> fixed-point requant -> u8 16x16x128",
            "head: stage2 GAP + stage3 GAP + stage3 2x2 AVG -> int8 BN -> int8 FC",
        ],
        "fixed_point_shifts": {
            "int8_conv_requant_shift": 30,
            "bnn_to_u8_requant_shift": 20,
            "head_norm_shift": 20,
            "head_sum_shift": 30,
            "head_fc_mul_shift": 30,
            "head_logit_output_q": 20,
        },
        "mem_files": sorted(p.name for p in out_dir.glob("*.mem")),
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote FPGA mem files to: {out_dir}")
    print(f"HEAD_FEATURES={head_features}, sample_image={sample_image if sample_image.exists() else 'synthetic fallback'}")
    print(f"stage2_0_acc_threshold[0:4]={s20_acc_thr[:4].tolist()}")
    print(f"stage3_0_acc_threshold[0:4]={s30_acc_thr[:4].tolist()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
