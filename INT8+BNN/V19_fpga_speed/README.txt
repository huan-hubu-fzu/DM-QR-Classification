V19 all INT8 convolution PE4 + BNN64 x PE2, 67.5 MHz
=====================================================

本版改进
--------
V19保持V18的模型、权重、量化参数、运算顺序和单状态机控制不变。
在V18的s20/s30 SIMD8xPE4基础上，把Stem、s10和s11也扩展为4个
输出通道并行。非Stem INT8层每周期完成8输入通道x4输出通道=32个
INT8 MAC；Stem因只有单输入通道，采用1输入x4输出。BNN保持64-bitxPE2。

直接运行
--------
首次完整验证：双击 RUN_ALL_SIM_VIVADO_FPGA.bat
已有BIT上板：双击 RUN_FPGA_802_ONLY.bat

主要文件及作用
--------------
model/                         锁定模型、量化参数和FPGA MEM文件。
rtl/tiny_barcode_int8_bnn_core.sv
                               V19单FSM、全INT8卷积PE4推理核心。
rtl/tiny_barcode_mk7325fa_jtag_top.sv
                               JTAG-AXI封装、版本校验与逐层周期寄存器。
tb/tiny_barcode_v18_golden_core.sv
                               冻结的V18黄金RTL，仅用于仿真。
tb/tb_compare_v18_v19_layers.sv
                               V18/V19逐层、logit及分类bit-exact比较。
runtime/pack_int8_simd8.py     生成SIMD8权重ROM数据。
runtime/prepare_802.py         准备固定802张真实测试图片。
runtime/summarize_802.py       汇总精度、一致性、总延迟及逐层延迟。
scripts/verify_sim.bat         一键运行V18/V19 RTL对比。
scripts/build_fpga.tcl         构建67.5 MHz工程、报告及BIT/LTX。
scripts/program_fpga_802.tcl   编程开发板并执行802张实测。
RUN_ALL_SIM_VIVADO_FPGA.bat    仿真、构建、上板和汇总完整入口。
RUN_FPGA_802_ONLY.bat          复用现有BIT直接上板测试。

输出目录
--------
build/                         Vivado工程、BIT/LTX和BOARD_READY。
results/logs/                  仿真、构建和上板日志。
results/reports/               综合/布线资源、时序和DRC报告。
results/temporary/             可再生成的清单、HEX及仿真临时文件。
results/fpga/                  每次独立时间戳的802张实测结果。

已完成验收
----------
1. V18/V19所有中间层、logit和分类逐bit一致：[COMPARE PASS]。
2. 67.5 MHz布线后WNS=+0.107 ns、WHS=+0.039 ns，无时序违例。
3. LUT=21262(10.43%)、BRAM=277(62.25%)、DSP=33(3.93%)。
4. BIT/LTX已生成；真实精度和延迟以开发板802张结果为准。

预计效果
--------
根据V18逐层硬件周期，Stem、s10、s11预计分别接近减半。V19核心延迟
预计约99~102 ms/img。JTAG仍是调试接口，不应作为产品数据通路。
V18保留在D:\V18_fpga_speed，不会被本版覆盖。
