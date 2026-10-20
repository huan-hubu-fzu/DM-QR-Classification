from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = ROOT.parents[1] / "tiny_barcode" / "FP32"
CHECKPOINT = SOURCE_ROOT / "checkpoints/fp32_teacher/fp32_teacher/best_fp32_teacher.pth"
sys.path.insert(0, str(SOURCE_ROOT.parent))

from FP32.models.tiny_barcode_fp32_teacher import create_tiny_barcode_fp32_teacher


LAYERS = [
    ("stem", "stem", 1, 32, 2),
    ("s10", "stage1.0", 32, 32, 1),
    ("s11", "stage1.1", 32, 32, 1),
    ("s20", "stage2.0", 32, 64, 2),
    ("s21", "stage2.1", 64, 64, 1),
    ("s22", "stage2.2", 64, 64, 1),
    ("s30", "stage3.0", 64, 128, 2),
    ("s31", "stage3.1", 128, 128, 1),
]


def bits(v: float) -> str:
    return f"0x{struct.unpack('<I', struct.pack('<f', np.float32(v)))[0]:08X}u"


def emit_array(f, name: str, values: np.ndarray) -> None:
    flat = np.asarray(values, dtype=np.float32).reshape(-1)
    f.write('#include "fp32_weights.hpp"\n\n')
    f.write(f"const ap_uint<32> {name}[{flat.size}] = {{\n")
    for i in range(0, flat.size, 8):
        f.write("  " + ", ".join(bits(x) for x in flat[i:i + 8]))
        f.write(",\n" if i + 8 < flat.size else "\n")
    f.write("};\n\n")


def emit_packed_array(f, name: str, values: np.ndarray) -> None:
    flat = np.asarray(values, dtype=np.float32).reshape(-1)
    words = (flat.size + 8) // 9
    f.write('#include "fp32_weights.hpp"\n\n')
    f.write(f"const ap_uint<288> {name}[{words}] = {{\n")
    for base in range(0, flat.size, 9):
        packed = 0
        for lane, value in enumerate(flat[base:base + 9]):
            raw = struct.unpack('<I', struct.pack('<f', np.float32(value)))[0]
            packed |= raw << (32 * lane)
        comma = "," if base + 9 < flat.size else ""
        f.write(f'  ap_uint<288>("0x{packed:072X}"){comma}\n')
    f.write("};\n\n")


def main() -> None:
    ckpt = torch.load(CHECKPOINT, map_location="cpu")
    cfg = ckpt["model_config"]
    model = create_tiny_barcode_fp32_teacher(
        variant="tiny", activation=cfg["activation"], dropout=cfg["dropout"],
        head_type=cfg["head_type"], pool_size=cfg["pool_size"],
        extra_blocks=cfg["extra_blocks"], head_bn=cfg["head_bn"],
        use_residual=cfg["use_residual"],
    )
    model.load_state_dict(ckpt["model_state_dict"], strict=True)
    model.eval()

    arrays: list[tuple[str, np.ndarray]] = []
    meta = {"checkpoint": str(CHECKPOINT), "model_config": cfg, "layers": []}
    modules = dict(model.named_modules())
    with torch.no_grad():
        for short, path, ci, co, stride in LAYERS:
            block = modules[path]
            conv, bn = block.conv, block.bn
            scale = bn.weight / torch.sqrt(bn.running_var + bn.eps)
            w = conv.weight * scale[:, None, None, None]
            b = bn.bias - bn.running_mean * scale
            arrays += [(f"W_{short.upper()}", w.cpu().numpy()), (f"B_{short.upper()}", b.cpu().numpy())]
            meta["layers"].append({"name": short, "ci": ci, "co": co, "stride": stride,
                                   "weights": int(w.numel()), "bias": int(b.numel())})

        bn = model.head.norm
        scale = bn.weight / torch.sqrt(bn.running_var + bn.eps)
        fc_w = model.head.fc.weight * scale[None, :]
        fc_b = model.head.fc.bias + torch.sum(model.head.fc.weight * (bn.bias - bn.running_mean * scale)[None, :], dim=1)
        arrays += [("W_HEAD", fc_w.cpu().numpy()), ("B_HEAD", fc_b.cpu().numpy())]

    model_dir = ROOT / "model"
    out = model_dir / "fp32_weights.hpp"
    for stale in model_dir.glob("fp32_weight_*.cpp"):
        stale.unlink()
    # Keep every convolution bank boundary aligned to a complete 3x3 kernel.
    # V17 consumes all nine FP32 lanes of one 288-bit ROM word per IC step.
    chunk_size = 16380
    weight_layers: list[tuple[str, list[tuple[str, int, bool]]]] = []
    declarations: list[tuple[str, int, bool]] = []
    units: list[tuple[str, np.ndarray, bool]] = []
    for name, data in arrays:
        flat = np.asarray(data, dtype=np.float32).reshape(-1)
        if name == "W_HEAD":
            # The classifier is only 1408 words.  Keeping it native-width avoids
            # wasting BRAM on a 288-bit ROM and removes dynamic lane extraction
            # from the final, correctness-critical MAC loop.
            declarations.append((name, int(flat.size), False))
            units.append((name, flat, False))
            weight_layers.append((name, [(name, int(flat.size), False)]))
        elif name.startswith("W_"):
            chunks: list[tuple[str, int, bool]] = []
            for start in range(0, flat.size, chunk_size):
                chunk = flat[start:start + chunk_size]
                chunk_name = f"{name}_BANK{start // chunk_size}"
                chunks.append((chunk_name, int(chunk.size), True))
                declarations.append((chunk_name, (int(chunk.size) + 8) // 9, True))
                units.append((chunk_name, chunk, True))
            weight_layers.append((name, chunks))
        else:
            declarations.append((name, int(flat.size), False))
            units.append((name, flat, False))
    with out.open("w", encoding="utf-8", newline="\n") as f:
        f.write("#pragma once\n#include <ap_int.h>\n\n")
        for name, size, packed in declarations:
            width = 288 if packed else 32
            f.write(f"extern const ap_uint<{width}> {name}[{size}];\n")
        f.write("\nap_uint<32> fp32_weight_read(ap_uint<4> layer, ap_uint<18> index);\n")
        f.write("ap_uint<288> fp32_weight_read9(ap_uint<4> layer, ap_uint<18> index);\n")
    for index, (name, data, packed) in enumerate(units):
        unit = model_dir / f"fp32_weight_{index:02d}_{name.lower()}.cpp"
        with unit.open("w", encoding="utf-8", newline="\n") as f:
            (emit_packed_array if packed else emit_array)(f, name, data)
    reader = model_dir / "fp32_weight_reader.cpp"
    with reader.open("w", encoding="utf-8", newline="\n") as f:
        f.write('#include "fp32_weights.hpp"\n\n')
        f.write("ap_uint<32> fp32_weight_read(ap_uint<4> layer, ap_uint<18> index) {\n")
        f.write("#pragma HLS INLINE\n  switch (layer) {\n")
        for layer_id, (_, chunks) in enumerate(weight_layers):
            f.write(f"    case {layer_id}:\n")
            base = 0
            for chunk_id, (chunk_name, size, packed) in enumerate(chunks):
                condition = "if" if chunk_id == 0 else "else if"
                f.write(f"      {condition} (index < {base + size}) {{\n")
                f.write(f"        ap_uint<18> local = index - {base};\n")
                if packed:
                    f.write(f"        ap_uint<288> word = {chunk_name}[local / 9];\n")
                    f.write("        return word >> ((local % 9) * 32);\n")
                else:
                    f.write(f"        return {chunk_name}[local];\n")
                f.write("      }\n")
                base += size
            f.write("      return 0;\n")
        f.write("    default: return 0;\n  }\n}\n")
        f.write("\nap_uint<288> fp32_weight_read9(ap_uint<4> layer, ap_uint<18> index) {\n")
        f.write("#pragma HLS INLINE\n  switch (layer) {\n")
        for layer_id, (_, chunks) in enumerate(weight_layers[:8]):
            # V18 s10/s11 are owned exclusively by conv3x3_early_pe2, which
            # reads their single ROM banks directly.  Keeping cases 1/2 in
            # this generic reader makes HLS infer a second copy of both ROMs.
            if layer_id in (1, 2):
                continue
            f.write(f"    case {layer_id}:\n")
            base = 0
            for chunk_id, (chunk_name, size, packed) in enumerate(chunks):
                condition = "if" if chunk_id == 0 else "else if"
                f.write(f"      {condition} (index < {base + size}) {{\n")
                f.write(f"        ap_uint<18> local = index - {base};\n")
                f.write(f"        return {chunk_name}[local / 9];\n")
                f.write("      }\n")
                base += size
            f.write("      return 0;\n")
        f.write("    default: return 0;\n  }\n}\n")
    (ROOT / "model/model_manifest.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"Exported {sum(a.size for _, a in arrays):,} FP32 constants into {len(units)} ROM-bank units")


if __name__ == "__main__":
    main()
