V16 INT8 SIMD4 x PE2 + BNN 64-bit x PE2, 67.5 MHz
====================================================

Purpose
-------
This version preserves the V15 model, quantization parameters, weights and
single-FSM control. It widens the non-stem INT8 convolution datapath from one
input channel per cycle to four input channels per cycle, while retaining two
parallel output channels. BNN layers retain 64-bit XNOR-popcount and PE2.

Project layout
--------------
model/                         Locked model data and FPGA MEM files.
model/fpga_mem/*i8x4.mem       V16 packed four-byte INT8 weight ROM images.
rtl/tiny_barcode_int8_bnn_core.sv
                               V16 inference core.
rtl/tiny_barcode_mk7325fa_jtag_top.sv
                               JTAG-AXI board wrapper and cycle counter.
tb/tiny_barcode_v15_golden_core.sv
                               Frozen V15 simulation-only golden RTL.
tb/tb_compare_v15_v16_layers.sv
                               V15-versus-V16 layer comparison testbench.
runtime/pack_int8_simd4.py     Regenerates packed SIMD4 weight MEM files.
runtime/prepare_802.py         Prepares the fixed 802-image board dataset.
runtime/summarize_802.py       Produces accuracy, mismatch and latency reports.
scripts/verify_sim.bat         Runs bit-exact V15/V16 RTL comparison.
scripts/build_fpga.tcl         Builds the 67.5 MHz FPGA bitstream and reports.
scripts/program_fpga_802.tcl   Programs the board and tests all 802 images.
RUN_ALL_SIM_VIVADO_FPGA.bat    One-click simulation, build and board-test flow.
RUN_FPGA_802_ONLY.bat          One-click board test using an existing bitstream.

Generated files
---------------
build/                         Vivado project, bitstream and BOARD_READY marker.
results/logs/                  Simulation, build and board execution logs.
results/reports/               Timing, utilization and DRC reports.
results/temporary/             Regenerable manifests, image hex and sim work.
results/fpga/                  Timestamped 802-image results and summaries.

How to run
----------
Double-click RUN_ALL_SIM_VIVADO_FPGA.bat for the complete verified flow.
After a successful build, double-click RUN_FPGA_802_ONLY.bat to repeat only
the real-board 802-image measurement.

Acceptance gates
----------------
1. V15/V16 simulation must report [COMPARE PASS].
2. Routed WNS must be at least +0.20 ns at 67.5 MHz.
3. LUT <= 17000, BRAM <= 225, DSP <= 48 (device total is 445 BRAM tiles).
4. FPGA/CPU prediction mismatch must be 0/802.
5. No sample may exceed the configured logit tolerance.

V15 remains the immutable golden baseline at D:\V15_fpga_speed.
