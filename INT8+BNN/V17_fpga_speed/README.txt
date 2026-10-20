V17 INT8 SIMD8 x PE2 + BNN 64-bit x PE2, 67.5 MHz
====================================================

本版做了什么
------------
V17 保持 V16 的模型、权重、量化参数、数学运算与单状态机控制不变。
非 Stem 的 INT8 卷积由每周期 4 个输入通道 x 2 个输出通道扩展为
每周期 8 个输入通道 x 2 个输出通道；BNN 仍为 64-bit XNOR-popcount
x 双输出。新增 9 个逐层硬件周期计数器，便于下一版依据真实瓶颈优化。

一键运行
--------
1. 首次完整验证：双击 RUN_ALL_SIM_VIVADO_FPGA.bat
   依次执行逐层仿真、Vivado 构建、上板 802 张图片和结果汇总。
2. 已有 BIT/LTX 时复测：双击 RUN_FPGA_802_ONLY.bat
   跳过仿真和构建，直接编程并完成 802 张实测。

主要文件及作用
--------------
model/                         锁定的模型、参数和 FPGA MEM 数据。
model/fpga_mem/*i8x8.mem       V17 每字 8 个 INT8 权重的 SIMD8 ROM 文件。
rtl/tiny_barcode_int8_bnn_core.sv
                               V17 单 FSM、SIMD8 x PE2 推理核心和逐层计数器。
rtl/tiny_barcode_mk7325fa_jtag_top.sv
                               JTAG-AXI 上板封装、控制/结果/逐层计数寄存器。
tb/tiny_barcode_v16_golden_core.sv
                               冻结的 V16 仿真黄金参考，不参与综合。
tb/tb_compare_v16_v17_layers.sv
                               V16/V17 所有中间层、logit、分类逐 bit 比较。
runtime/pack_int8_simd8.py     从原始 INT8 MEM 重新生成 SIMD8 权重文件。
runtime/prepare_802.py         准备固定的 802 张真实图片上板数据。
runtime/summarize_802.py       汇总精度、一致性、总延迟和逐层延迟。
scripts/verify_sim.bat         一键运行 V16/V17 bit-exact RTL 仿真。
scripts/build_fpga.tcl         生成 67.5 MHz 工程、报告、BIT/LTX。
scripts/program_fpga_802.tcl   编程开发板并采集 802 张结果及逐层周期。
RUN_ALL_SIM_VIVADO_FPGA.bat    完整流程入口，参数均已内置。
RUN_FPGA_802_ONLY.bat          只做上板复测的快捷入口。

生成文件目录
------------
build/                         Vivado 工程、bitstream 和 BOARD_READY 标记。
results/logs/                  仿真、构建和上板运行日志。
results/reports/               时序、资源、DRC 报告。
results/temporary/             清单、图片 HEX、仿真等可再生临时文件。
results/fpga/                  每次独立时间戳目录及最新 802 汇总。

验收标准
--------
1. V16/V17 仿真必须显示 [COMPARE PASS]。
2. 67.5 MHz 布线后 WNS >= 0 ns，且无 setup/hold violation。
3. LUT <= 25000、BRAM <= 280、DSP <= 64。
4. FPGA 与 CPU 预测 mismatch 必须为 0/802。
5. 所有样本 logit 误差必须在既定容差内。

V17 的 RTL 正确性已由逐层 bit-exact 仿真证明；实际延迟、精度与逐层周期
以真实开发板结果为准。V16 保留在 D:\V16_fpga_speed，不会被本版覆盖。
