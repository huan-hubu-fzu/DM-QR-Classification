# BNN 64位XNOR-popcount

输入64个二值激活和64个二值权重。XNOR后，相同位为1；popcount统计相同位数量`p`；二值点积为`2p-64`，范围是-64到+64。

它把原来64次逐通道乘加变成一次64位逻辑运算和一棵计数加法网络，是BNN的主要并行来源。

testbench检查全部相同、全部不同和一半相同三类边界。

```bat
xvlog --sv bnn_xnor_popcount64.sv tb_bnn_xnor_popcount64.sv
xelab tb_bnn_xnor_popcount64 -s bnn_sim
xsim bnn_sim -runall
```
