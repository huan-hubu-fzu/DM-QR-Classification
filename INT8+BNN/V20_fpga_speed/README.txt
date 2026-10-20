V20 INT8 PE4 + BNN64 PE4，67.5 MHz
====================================

V20保持V19的模型、权重、量化参数、运算顺序和单状态机控制不变。
所有INT8卷积继续采用PE4；s21、s22、s31三层BNN由64-bit x PE2升级为
64-bit x PE4。同一份64-bit输入激活同时连接四套独立权重、XNOR-popcount
和累加器，一次产生四个不同输出通道，仍是单线程控制加四路数据通路并行。

为保证67.5 MHz时序，BNN使用四个独立累加器，不与INT8累加器复用。
本版没有扩展INT8 PE8，因此没有增加INT8权重八端口和复杂BRAM banking压力。

直接运行
--------

RUN_FPGA_802_ONLY.bat
    使用已生成的V20 bit/ltx，在FPGA上运行802张真实测试图片。

RUN_ALL_SIM_VIVADO_FPGA.bat
    运行逐层仿真、Vivado综合实现、位流生成和802张上板测试。

主要文件作用
------------

rtl/tiny_barcode_int8_bnn_core.sv：V20单FSM核心，INT8 PE4 + BNN64 PE4。
rtl/tiny_barcode_mk7325fa_jtag_top.sv：板卡顶层、时钟、JTAG和性能计数接口。
tb/tiny_barcode_v19_golden_core.sv：冻结的V19黄金参考，只用于验证。
tb/tb_compare_v19_v20_layers.sv：V19/V20逐层、logit及分类bit-exact比较。
scripts/verify_sim.bat：一键运行V19/V20 RTL对比。
scripts/build_fpga.tcl：Vivado自动综合、实现、报告和位流生成。
scripts/program_fpga_802.tcl：下载位流并运行802张图片。
runtime/：图片准备、预处理、结果整理和CPU/FPGA比较脚本。
model/：锁定模型、量化参数和FPGA MEM文件。
results/logs/：仿真、Vivado及FPGA日志。
results/reports/：资源、时序和DRC报告。
results/temporary/：每次运行的临时数据。
results/fpga/：每次802张实测的独立时间戳结果目录。
build/bitstream/：V20可直接烧录的bit和ltx文件。

交付前验证
----------

1. V19/V20所有中间层、两个logit和分类逐bit一致。
2. Vivado 2019.2综合、实现和bitstream生成成功。
3. 67.5 MHz路由后WNS=+0.003 ns、WHS=+0.045 ns，0个失败端点。
4. 资源：LUT 21975、BRAM 277、DSP 33。
5. 版本寄存器：0x56323034。

根据V19逐层周期，V20核心延迟预计约86 ms/img；最终以板上周期计数为准。
