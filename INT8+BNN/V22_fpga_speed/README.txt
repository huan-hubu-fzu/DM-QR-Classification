V22 INT8 PE4 + BNN64 PE4 量化写回流水版
=========================================

定位
----
V22保持V21已通过逐层验证的模型数值、权重、量化参数、INT8 SIMD8xPE4、
BNN SIMD64xPE4、单FSM控制及JTAG接口不变。本版只修复V21实现阶段暴露的
关键时序路径，不改变网络数学运算。

本版解决的问题
--------------
V21实现后的最差路径为 -0.044 ns，关键路径把输出通道选择、DSP乘法、舍入/饱和
进位链以及BRAM写端口放在同一周期，形成3个DSP48和11级CARRY4的长组合路径。

V22在INT8与BNN的requant结果和BRAM写回之间增加一级寄存器：

    累加结果 -> requant乘法/舍入/饱和 -> 量化结果寄存器
             -> BRAM bank选择和写回

每组4个输出增加一个FLUSH周期，确保最后一个输出先写入再推进坐标。该代价远小于
卷积MAC循环，预计只带来很小的延迟增加，却切断了V21的关键组合路径。最终速度与
时序均以你运行完整流程后的报告为准。

运行
----
双击RUN_ALL_SIM_VIVADO_FPGA.bat。流程会先对全部中间层、logits和分类做bit-exact
仿真；只有仿真通过后才进入Vivado综合、实现、烧写和802图实测。

交付约束
--------
1. 本工程只提供一个RUN_ALL_SIM_VIVADO_FPGA.bat，不提供单独上板BAT。
2. 我没有代替你运行Vivado仿真、综合或上板。
3. build仅存放Vivado生成物；results/logs、reports、temporary、fpga分别存放日志、
   报告、临时数据和802图结果。
4. FPGA身份字为0x56323251（V22Q），可阻止误烧旧版本后继续测试。

判断标准
--------
逐层仿真必须PASS；实现WNS必须不小于0；802图FPGA/CPU预测必须0 mismatch，logit
误差必须在既有门限内。如实现仍有极小负裕量，可使用scripts/retry_impl_performance.tcl
在同一V22工程上重跑实现策略，不需要重新综合。
