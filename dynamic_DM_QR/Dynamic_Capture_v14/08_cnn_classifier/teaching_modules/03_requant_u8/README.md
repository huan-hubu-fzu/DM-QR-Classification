# UINT8重定量化

模块计算：

```text
scaled = accumulator × multiplier + bias
rounded = 对scaled进行带四舍五入的算术右移SHIFT位
quantized = 把结果限制到0～255
```

它把卷积的宽累加结果转换回下一层可存储的8位激活。小于0输出0，大于255输出255，这叫饱和而不是截断。当前教学模块与完整核心的`requant_u8`公式保持一致。

```bat
xvlog --sv requant_u8.sv tb_requant_u8.sv
xelab tb_requant_u8 -s requant_sim
xsim requant_sim -runall
```
