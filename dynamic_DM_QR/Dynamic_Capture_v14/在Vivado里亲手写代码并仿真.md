# 在Vivado 2019.2里亲手重写一个模块并验证

本教程的目标不是把现成文件直接加入工程，而是让你在Vivado里亲手建立`int8_simd8_mac`及其testbench，完成第一次完整开发闭环。

## 一、建立专门的练习工程

1. 打开Vivado 2019.2。
2. 点击`Create Project`。
3. Project name填写`v14_manual_practice`。
4. 选择一个短路径，例如`D:/A-SHIXI/vivado_practice/v14_manual_practice`。
5. 选择`RTL Project`。
6. 勾选`Do not specify sources at this time`，这样先建立空工程。
7. 器件选择`xc7k325tffg900-2`。
8. 点击`Finish`。

练习工程只是Vivado管理文件，不要建立在V14模块源码目录内部，以免生成大量临时文件。

## 二、亲手创建硬件模块

1. 左侧`Flow Navigator`点击`Add Sources`。
2. 选择`Add or create design sources`。
3. 点击`Create File`，文件类型选`SystemVerilog`。
4. 文件名填`int8_simd8_mac`。
5. 点击`Finish`。
6. 如果弹出端口定义窗口，可以先点击`OK`，然后在编辑器中删除模板，亲手输入代码。

`Design Sources`中的代码代表未来可以综合成FPGA硬件的设计。你应当照着V14中的参考实现逐句输入，而不是复制粘贴；每写完一个端口或循环，先解释它对应什么硬件。

## 三、亲手创建testbench

1. 再次点击`Add Sources`。
2. 这次选择`Add or create simulation sources`。
3. 创建SystemVerilog文件`tb_int8_simd8_mac.sv`。
4. 输入对应testbench代码。

testbench只负责仿真，不会烧进FPGA。它负责产生输入、计算或写出预期值，并用`$fatal`检查结果。

在Sources窗口中应看到：

```text
Design Sources
└─ int8_simd8_mac

Simulation Sources
└─ tb_int8_simd8_mac
   └─ int8_simd8_mac
```

这表示testbench是仿真顶层，它里面例化了DUT。

## 四、设置仿真顶层

在`Simulation Sources`中右键`tb_int8_simd8_mac`，选择`Set as Top`。顶部应显示仿真顶层是`tb_int8_simd8_mac`，不能误设为硬件模块本身，因为硬件模块不会主动产生测试输入。

## 五、先检查语法

保存全部文件。编辑器红色波浪线可能提示语法问题，也可以在Tcl Console中输入：

```tcl
update_compile_order -fileset sources_1
update_compile_order -fileset sim_1
```

常见错误包括：漏分号、`begin/end`数量不一致、端口名不一致、变量没有声明、把ASCII单引号写成中文引号。

## 六、运行行为仿真

左侧依次点击：

```text
Run Simulation
└─ Run Behavioral Simulation
```

Vivado会完成与命令行`xvlog→xelab→xsim`对应的步骤。仿真窗口打开后，观察底部Tcl Console。

正确时应看到：

```text
[INT8 SIMD8 MAC PASS]
```

如果看到`FATAL`，查看它报告的testbench文件和行号。`got`是RTL实际输出，`expected`是测试预期，二者不同才是真正的功能错误。

## 七、看波形

在仿真界面左侧Scopes选择`tb_int8_simd8_mac`，Objects窗口选择：

```text
act_u8x8
weight_i8x8
partial_sum
```

右键选择`Add to Wave Window`。点击工具栏`Restart`，再点击`Run All`。总线默认显示十六进制；右键信号选择`Radix→Signed Decimal`，更容易观察有符号结果。

如果想看8条lane，可以在testbench里临时添加8位观察信号，或者在波形窗口展开总线切片。不要把`64'h...`直接当成一个整数理解，它是8个8位数的打包容器。

## 八、故意制造一次错误

把RTL中的加法临时改成减法，例如把：

```systemverilog
partial_sum = partial_sum + ...;
```

改成：

```systemverilog
partial_sum = partial_sum - ...;
```

重新运行Behavioral Simulation，确认testbench出现`FATAL`。随后恢复加法并再次得到PASS。这个步骤证明testbench真的有能力发现错误。

## 九、检查是否能综合

行为仿真通过后，点击`Run Synthesis`。综合完成选择`Open Synthesized Design`，查看：

- `Schematic`：循环被展开为8条乘法与加法网络；
- `Utilization`：乘法可能映射到DSP，也可能因规模和策略使用LUT；
- `Messages`：确认没有锁存器、位宽截断等重要警告。

testbench不会参与综合，因为它位于`Simulation Sources`。

## 十、接下来如何练习其他模块

每个模块重复相同流程：

```text
先读README并手算测试
→ 创建Design Source并亲手写RTL
→ 创建Simulation Source并亲手写testbench
→ Set as Top
→ Behavioral Simulation
→ 看PASS或FATAL
→ 看波形
→ 故意改错验证测试有效
→ Run Synthesis观察硬件结构
```

推荐依次练习SIMD8 MAC、BNN、重定量化、RAM、阈值打包、控制器。RAM和控制器带时钟，学习时要特别观察数据在哪个时钟沿更新，以及非阻塞赋值为什么在本周期末统一生效。
