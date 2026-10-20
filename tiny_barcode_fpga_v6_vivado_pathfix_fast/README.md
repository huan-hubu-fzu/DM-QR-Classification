# tiny_barcode FPGA INT8+BNN Path-A 完整模型工程 fix v4

这版工程以你上传的完整代码为准。fix v4 只修 FPGA 仿真/部署工程流，不修改模型结构。

本版重点：

- 去掉 testbench 和工具脚本里的固定 `D:/...` 工程路径；
- Vivado TCL 自动按当前文件夹定位 `02_mem`；
- `tools/make_input_mem_128x128.py` 的输入量化公式与正式导出脚本保持一致；
- 默认 FPGA part 改为你的 `xc7k325tffg900-2`；
- 新增独立脚本生成 `02_mem/input_128x128_int8.mem`。

源文件来自：

- `tiny_barcode_bnn_native_cpu_pathA_v2_8_windows/model/best_bnn_qat.pth`
- `tiny_barcode_bnn_native_cpu_pathA_v2_8_windows/csrc/tiny_barcode_native.cpp`
- `tiny_barcode_bnn_native_cpu_pathA_v2_8_windows/generated/tiny_barcode_native_params.h`

对应的完整模型路径为：

```text
input 128x128 qint8 CHW
stem      INT8 conv 3x3 s2 p1 -> u8 64x64x32
stage1.0  INT8 conv 3x3 s2 p1 -> u8 32x32x32
stage1.1  INT8 conv 3x3 s1 p1 -> u8 32x32x32
stage2.0  INT8 conv 3x3 s1 p1 -> accumulator threshold -> W1A1 bits 32x32x64
stage2.1  W1A1 XNOR-popcount -> threshold -> W1A1 bits 32x32x64
stage2.2  W1A1 XNOR-popcount -> fixed-point BN/requant -> u8 32x32x64
stage3.0  INT8 conv 3x3 s2 p1 -> accumulator threshold -> W1A1 bits 16x16x128
stage3.1  W1A1 XNOR-popcount -> fixed-point BN/requant -> u8 16x16x128
head       stage2 GAP + stage3 GAP + stage3 2x2 AVG -> int8 BN -> int8 FC -> q20 logits
```

这不是单层 demo；`03_rtl/tiny_barcode_int8_bnn_core.sv` 里包含从输入到最终二分类输出的完整推理链路。RTL 默认用 `02_mem/input_sample_i8.mem` 做自检输入，同时也提供 `input_we/input_addr/input_wdata` 端口，部署时可以在 `start` 前把一张新的 128x128 qint8 图写入内部输入 RAM。

## 运行顺序

### 1. 先在 PyCharm 终端导出模型参数 mem 文件

Windows：

```bat
run_01_export_mem.bat
```

Linux/macOS：

```bash
./run_01_export_mem.sh
```

或直接运行：

```bash
python 01_export_fpga_mem/export_int8_bnn_pathA_mem.py
```

输出目录：

```text
02_mem/
```

核心输出包括：

- INT8 conv 权重：`*_w_ohwi_i8.mem`、`stem_w_i8.mem`
- INT8 fixed-point requant 参数：`*_rq_mul_i32.mem`、`*_rq_bias_i64.mem`
- INT8->BNN bridge 阈值：`stage2_0_acc_threshold_i32.mem`、`stage3_0_acc_threshold_i32.mem`
- BNN 权重：`stage2_1_w_bits_u64.mem`、`stage2_2_w_bits_u64.mem`、`stage3_1_w_bits_u64.mem`
- BNN fixed-point requant 参数：`stage2_2_rq_*`、`stage3_1_rq_*`
- head 参数：`head_norm_*`、`head_fc_*`、`head_sum_mul_q30_i64.mem`
- 仿真输入：`input_sample_i8.mem`
- 导出摘要：`summary.json`

### 2. 生成 Vivado testbench 输入图 mem 文件

Windows：

```bat
run_00_make_input_mem.bat
```

Linux/macOS：

```bash
./run_00_make_input_mem.sh
```

默认会把 `01_test_images/test_qr.png` 转成 `02_mem/input_128x128_int8.mem`。

如果你要换成自己的测试图：

```bash
python tools/make_input_mem_128x128.py --image 你的图片路径 --out 02_mem/input_128x128_int8.mem
```

### 3. 再到 Vivado 里做 simulation / synthesis / implementation reports

Windows：

```bat
run_02_vivado_full_model.bat
```

Linux/macOS：

```bash
./run_02_vivado_full_model.sh
```

或直接运行：

```bash
vivado -mode batch -source 05_vivado/run_vivado_full_model.tcl
```

默认 FPGA part 是：

```text
xc7k325tffg900-2
```

如果你的板卡不是这个型号，运行前改环境变量即可：

Windows CMD 示例：

```bat
set TB_FPGA_PART=你的FPGA型号
run_02_vivado_full_model.bat
```

Linux/macOS 示例：

```bash
TB_FPGA_PART=你的FPGA型号 ./run_02_vivado_full_model.sh
```

如果只想先综合和看 report，不想跑很长的行为仿真：

Windows CMD：

```bat
set TB_SKIP_SIM=1
run_02_vivado_full_model.bat
```

Linux/macOS：

```bash
TB_SKIP_SIM=1 ./run_02_vivado_full_model.sh
```

如果要指定另一张已经生成好的输入 mem：

Windows CMD：

```bat
set TB_INPUT_MEM=%cd%\02_mem\input_128x128_int8.mem
run_02_vivado_full_model.bat
```

Linux/macOS：

```bash
TB_INPUT_MEM=/your_project/02_mem/input_128x128_int8.mem ./run_02_vivado_full_model.sh
```

## 40 MHz XDC

XDC 文件在：

```text
05_vivado/constraints/tiny_barcode_40mhz.xdc
```

里面已经写好：

```tcl
create_clock -name clk -period 25.000 [get_ports clk]
```

也就是 40.000 MHz。

## Vivado report 输出位置

```text
06_results/timing/timing_summary_synth.rpt
06_results/utilization/utilization_synth.rpt
06_results/power/power_synth.rpt
06_results/timing/timing_summary_routed.rpt
06_results/utilization/utilization_routed.rpt
06_results/utilization/clock_utilization_routed.rpt
06_results/power/power_routed.rpt
06_results/logs/drc_routed.rpt
```

## 重要说明

这版 RTL 是完整模型的顺序参考实现，优先目标是：

1. 完整覆盖你的 INT8+BNN Path-A 模型；
2. 用 FPGA 友好的 INT8 MAC、XNOR、popcount、threshold、fixed-point requant；
3. 能在 Vivado 里跑 simulation、synthesis、report timing summary、report utilization；
4. 不引入 SE、attention、动态分支等不利于 FPGA 部署的结构。

它不是最终高吞吐优化版。当前 core 约为 6062 万周期/图，40 MHz 下理论约 1.52 s/img。这个速度不代表最终 FPGA 可达到的速度，只是第一版完整模型 RTL 验证基线。后续要提速，建议沿着 FINN/BNN 常用的数据流方向，把 INT8 conv 做 MAC lanes 展开，把 W1A1 层做 PE/SIMD 展开，保持同一套 `.mem` 参数格式不变。

## 文件夹说明

```text
00_source_model/
  best_bnn_qat.pth              # 你的 INT8+BNN Path-A checkpoint
  sample_DM_000000.jpg          # 用于生成默认 input_sample_i8.mem 的示例图

00_reference_cpu/
  tiny_barcode_native.cpp       # 你的 CPU native C++ 参考实现
  tiny_barcode_native.h
  tiny_barcode_native_params.h

01_export_fpga_mem/
  export_int8_bnn_pathA_mem.py  # 从 pth 导出 FPGA .mem 参数

02_mem/
  *.mem                         # FPGA ROM/BRAM 初始化文件
  summary.json                  # 导出参数摘要

03_rtl/
  tiny_barcode_int8_bnn_core.sv # 完整模型 RTL core

04_tb/
  tb_tiny_barcode_int8_bnn_core.sv
  tb_tiny_barcode_int8_bnn_core_fast.sv
  run_xsim_behavioral_from_root.tcl

05_vivado/
  run_behavior_sim_5s.tcl
  run_behavior_sim_fast.tcl
  run_vivado_full_model.tcl
  constraints/tiny_barcode_40mhz.xdc

06_results/
  simulation/ synthesis/ timing/ utilization/ power/ logs/
```
