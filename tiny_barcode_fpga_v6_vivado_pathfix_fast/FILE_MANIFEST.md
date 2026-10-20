# FILE_MANIFEST

## 00_source_model

- `best_bnn_qat.pth`：从你上传的 `tiny_barcode_bnn_native_cpu_pathA_v2_8_windows/model/` 复制出的 INT8+BNN Path-A checkpoint。
- `sample_DM_000000.jpg`：从你上传的测试样本复制出的默认仿真输入图。导出脚本会把它转换成 `02_mem/input_sample_i8.mem`。

## 00_reference_cpu

- `tiny_barcode_native.cpp`：你当前 CPU native C++ 推理逻辑，作为 FPGA RTL 结构和量化顺序参考。
- `tiny_barcode_native.h`：CPU native C++ 接口定义。
- `tiny_barcode_native_params.h`：你已有的 CPU 参数头文件，用于人工核对。

## 01_export_fpga_mem

- `export_int8_bnn_pathA_mem.py`：从 checkpoint 导出完整 FPGA 参数，包括 INT8 权重、fixed-point requant 参数、BNN packed bits、BNN 阈值、head 参数和默认 input mem。

## 02_mem

- `input_128x128_int8.mem`：Vivado testbench 默认加载的 128x128 灰度输入，qint8，一行一个 8-bit hex。
- `input_sample_i8.mem`：128x128 灰度输入，qint8，CHW，一行一个 8-bit hex。
- `stem_w_i8.mem`：stem INT8 权重，OIHW。
- `stage1_0_w_ohwi_i8.mem`：stage1.0 INT8 权重，OHWI。
- `stage1_1_w_ohwi_i8.mem`：stage1.1 INT8 权重，OHWI。
- `stage2_0_w_ohwi_i8.mem`：stage2.0 INT8 权重，OHWI。
- `stage3_0_w_ohwi_i8.mem`：stage3.0 INT8 权重，OHWI。
- `*_rq_mul_i32.mem`：fixed-point requant multiplier，signed int32。
- `*_rq_bias_i64.mem`：fixed-point requant bias，signed int64。
- `stage2_0_acc_threshold_i32.mem`：stage2.0 INT8 conv accumulator 到 stage2.1 W1A1 输入 bit 的阈值。
- `stage3_0_acc_threshold_i32.mem`：stage3.0 INT8 conv accumulator 到 stage3.1 W1A1 输入 bit 的阈值。
- `stage2_1_w_bits_u64.mem`：stage2.1 BNN packed weights，一行一个 64-bit word。
- `stage2_1_dot_threshold_i32.mem`：stage2.1 BNN dot 阈值。
- `stage2_1_direction_i32.mem`：stage2.1 dot 阈值比较方向。
- `stage2_2_w_bits_u64.mem`：stage2.2 BNN packed weights。
- `stage2_2_rq_mul_i32.mem` / `stage2_2_rq_bias_i64.mem`：stage2.2 BNN dot 到 uint8 的 fixed-point requant。
- `stage3_1_w_bits_u64.mem`：stage3.1 BNN packed weights。
- `stage3_1_rq_mul_i32.mem` / `stage3_1_rq_bias_i64.mem`：stage3.1 BNN dot 到 uint8 的 fixed-point requant。
- `head_norm_rq_mul_i32.mem` / `head_norm_rq_bias_i64.mem`：head batch norm fixed-point requant。
- `head_fc_w_i8.mem`：head FC int8 权重。
- `head_fc_out_mul_q30_i64.mem` / `head_fc_out_bias_q20_i64.mem`：FC 输出 logit 的 fixed-point 参数。
- `head_sum_mul_q30_i64.mem`：stage2 GAP、stage3 GAP、stage3 2x2 AVG 的 sum-to-feature multiplier。
- `summary.json`：导出摘要。

## 03_rtl

- `tiny_barcode_int8_bnn_core.sv`：完整模型 SystemVerilog core，包含 INT8 conv、INT8->BNN threshold bridge、W1A1 XNOR-popcount、head 和最终 class 输出。

## 04_tb

- `tb_tiny_barcode_int8_bnn_core.sv`：Vivado xsim 行为仿真 testbench。
- `tb_tiny_barcode_int8_bnn_core_fast.sv`：少打印日志的快速行为仿真 testbench。
- `tb_full_reference.sv`：完整 testbench 备份版本，和主 testbench 保持同样路径修复。
- `run_xsim_behavioral_from_root.tcl`：只跑行为仿真的 Vivado Tcl helper。

## 05_vivado

- `run_vivado_full_model.tcl`：Vivado project-mode 自动流程：simulation、synthesis、implementation、report 输出。
- `constraints/tiny_barcode_40mhz.xdc`：40.000 MHz 时钟约束。

## 06_results

- `simulation/`：行为仿真项目和日志。
- `synthesis/`：post-synth/post-route checkpoint。
- `timing/`：timing summary report。
- `utilization/`：utilization report。
- `power/`：power report。
- `logs/`：DRC 和运行配置。

## 根目录脚本

- `run_00_make_input_mem.bat` / `run_00_make_input_mem.sh`：一键把 `01_test_images/test_qr.png` 转成 `02_mem/input_128x128_int8.mem`。
- `run_01_export_mem.bat` / `run_01_export_mem.sh`：一键导出 `.mem`。
- `run_02_vivado_full_model.bat` / `run_02_vivado_full_model.sh`：一键跑 Vivado 完整流程。

## FIX v4 added/modified files

- `tools/make_input_mem_128x128.py`：全文替换为相对路径、可传参、与导出脚本一致的量化版本。
- `04_tb/tb_tiny_barcode_int8_bnn_core.sv`：默认输入 mem 改为项目内路径，并保留 `+INPUT_MEM` 覆盖。
- `04_tb/tb_tiny_barcode_int8_bnn_core_fast.sv`：同样修复输入路径，并增加 timeout。
- `04_tb/tb_full_reference.sv`：同样修复输入路径。
- `04_tb/run_xsim_behavioral_from_root.tcl`：增加 `TB_INPUT_MEM` 支持。
- `05_vivado/run_behavior_sim_5s.tcl`：增加 `TB_INPUT_MEM` 支持。
- `05_vivado/run_behavior_sim_fast.tcl`：增加 `TB_MEM_ROOT` 和 `TB_INPUT_MEM` 支持。
- `05_vivado/run_vivado_full_model.tcl`：增加 `TB_INPUT_MEM` 支持并记录运行配置。
- `run_00_make_input_mem.bat` / `run_00_make_input_mem.sh`：新增一键输入 mem 生成脚本。
