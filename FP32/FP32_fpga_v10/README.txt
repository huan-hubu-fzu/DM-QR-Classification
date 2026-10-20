Tiny Barcode FP32 FPGA V10（无 DDR、单控制线程、直接池化分类头）
================================================

直接双击：RUN_ALL_SIM_VIVADO_FPGA.bat

脚本依次执行：
1. 从锁定的 best_fp32_teacher.pth 导出并折叠 Conv+BN、Head BN；
2. 生成一个真实图像的 PyTorch golden；
3. 执行 Vivado HLS C 仿真、综合并导出 FP32 CNN IP；
4. 执行 Vivado 综合、实现、时序检查并生成 bit/ltx；
5. 生成 802 张原始 uint8 灰度图输入；
6. JTAG 上板运行 802 张图，与既有 FP32 ONNX CPU 结果比较。

固定条件：
- FPGA：MK7325FA / XC7K325T-2FFG900I，part=xc7k325tffg900-2
- 时钟：67.5 MHz
- 输入：1×128×128，uint8 经 JTAG 传输，FPGA 内按 x/127.5-1 归一化
- 模型：width=32，Hardtanh(0,1)，multiscale_gap_spatial2，335970 参数
- 算法：完整 FP32，不定点化、不 INT8 化、不改变分类模型
- 架构：一个控制线程、FP32 PE1、三行循环缓存、HWC 单特征存储
- 存储：权重和中间特征全部位于片上，不使用 DDR

重要说明：
- 第一遍 HLS/Vivado 构建可能耗时较长，日志持续写入 results/logs。
- HLS C 仿真允许 2e-3 的绝对 logit 误差；802 上板比较也使用该容差。
- results/temporary 是每次重新生成的临时输入目录。
- results/fpga/<时间戳> 是每次上板的独立正式结果目录。
- build 是 HLS/Vivado 生成文件目录，可由脚本重新生成。
- 工程不包含 RUN_FPGA_802_ONLY.bat，按约定只保留完整流程入口。
- 我没有代替你运行 Vivado/HLS 仿真、综合或上板；最终资源和时序以你的运行结果为准。

如流程停止：
- HLS 问题：results/logs/vivado_hls.log
- Vivado 构建：results/logs/vivado_build.log
- FPGA 上板：results/logs/vivado_fpga_802.log
- 综合/时序/资源报告：results/reports
V10保留V9已经跑通的资源映射、32-bit无冒险feature_mem和445块真实BRAM门禁。V9证明每层前9项签名正确，但最终分类头异常；V10删除gap2[64]和feat[704]中间LUT-RAM，池化得到每个FP32特征后立即按原704维顺序累加到两个独立Head累加器，权重、bias和每个输出内部的浮点加法顺序不变。Head探针改为HLS核心内部最终logit0，顶层在ap_done后一拍锁存ap_none结果端口，同时覆盖池化/Head中间RAM与接口同拍锁存两类剩余风险。
V10上板日志已证明核心内部logit0为0x402B124A（2.672991），与HLS完全相同。PC端原Tcl错误地使用大端整数格式I配合本机小端浮点格式f，导致字节反转为0x4A122B40（2394832）。现已改为大端IEEE754格式R。完整BAT检测到现有FP10 bit/ltx后会跳过HLS和Vivado重建，直接重新上板测试。
