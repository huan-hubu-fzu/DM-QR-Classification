from __future__ import annotations
import csv
import json
import shutil
import statistics
from pathlib import Path
import config


def mean(xs):
    xs = list(xs)
    return statistics.fmean(xs) if xs else 0.0


def median(xs):
    xs = list(xs)
    return statistics.median(xs) if xs else 0.0


def load_cpu_golden() -> dict[int, dict]:
    if not config.CPU_GOLDEN.exists():
        raise RuntimeError(f"Missing CPU golden: {config.CPU_GOLDEN}")
    out: dict[int, dict] = {}
    with config.CPU_GOLDEN.open("r", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            idx = int(r["index"])
            out[idx] = {
                "true_name": r["true_name"],
                "true_id": int(r["true_id"]),
                "relpath": r["relpath"],
                "input_crc32": r["input_crc32"].upper(),
                "cpu_class": int(r["cpu_class"]),
                "cpu_logit0": float(r["cpu_logit0"]),
                "cpu_logit1": float(r["cpu_logit1"]),
            }
    if len(out) != config.EXPECTED_TOTAL:
        raise RuntimeError(f"CPU golden must contain {config.EXPECTED_TOTAL} rows, found {len(out)}")
    return out


def load_manifest() -> dict[int, dict]:
    out: dict[int, dict] = {}
    with config.MANIFEST.open("r", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            out[int(r["index"])] = r
    return out


def main() -> int:
    if not config.LAST_RESULT_DIR_FILE.exists():
        raise RuntimeError(f"Missing result pointer: {config.LAST_RESULT_DIR_FILE}")
    outdir = Path(config.LAST_RESULT_DIR_FILE.read_text(encoding="utf-8").strip())
    raw_csv = outdir / "raw_predictions.csv"
    if not raw_csv.exists():
        raise RuntimeError(f"Missing FPGA result CSV: {raw_csv}")

    golden = load_cpu_golden()
    manifest = load_manifest()
    rows = []
    with raw_csv.open("r", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            idx = int(r["index"])
            if idx not in golden:
                raise RuntimeError(f"FPGA result index {idx} not found in CPU golden")
            if idx not in manifest:
                raise RuntimeError(f"FPGA result index {idx} not found in runtime manifest")
            g = golden[idx]
            m = manifest[idx]
            if r["image"] != g["relpath"] or r["true_name"] != g["true_name"] or int(r["true_id"]) != g["true_id"]:
                raise RuntimeError(f"Dataset/golden mismatch at index {idx}")
            if m["input_crc32"].upper() != g["input_crc32"]:
                raise RuntimeError(f"Preprocessed-input CRC mismatch at index {idx}; dataset or preprocessing changed")

            pred_id = int(r["pred_id"])
            true_id = int(r["true_id"])
            fpga_l0 = float(r["logit0"])
            fpga_l1 = float(r["logit1"])
            d0 = abs(fpga_l0 - g["cpu_logit0"])
            d1 = abs(fpga_l1 - g["cpu_logit1"])
            rows.append({
                **r,
                "index": idx,
                "true_id": true_id,
                "pred_id": pred_id,
                "cpu_class": g["cpu_class"],
                "cpu_logit0": g["cpu_logit0"],
                "cpu_logit1": g["cpu_logit1"],
                "fpga_cpu_pred_match": int(pred_id == g["cpu_class"]),
                "logit0_abs_error": d0,
                "logit1_abs_error": d1,
                "max_abs_logit_error": max(d0, d1),
            })

    total = len(rows)
    if total != config.EXPECTED_TOTAL:
        raise RuntimeError(f"Incomplete FPGA run: expected {config.EXPECTED_TOTAL}, found {total}")

    fpga_correct = sum(int(r["correct"]) for r in rows)
    cpu_correct = sum(int(r["cpu_class"] == r["true_id"]) for r in rows)
    cpu_mismatch = sum(not r["fpga_cpu_pred_match"] for r in rows)
    logit_tol_bad = sum(r["max_abs_logit_error"] > config.LOGIT_TOLERANCE for r in rows)

    # Confusion matrix rows=true, columns=pred. [[DM->DM, DM->QR], [QR->DM, QR->QR]]
    cm = [[0, 0], [0, 0]]
    cpu_cm = [[0, 0], [0, 0]]
    for r in rows:
        cm[r["true_id"]][r["pred_id"]] += 1
        cpu_cm[r["true_id"]][r["cpu_class"]] += 1

    fpga_ms = [float(r["fpga_inference_ms"]) for r in rows]
    load_ms = [float(r["jtag_load_ms"]) for r in rows]
    e2e_ms = [float(r["jtag_end_to_end_ms"]) for r in rows]
    errs = [r["max_abs_logit_error"] for r in rows]
    profile_names = ["stem", "s10", "s11", "s20", "s21", "s22", "s30", "s31", "head"]
    # These registers are deterministic layer-output signatures used for the
    # first-image correctness gate.  They are not hardware cycle counters.
    probe_signatures = {name: int(rows[0][f"probe_{name}"]) for name in profile_names}

    if cpu_mismatch:
        verdict = "FPGA_CPU_PREDICTION_MISMATCH"
    elif logit_tol_bad:
        verdict = "PREDICTIONS_MATCH_LOGIT_TOLERANCE_WARNING"
    else:
        verdict = "PASS_FPGA_CPU_MATCH"

    compare_csv = outdir / "per_image_compare.csv"
    fieldnames = [
        "index", "image", "true_name", "true_id", "pred_name", "pred_id", "correct",
        "cpu_class", "fpga_cpu_pred_match", "logit0", "logit1", "cpu_logit0", "cpu_logit1",
        "logit0_abs_error", "logit1_abs_error", "max_abs_logit_error",
        "inference_cycles", "fpga_inference_ms", "jtag_load_ms", "jtag_end_to_end_ms",
    ]
    with compare_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow({k: r[k] for k in fieldnames})

    wrong_dir = outdir / "wrong_samples"
    mismatch_dir = outdir / "fpga_cpu_mismatch_samples"
    if config.COPY_WRONG_SAMPLES:
        (wrong_dir / "DM").mkdir(parents=True, exist_ok=True)
        (wrong_dir / "QR").mkdir(parents=True, exist_ok=True)
        (mismatch_dir / "DM").mkdir(parents=True, exist_ok=True)
        (mismatch_dir / "QR").mkdir(parents=True, exist_ok=True)

    wrong_lines = []
    mismatch_lines = []
    for r in rows:
        src = config.ROOT / r["image"]
        if not int(r["correct"]):
            wrong_lines.append(
                f"{r['index']:03d},{r['image']},true={r['true_name']},fpga={r['pred_name']},"
                f"logits=({float(r['logit0']):+.6f},{float(r['logit1']):+.6f})"
            )
            if config.COPY_WRONG_SAMPLES and src.exists():
                shutil.copy2(src, wrong_dir / r["true_name"] / f"{r['index']:03d}_{src.name}")
        if not r["fpga_cpu_pred_match"]:
            mismatch_lines.append(
                f"{r['index']:03d},{r['image']},FPGA={r['pred_id']},CPU={r['cpu_class']},"
                f"FPGA_logits=({float(r['logit0']):+.6f},{float(r['logit1']):+.6f}),"
                f"CPU_logits=({r['cpu_logit0']:+.6f},{r['cpu_logit1']:+.6f})"
            )
            if config.COPY_WRONG_SAMPLES and src.exists():
                shutil.copy2(src, mismatch_dir / r["true_name"] / f"{r['index']:03d}_{src.name}")

    (outdir / "wrong_vs_label.txt").write_text("\n".join(wrong_lines) + ("\n" if wrong_lines else ""), encoding="utf-8")
    (outdir / "fpga_cpu_mismatch.txt").write_text("\n".join(mismatch_lines) + ("\n" if mismatch_lines else ""), encoding="utf-8")

    summary = {
        "version": "FP32_V14_NO_DDR_K9_II1_INTERLEAVED_ACCUMULATION",
        "board": "MK7325FA / XC7K325T-2FFG900I",
        "vivado_part": "xc7k325tffg900-2",
        "model_structure": "Exact FP32 teacher; folded BN; single FSM; K9; five-lane interleaved accumulation; replicated line cache; no DDR",
        "host_transport": "JTAG-to-AXI",
        "jtag_burst_fix": "reverse 32-bit WORD order inside each 256-word multi-word WRITE only",
        "total": total,
        "fpga_correct": fpga_correct,
        "fpga_wrong": total - fpga_correct,
        "fpga_accuracy_percent": 100.0 * fpga_correct / total,
        "cpu_golden_correct": cpu_correct,
        "cpu_golden_wrong": total - cpu_correct,
        "cpu_golden_accuracy_percent": 100.0 * cpu_correct / total,
        "fpga_cpu_prediction_mismatches": cpu_mismatch,
        "logit_tolerance": config.LOGIT_TOLERANCE,
        "samples_over_logit_tolerance": logit_tol_bad,
        "max_abs_logit_error": max(errs),
        "mean_abs_max_logit_error": mean(errs),
        "confusion_matrix_fpga": cm,
        "confusion_matrix_cpu": cpu_cm,
        "fpga_inference_ms": {"avg": mean(fpga_ms), "median": median(fpga_ms), "min": min(fpga_ms), "max": max(fpga_ms)},
        "jtag_load_ms": {"avg": mean(load_ms), "median": median(load_ms), "min": min(load_ms), "max": max(load_ms)},
        "jtag_end_to_end_ms": {"avg": mean(e2e_ms), "median": median(e2e_ms), "min": min(e2e_ms), "max": max(e2e_ms)},
        "hardware_probe_signatures_u32": probe_signatures,
        "verdict": verdict,
        "note": "FPGA inference latency comes from the 67.5 MHz hardware cycle counter. JTAG load/E2E latency is transport/debug overhead.",
    }
    (outdir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    report_lines = [
        "FP32 V14 FPGA 802-IMAGE FULL MODEL TEST",
        "=" * 72,
        "Model values / RTL              : FP32 teacher / FP32 V14 K9 II1-oriented datapath",
        f"Total real test images          : {total} (DM=401, QR=401)",
        f"FPGA correct / wrong            : {fpga_correct} / {total-fpga_correct}",
        f"FPGA accuracy                   : {100.0 * fpga_correct / total:.4f}%",
        f"CPU golden correct / wrong      : {cpu_correct} / {total-cpu_correct}",
        f"CPU golden accuracy             : {100.0 * cpu_correct / total:.4f}%",
        f"FPGA vs CPU prediction mismatch : {cpu_mismatch} / {total}",
        f"Logit tolerance                 : {config.LOGIT_TOLERANCE:.1e}",
        f"Samples over logit tolerance    : {logit_tol_bad} / {total}",
        f"Max abs logit error             : {max(errs):.9f}",
        f"Mean max-abs logit error        : {mean(errs):.9f}",
        "",
        "FPGA confusion matrix (rows=true, cols=pred):",
        "                 pred DM   pred QR",
        f"true DM          {cm[0][0]:7d}   {cm[0][1]:7d}",
        f"true QR          {cm[1][0]:7d}   {cm[1][1]:7d}",
        "",
        "Latency:",
        f"FPGA core avg / min / max       : {mean(fpga_ms):.6f} / {min(fpga_ms):.6f} / {max(fpga_ms):.6f} ms/img",
        f"FPGA core median                : {median(fpga_ms):.6f} ms/img",
        f"JTAG load avg                   : {mean(load_ms):.3f} ms/img",
        f"JTAG end-to-end avg             : {mean(e2e_ms):.3f} ms/img",
        "",
        "Hardware probe signatures (first image; not cycle counters):",
        *[f"{name:8s}: 0x{probe_signatures[name]:08X}" for name in profile_names],
        "",
        f"VERDICT: {verdict}",
        "Note: JTAG load/end-to-end time is not model-core latency. Use the FPGA cycle-counter latency for deployment compute latency.",
    ]
    report = "\n".join(report_lines) + "\n"
    report_path = outdir / "FULL_802_REPORT.txt"
    report_path.write_text(report, encoding="utf-8")
    config.RESULT_ROOT.mkdir(parents=True, exist_ok=True)
    config.LATEST_SUMMARY.write_text(report, encoding="utf-8")
    config.LATEST_RESULT_POINTER.write_text(str(outdir) + "\n", encoding="utf-8")

    print(report)
    print(f"Result folder: {outdir}")
    print(f"Per-image compare: {compare_csv}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
