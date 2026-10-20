# 05：通用矩阵码纹理定位模块

## 主模块与依赖

- 主模块：`matrix_candidate_locator.sv`
- 依赖：`texture_components.sv`

## 模块用途

它不依赖QR三个定位符或DM的L边，而是寻找局部规则、频繁的黑白变化，因此是QR和DM都可以使用的通用候选路径。

## 实现方法

输入128×128灰度流后，模块按8×8像素单元统计局部变化，把满足条件的单元写入16×16 `mask`。帧结束后启动`texture_components`，将相邻纹理格合并成候选框。

## testbench预期

中央64×64区域使用4像素周期的棋盘纹理，预期输出包含静区扩展后的`24,24..103,103`；均匀灰色背景必须拒绝。

## 手动运行

```bat
cd /d D:\A-SHIXI\camera\Dynamic_Capture_v14
mkdir results\unit_sim\matrix_candidate_locator
cd results\unit_sim\matrix_candidate_locator
xvlog --sv ..\..\..\05_matrix_candidate_locator\texture_components.sv ..\..\..\05_matrix_candidate_locator\matrix_candidate_locator.sv ..\..\..\05_matrix_candidate_locator\tb_matrix_candidate_locator.sv
xelab tb_matrix_candidate_locator -s matrix_candidate_locator_sim
xsim matrix_candidate_locator_sim -runall
```
