# 01：QR五段比例判断模块

## 模块用途

`qr_run_match`接收一条扫描线上连续五段黑白条纹的长度，判断它们是否近似QR定位符的`1:1:3:1:1`比例。它只提供“局部条纹证据”，不能单独证明整幅图中一定存在QR码。

## 输入与输出

- `r0~r4`：五段连续条纹长度，每个9位，可表示0～511。
- `total`：五段总长度。最大为`5×511=2555`，12位足够。
- `match`：1表示通过总长度、非零和比例容差检查；0表示未通过。

## 预期效果

- `4,4,12,4,4`：总长28，匹配。
- `8,8,24,8,8`：总长56，匹配。
- `4,4,4,4,4`：中间段不够宽，不匹配。
- 任意一段为0：不是完整五段，不匹配。

## 实现方法

这是纯组合逻辑，没有时钟和内部历史状态。先把5个9位数零扩展成12位后相加，再使用整数交叉相乘检查比例，避免硬件除法器。容差用于覆盖摄像头缩放、倾斜和模糊。

## testbench如何验证

`tb_qr_run_match.sv`使用6组可以手算的数据。每次赋值后等待1ns，比较`total`和`match`；任一结果错误就执行`$fatal`。

## 手动运行

```bat
cd /d D:\A-SHIXI\camera\Dynamic_Capture_v14
mkdir results\unit_sim\qr_run_match
cd results\unit_sim\qr_run_match
xvlog --sv ..\..\..\01_qr_run_match\qr_run_match.sv ..\..\..\01_qr_run_match\tb_qr_run_match.sv
xelab tb_qr_run_match -s qr_run_match_sim
xsim qr_run_match_sim -runall
```
