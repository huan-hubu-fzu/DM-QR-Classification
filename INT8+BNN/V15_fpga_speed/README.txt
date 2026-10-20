V15-P3.1 SINGLE-THREAD 2x64-BIT BNN OUTPUT 67.5 MHz
======================================

Standalone project root: D:\V15_fpga_speed

Double-click RUN_ALL_SIM_VIVADO_FPGA.bat.

If the existing xsim_verify.log already contains COMPARE PASS, the BAT reuses that
completed simulation and resumes directly from Vivado synthesis. Delete that log
whenever RTL is edited and a fresh bit-exact simulation is required.

The BAT performs:
1. Bit-exact layer simulation against the original single-output BNN core.
2. Vivado synthesis, implementation, DRC, timing and BIT/LTX generation.
3. Preparation of 401 DM + 401 QR images.
4. FPGA programming through JTAG and the complete 802-image board run.
5. Accuracy, logits and latency summary generation.

All parameters are fixed in the files. No command-line arguments are needed.
Generated build files: build\
Temporary packed images: results\temporary\
Permanent FPGA results: results\fpga\
Logs and Vivado reports: results\logs\ and results\reports\

Required board/device: XC7K325T-2FFG900I (Vivado part xc7k325tffg900-2)
Required tools: Vivado 2019.2 and Python 3 with numpy/Pillow.

Folder roles:
- model\source_checkpoint: trained PyTorch checkpoint.
- model\fpga_mem: exported fixed FPGA weights, thresholds and quantization parameters.
- rtl: optimized dual-BNN-output core and board/JTAG top.
- tb: single-output reference core and bit-exact comparison testbench.
- scripts: XSim, Vivado build and JTAG board-test scripts.
- runtime: fixed preprocessing and result summarization code.
- constraints: MK7325FA board constraints.
- 01_test_images: 401 DM and 401 QR images.
- cpu_golden: fixed 802-image CPU reference.
- build: generated Vivado project and BIT/LTX.
- results: temporary files, logs, reports and permanent FPGA results.

Architecture rationale:
- The product originally assigned this task a single-thread full-precision CNN path.
- INT8+BNN makes the model lighter and replaces scalar full-precision channel work with
  a packed 64-bit XNOR+popcount operation per BNN cycle.
- The earlier RTL already processes one 64-bit BNN channel word per cycle.
- This version keeps one control thread and shares that 64-bit activation word between
  two weight reads, two popcounts and two accumulators, producing two output channels
  in parallel. Two sequential writeback cycles preserve the existing single-write-port RAM.
