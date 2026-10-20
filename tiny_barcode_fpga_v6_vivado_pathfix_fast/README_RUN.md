# V6 FPGA run guide

## 1. Behavioral simulation in Vivado GUI

```tcl
cd D:/tiny_barcode_fpga_v6_vivado_pathfix_fast
source ./05_vivado/run_behavior_sim_batch_fast.tcl
```

The script creates a fresh simulation-only project under:
`06_results/simulation_fast/vivado_project/`

It does not reuse the synthesis/implementation project and does not modify the model structure.

## 2. Success standard

The Tcl log must contain:

```text
[TB][PASS] inference done
class_id   = 0 or 1
logit0_q20 = numeric value
logit1_q20 = numeric value
```

There must be no attempt to read MEM files from `tiny_barcode_fpga_fix_v4_relative_paths`.

## 3. After behavioral simulation passes

Run `run_03_vivado_deploy_after_sim.bat` from Windows. It skips repeating the long behavioral simulation and creates/runs the clean synthesis/implementation project under `06_results/vivado_project/` for part `xc7k325tffg900-2`.

## 4. When to regenerate MEM

Only rerun `run_01_export_mem.bat` when `00_source_model/best_bnn_qat.pth` changes. Moving the project folder or recreating `06_results` does NOT require regenerating model parameter MEM files.

To change only the test image, regenerate `02_mem/input_128x128_int8.mem` with `run_00_make_input_mem.bat` or `tools/make_input_mem_128x128.py`.
