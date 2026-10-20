V23.1 INT8 PE4 + S20/S30 PIX2 RAM兼容修正版
===========================================

定位
----
V23.1保持V22已经上板通过的模型、权重、量化参数、单FSM、INT8 SIMD8xPE4、
BNN SIMD64xPE4、67.5 MHz和JTAG接口不变。本版只对当前最大的两个瓶颈层
s20和s30增加双像素空间数据通路，不扩展成PE8；并修复V23在Vivado 2019.2中的
Unsupported RAM template综合错误。

本版改进
--------
V22对每组4个输出通道依次计算一个空间像素。V23.1让同一组卷积权重同时服务横向
相邻两个输出像素：

    同一组PE4权重 ──> 像素ow的SIMD8 MAC
                  └─> 像素ow+1的SIMD8 MAC

s11和s22激活各保留两个内容完全一致的BRAM read bank，从而提供两个同步读取端口。
两个像素分别使用独立累加器和bit-pack寄存器，最终仍通过原来的单写口分两拍写回。
因此模型运算顺序和每个输出的数学表达式不变，控制仍只有一个FSM。

RAM模板修复
-----------
V23把原bank和复制bank的写入放在同一个always_ff中，仿真正确但Vivado 2019.2
无法推断该模板。V23.1将s11和s22的原bank、复制bank分别放入独立always_ff，
每个块只描述一块同步RAM。地址、数据、写使能和读延迟均未改变。

理论周期
--------
按照V22实测周期精确推算：

  s20: 704512 -> 360448 cycles，10.437 -> 5.340 ms
  s30: 647168 -> 327680 cycles， 9.588 -> 4.855 ms
  全核心预计约52.956 -> 43.126 ms/img

以上只是由状态机周期数得到的设计预期；最终必须以逐层仿真、Vivado时序和上板周期
计数器为准。激活bank复制预计增加约23个BRAM Tile，DSP/LUT也会增加，但仍在脚本的
资源门禁范围内。

运行
----
双击RUN_ALL_SIM_VIVADO_FPGA.bat。流程首先运行所有中间层、head、logits和分类的
bit-exact比较；失败会立即停止，不进入耗时的Vivado综合。通过后依次综合、实现、
生成bitstream、烧写并运行802张真实图片。

交付约束
--------
1. 只提供一个顶层入口RUN_ALL_SIM_VIVADO_FPGA.bat，不提供单独上板BAT。
2. 本工程交付前未替用户运行Vivado仿真、综合或上板。
3. build存放Vivado生成物；results/logs、reports、temporary、fpga分别存放日志、
   报告、临时文件和802图结果。
4. FPGA身份字为0x56323346（V23F），可阻止误烧旧版本继续测试。

通过标准
--------
逐层仿真必须bit-exact；实现WNS必须不小于0；802图FPGA/CPU prediction mismatch
必须为0，logit误差必须保持在原有门限内。
