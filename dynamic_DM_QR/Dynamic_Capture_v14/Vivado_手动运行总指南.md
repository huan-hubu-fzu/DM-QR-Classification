# Vivado 2019.2手动仿真指南

## 1. 打开正确终端

从开始菜单打开 **Vivado 2019.2 Command Prompt**。先输入：

```bat
xvlog -version
```

能显示版本才继续。普通CMD若没有配置Xilinx环境，可能找不到命令。

## 2. 三条核心命令

```text
xvlog：编译SystemVerilog，主要检查语法和模块定义
xelab：展开层次，连接testbench与DUT，生成仿真快照
xsim ：运行快照，让testbench产生输入并检查输出
```

## 3. 第一个模块的完整操作

```bat
cd /d D:\A-SHIXI\camera\Dynamic_Capture_v14
mkdir results\unit_sim\qr_run_match
cd results\unit_sim\qr_run_match

xvlog --sv ..\..\..\01_qr_run_match\qr_run_match.sv ..\..\..\01_qr_run_match\tb_qr_run_match.sv
xelab tb_qr_run_match -s qr_run_match_sim
xsim qr_run_match_sim -runall
```

最后应看到：

```text
[QR RUN MATCH PASS] all hand-calculated cases passed
```

## 4. 看波形

完成`xvlog`和`xelab`后输入：

```bat
xsim qr_run_match_sim -gui
```

在XSim的Tcl Console中输入：

```tcl
add_wave /*
run all
```

## 5. 错误属于哪个阶段

- `xvlog`失败：优先检查分号、括号、声明和SystemVerilog语法。
- `xelab`失败：优先检查顶层名、模块是否漏编译、端口名和参数。
- `xsim`出现`$fatal`：语法和连接通常已成立，但功能结果不符合testbench预期。
- 单元仿真通过但综合失败：可能使用了不可综合语法、资源过量或厂商原语配置错误。

各模块README内列出了针对该模块可直接逐行输入的命令。
