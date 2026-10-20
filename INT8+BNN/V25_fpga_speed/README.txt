===================================

定位
----
V25基于已通过逐层仿真、综合实现和802图上板的V24。模型、权重、量化参数、
INT8 SIMD8xPE4、BNN64xPE4、stem/S20/S30 PIX2、单FSM、67.5 MHz和JTAG接口
全部保持不变。本版不增加并行度，只改善V24仅+0.008 ns的实现时序裕量。

V25在每个PE4卷积组的ST_CONV_INIT阶段预取并寄存：

  PE0..PE3 requant multiplier（4 x 32-bit）
  PE0..PE3 requant bias       （4 x 64-bit）

完整3x3xC归约以及两个空间像素期间，这8个参数保持稳定。像素0和像素1写回时直接使用
对应PE寄存参数，从关键路径中移除oc/layer解码和参数存储选择。

性能与资源预期
--------------
没有新增FSM状态或MAC/STORE周期，因此核心周期预期与V24相同：

  40.212963 ms/img @ 67.5 MHz

只增加384 bit参数寄存器及少量控制逻辑。目标是将WNS从V24的+0.008 ns提高到更适合
工程使用的正裕量；最终数值取决于Vivado布局布线结果。

运行
----
双击RUN_ALL_SIM_VIVADO_FPGA.bat。流程先比较全部中间层、head、logits和分类；只有
bit-exact通过后，才执行综合、实现、生成bitstream、烧写和802图实测。