# INT8 SIMD8乘加

一次接收8个无符号8位激活和8个有符号8位权重，计算`Σ activation[i]×weight[i]`。完整核心的非stem INT8层每周期使用同样的8通道归约方式。

两个64位输入不是一个64位整数，而是8条8位lane打包形成的总线。`[lane*8 +: 8]`从第`lane*8`位开始向高位取8位。输出使用32位有符号数，容纳正负乘加结果。

testbench验证全正权重、最负权重和正负混合三类情况，期望值在testbench中用普通整数逐项计算。

```bat
xvlog --sv int8_simd8_mac.sv tb_int8_simd8_mac.sv
xelab tb_int8_simd8_mac -s int8_mac_sim
xsim int8_mac_sim -runall
```
