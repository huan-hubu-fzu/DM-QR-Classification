# 06：多尺度矩阵码定位模块

## 主模块与依赖

- 主模块：`multiscale_matrix_locator.sv`
- 依赖：`matrix_candidate_locator.sv`和`texture_components.sv`

## 模块用途

单一8×8网格容易漏掉远距离的小码。该模块同时组织粗尺度和细尺度检测路径，再选择有效候选，以提高小尺寸、低对比度矩阵码的召回率。

## testbench预期

在128×128背景中央构造24×24、仅36灰度级对比的软棋盘码。它故意低于粗路径条件，但细尺度回退应当找到它；候选框必须包含真实区域且不能扩展得过大。

## 手动运行

```bat
cd /d D:\A-SHIXI\camera\Dynamic_Capture_v14
mkdir results\unit_sim\multiscale_matrix_locator
cd results\unit_sim\multiscale_matrix_locator
xvlog --sv ..\..\..\06_multiscale_matrix_locator\texture_components.sv ..\..\..\06_multiscale_matrix_locator\matrix_candidate_locator.sv ..\..\..\06_multiscale_matrix_locator\multiscale_matrix_locator.sv ..\..\..\06_multiscale_matrix_locator\tb_multiscale_matrix_locator.sv
xelab tb_multiscale_matrix_locator -s multiscale_matrix_locator_sim
xsim multiscale_matrix_locator_sim -runall
```
