# 卷积层循环控制器

软件可以写六层`for`循环；RTL不能指望CPU替它执行这些循环，因此用寄存器`oh、ow、oc、ky、kx、cg`保存当前循环位置，每个时钟推进一次。

计数含义：输出行、输出列、输出通道、卷积核行、卷积核列、输入通道组。最内层`cg`到末尾后清零并让`kx+1`，逐级产生类似软件嵌套循环的进位。

`start`启动，`busy`表示正在枚举，`issue_valid`表示当前索引可发给RAM和运算单元，`done`在全部组合完成时脉冲一个周期。testbench使用小参数，预期发出`2×3×4×3×3×2=432`项。

```bat
xvlog --sv layer_loop_controller.sv tb_layer_loop_controller.sv
xelab tb_layer_loop_controller -s controller_sim
xsim controller_sim -runall
```
