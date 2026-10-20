# V15-P3.0 — dual INT8 output-channel compute

## What changed
The five INT8 convolution layers now execute two output channels in parallel. A single activation read is shared by two weight reads and two independent MAC accumulators. Results are committed on two sequential write cycles to retain the original one-write-port activation memories. The BNN and head stages are intentionally unchanged in this first structural stage.

## Why
The original core spends approximately 96% of inference cycles in scalar INT8 convolution read/MAC loops. This version attacks that bottleneck directly; it does not increase clock frequency.

## Files
- `tiny_barcode_int8_bnn_core.sv`: P3.0 core for later FPGA build.
- `tiny_barcode_int8_bnn_core_p3_0_candidate.sv`: identically functioning, uniquely named copy only for side-by-side simulation.
- `04_tb/p3_0_dual_int8/tb_compare_p1_p3_0_layers.sv`: bit-exact comparison of every intermediate tensor and logits against P1.
- `00_run/27_VERIFY_V15_P3_0_DUAL_INT8_ALIGNMENT.bat`: double-click simulation entry.

## Acceptance
Proceed to a board build only when every layer says `LAYER PASS` and the final line says `COMPARE PASS`.

## Approved FPGA resource budget
- Slice LUTs <= 17,000
- Block RAM Tile <= 220
- DSPs <= 48
- Routed WNS >= +0.20 ns

