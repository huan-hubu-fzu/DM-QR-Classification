V24 INT8 PE4 + STEM/S20/S30 PIX2空间并行版
==========================================

定位
----
V24基于已经完成逐层验证、综合实现和802图上板的V23.2。模型权重、量化参数、
BNN64xPE4、INT8 SIMD8xPE4、单FSM、67.5 MHz和JTAG接口均保持不变。本版只把
PIX2空间并行扩展到当前最慢的stem层，没有扩展输出通道PE数量。

本版优化
--------
stem同一组4个输出通道权重同时计算横向相邻两个输出像素。原输入bank供像素ow，
复制输入bank供像素ow+1，两路使用独立累加器。为避免复制32通道stem输出RAM，
两个像素仍共享原stem单写口：像素0写4拍，像素1再写4拍。

输入复制bank使用延迟一级的独立写通路，并设置KEEP/DONT_TOUCH，沿用V23.2已经
实证可综合的物理bank隔离方式。仿真环境单独加载冻结样本；硬件运行时JTAG输入加载
同时填充两个bank。

设计周期预期
------------
V23.2 stem为524288 cycles（7.767230 ms）。V24每两个输出像素执行9个MAC周期，
并用8拍提交两组量化结果，预期：

  stem: 524288 -> 327680 cycles，7.767 -> 4.855 ms
  core: 43.125674 -> 约40.213 ms/img

最终必须以逐层仿真、Vivado资源/时序报告和上板cycle counter为准。

运行
----
双击RUN_ALL_SIM_VIVADO_FPGA.bat。流程先比较全部中间层、head、logits和分类；
bit-exact失败会立即停止。通过后才综合、实现、生成bitstream、烧写和测试802张图片。

交付约束
--------
1. 只提供一个顶层RUN_ALL_SIM_VIVADO_FPGA.bat，不提供单独上板BAT。
2. 本工程交付前未替用户运行Vivado仿真、综合或上板。
3. build保存Vivado生成物；results/logs、reports、temporary、fpga分别保存日志、
   报告、临时文件和802图结果。
4. FPGA身份字为0x56323453（V24S），防止误用旧bitstream。

通过标准
--------
逐层仿真必须bit-exact；实现WNS必须不小于0；资源必须通过现有门禁；802图FPGA与
CPU prediction mismatch必须为0，logit误差必须保持在原门限内。
