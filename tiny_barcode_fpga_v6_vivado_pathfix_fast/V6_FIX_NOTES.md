# V6 diagnosis and fix notes

## Confirmed from the supplied archive

- `02_mem/` is populated; it is not empty and is not dependent on `06_results/`.
- `06_results/` in the supplied archive was empty, so a Vivado project currently present in `06_results/vivado_project` on the PC was generated or copied separately.
- The previous simulation log elaborated with an old define:
  `TB_MEM_ROOT=D:/tiny_barcode_fpga_fix_v4_relative_paths/02_mem/`.
  This is why the DUT could not open parameter MEM files and produced `class_id=x` / logits `x`.
- All 32 model-parameter MEM files were regenerated from the supplied `00_source_model/best_bnn_qat.pth` and compared byte-for-byte; all 32 matched the supplied `02_mem/` files.
- Therefore the checkpoint-to-MEM export is consistent. The failure was stale Vivado project/elaboration path state, not stale model weights.

## Fast run

Vivado Tcl Console:

```tcl
cd D:/tiny_barcode_fpga_v6_vivado_pathfix_fast
source ./05_vivado/run_behavior_sim_batch_fast.tcl
```

Expected success criteria:
- no warning that tries to open `D:/tiny_barcode_fpga_fix_v4_relative_paths/02_mem/...`;
- `[TB][PASS] inference done`;
- `class_id` is `0` or `1`, not `x`;
- `logit0_q20` and `logit1_q20` are numeric, not `x`.
