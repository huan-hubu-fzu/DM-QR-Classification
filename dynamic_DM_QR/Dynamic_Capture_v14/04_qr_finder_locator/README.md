# 04：QR三定位符定位模块

## 主模块与依赖

- 主模块：`qr_finder_locator.sv`
- 依赖：`qr_run_match.sv`，判断单条扫描线是否符合1:1:3:1:1。
- testbench还连接`candidate_selector.sv`，用于证明QR候选确实能进入统一候选输出。

## 模块用途

在灰度像素流中寻找多个QR定位符证据，并用三个定位符的空间关系产生QR候选框。只找到单个方块不足以判定QR，因此测试中特别检查“三个定位符”和“只有一个定位符”的区别。

## 输入输出

输入与DM模块相同，均为带坐标的128×128灰度像素流。输出为`candidate_valid`、`scan_done`、候选框和分数。

## testbench预期

覆盖：正常三定位符、空白、只有一个定位符、旋转视图、普通条纹负例、低对比度三定位符。有效QR还必须经`candidate_selector`输出`selected_evidence=3`。

## 手动运行

```bat
cd /d D:\A-SHIXI\camera\Dynamic_Capture_v14
mkdir results\unit_sim\qr_finder_locator
cd results\unit_sim\qr_finder_locator
xvlog --sv ..\..\..\04_qr_finder_locator\qr_run_match.sv ..\..\..\04_qr_finder_locator\qr_finder_locator.sv ..\..\..\04_qr_finder_locator\candidate_selector.sv ..\..\..\04_qr_finder_locator\tb_qr_finder_locator.sv
xelab tb_qr_finder_locator -s qr_finder_locator_sim
xsim qr_finder_locator_sim -runall
```
