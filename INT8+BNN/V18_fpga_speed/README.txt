V18 targeted INT8 SIMD8 x PE4 + BNN64 x PE2, 67.5 MHz
======================================================

本版改进
--------
V18 保持 V17 的模型、权重、量化参数、运算顺序和单状态机控制不变。
针对 V17 实测中占核心时间 44.31% 的 stage2.0(s20) 与 stage3.0(s30)，
把输出通道并行度由 PE2 扩展为 PE4：同一份 64-bit/8通道 INT8 激活
同时送入4套独立权重、MAC和累加器，每周期完成 8输入通道 x 4输出通道
=32个INT8 MAC。其余INT8层和BNN64-bit层继续使用已验证的PE2结构。

一键运行
--------
首次完整流程：双击 RUN_ALL_SIM_VIVADO_FPGA.bat
已有BIT/LTX复测：双击 RUN_FPGA_802_ONLY.bat

主要文件及作用
--------------
model/                         V15锁定模型、参数和FPGA MEM数据。
rtl/tiny_barcode_int8_bnn_core.sv
                               V18单FSM核心；s20/s30为SIMD8xPE4。
rtl/tiny_barcode_mk7325fa_jtag_top.sv
                               JTAG-AXI封装、版本检查、结果与逐层计数寄存器。
tb/tiny_barcode_v17_golden_core.sv
                               冻结的V17黄金RTL，只参与仿真。
tb/tb_compare_v17_v18_layers.sv
                               V17/V18全中间层、logit及分类逐bit比较。
runtime/pack_int8_simd8.py     重新生成每字8权重的INT8 ROM文件。
runtime/prepare_802.py         准备固定802张真实图片的上板数据。
runtime/summarize_802.py       汇总精度、一致性、总延迟与9层硬件延迟。
scripts/verify_sim.bat         运行V17/V18 bit-exact仿真。
scripts/build_fpga.tcl         构建67.5 MHz工程、BIT/LTX和验收报告。
scripts/program_fpga_802.tcl   编程开发板并采集802张结果及逐层周期。
RUN_ALL_SIM_VIVADO_FPGA.bat    完整仿真、构建、上板、汇总入口。
RUN_FPGA_802_ONLY.bat          使用现有BIT直接进行802张上板测试。

生成文件目录
------------
build/                         Vivado工程、BIT/LTX、BOARD_READY标记。
results/logs/                  仿真、构建、上板日志。
results/reports/               综合/布线资源、时序和DRC报告。
results/temporary/             清单、图片HEX和可再生临时文件。
results/fpga/                  每次独立时间戳的802张实测结果。

已完成验收
----------
1. V17/V18全部中间层、logit和分类逐bit一致：[COMPARE PASS]。
2. 67.5 MHz后布线WNS = +0.005 ns，setup/hold均无违例。
3. 布线后LUT=20999(10.30%)、BRAM=256.5(57.64%)、DSP=33(3.93%)。
4. BIT和LTX已生成；真实802张精度与延迟需点击上板BAT确认。

注意
----
当前时序通过但余量仅+0.005 ns，因此不建议继续提高本版时钟频率。
V17保留在D:\V17_fpga_speed，不会被本版覆盖。V18真实目标是利用PE4
把s20/s30约减半，预计核心延迟约126~130 ms/img，最终以开发板计数器为准。
