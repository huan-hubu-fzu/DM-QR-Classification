# 09：开发板顶层接口模块

## 模块用途

`tiny_barcode_mk7325fa_jtag_top`是整个硬件的外壳，负责：差分系统时钟、按键复位、LED状态、JTAG/BSCANE2通信、片上输入存储以及分类核心的启动和结果寄存器连接。

## 为什么它不能只靠普通testbench完全验证

顶层包含Xilinx器件原语和JTAG硬件通道。`tb_board_top_compile.sv`只能证明顶层可展开、时钟复位可运行，不能在普通仿真中等价重现电脑上的Hardware Manager。完整证明还需要：

1. 使用`unisim`库完成仿真展开；
2. 综合、实现和时序通过；
3. 生成bitstream；
4. 上板执行真实JTAG寄存器读写。

## 手动冒烟仿真

本目录没有复制整个CNN核心，因此在继续拆解顶层之前，建议先把本测试作为“后期集成练习”。需要将第8目录中的核心一同编译，并带上权重路径：

```bat
cd /d D:\A-SHIXI\camera\Dynamic_Capture_v14
mkdir results\unit_sim\board_top
cd results\unit_sim\board_top
xvlog --sv -L unisims_ver -d "TB_MEM_ROOT=\"D:/A-SHIXI/camera/Dynamic_Capture_v14/08_cnn_classifier/model/fpga_mem/\"" ..\..\..\08_cnn_classifier\tiny_barcode_int8_bnn_core.sv ..\..\..\09_board_top\tiny_barcode_mk7325fa_jtag_top.sv ..\..\..\09_board_top\tb_board_top_compile.sv
xelab -L unisims_ver tb_board_top_compile -s board_top_sim
xsim board_top_sim -runall
```

如果Vivado 2019.2对板级原语仿真模型仍有绑定要求，应转到Vivado工程模式添加同样源文件；这不是功能testbench，最终仍以上板验证为准。
