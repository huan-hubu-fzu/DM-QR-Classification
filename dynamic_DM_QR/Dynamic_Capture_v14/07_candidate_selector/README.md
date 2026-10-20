# 07：多路径候选框仲裁模块

## 模块用途

`candidate_selector`接收三条定位路径的候选：通用纹理、DM边界、QR定位符。它检查框是否合法，统一不同评分尺度，扣除离画面中心过远的软惩罚，最后选择排名最高的一个。

## 输出证据编码

- `selected_evidence=0`：无候选。
- `1`：通用纹理路径。
- `2`：DM边界路径。
- `3`：QR定位符路径。

这里的证据编码不是最终分类结果；最终DM/QR类别仍由CNN判断。

## 实现方法

这是纯组合模块。`*_valid`先经过坐标范围和面积检查，再计算中心、曼哈顿距离、统一证据分和最终rank。所有输出在`always_comb`开头先给默认值，防止综合出锁存器。

## testbench预期

分别验证：无输入、仅纹理、仅DM边界、仅QR、强QR战胜弱纹理，以及越界QR框必须被拒绝。

## 手动运行

```bat
cd /d D:\A-SHIXI\camera\Dynamic_Capture_v14
mkdir results\unit_sim\candidate_selector
cd results\unit_sim\candidate_selector
xvlog --sv ..\..\..\07_candidate_selector\candidate_selector.sv ..\..\..\07_candidate_selector\tb_candidate_selector.sv
xelab tb_candidate_selector -s candidate_selector_sim
xsim candidate_selector_sim -runall
```
