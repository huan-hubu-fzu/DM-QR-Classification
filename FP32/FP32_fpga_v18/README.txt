Tiny Barcode FP32 FPGA V18
==========================

Device: XC7K325T-2FFG900I
Core clock: 67.5 MHz
Model: locked FP32 teacher, Conv-BN folded, Hardtanh 0..1
Runtime: no DDR, single control thread, JTAG validation interface

V18 changes
-----------
1. Rebased on the fully board-verified V14 implementation; V15/V16 all-layer
   PE2 resource-overflow structures are not inherited.
2. Keeps K9 parallelism, IC II=1 and five-way interleaved FP32 accumulation.
3. Applies output-channel PE2 only to s10 and s11. Other layers remain PE1.
4. s10/s11 each use one 288-bit ROM bank. Their local two-layer reader avoids
   the duplicated all-layer/all-bank wide mux that overflowed LUTs in V16.
5. Gives the ci=1 stem a direct, feedback-free accumulation assignment so its
   HLS pipeline is not falsely scheduled at II=2.
6. Removes s10/s11 cases from the generated generic read9 function, preventing
   HLS from inferring duplicate copies of those two weight ROMs.
7. Uses the unique FPGA version word FP18 to reject stale bitstreams.
8. Keeps the pre-implementation resource gate so unsafe builds stop early.

Run
---
Double-click RUN_ALL_SIM_VIVADO_FPGA.bat. Model path, dataset, device, clock
and all 802-image test parameters are fixed in the project.

Output folders
--------------
results/logs       HLS, Vivado and board-test logs
results/reports    synthesis, implementation, timing and utilization reports
results/temporary  regenerable manifests, HEX inputs and pointer files
results/fpga       timestamped 802-image board-test results

Codex did not run the long Vivado simulation/implementation/board flow. Verify
EARLY_IC Final II=1, synthesis LUT below the resource gate, timing PASS, and
FPGA/CPU prediction mismatch=0 when you run the BAT.
