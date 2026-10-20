# 03：Data Matrix L形边界定位模块

## 模块用途

`dm_l_finder`从128×128灰度像素流中寻找Data Matrix典型的两条相邻实线边，即L形定位边界，并结合另外两侧的跳变特征产生候选框。

## 输入

- `frame_start/frame_end`：一帧开始和结束。
- `pixel_valid`：当前`pixel_x/pixel_y/gray`有效。
- `pixel_x,pixel_y`：当前像素坐标。
- `gray`：8位灰度，0黑、255白。

## 输出

- `candidate_valid`：找到DM候选框。
- `scan_done`：一帧扫描及判断完成。
- `x0,y0,x1,y1`：候选框。
- `score`：L边和交替边证据分数。

## 实现方法

模块在像素流经过时累计各行、各列的暗像素和跳变情况。帧结束后寻找最符合“一条竖直实线+一条水平实线”的组合，并检查对边是否存在黑白交替。它输出的是定位候选，不负责DM/QR最终分类。

## testbench预期

testbench程序生成一个位于`32..95`范围的合成DM图案，预期`candidate_valid=1`；复位后再发送纯白背景，预期`candidate_valid=0`。

## 手动运行

```bat
cd /d D:\A-SHIXI\camera\Dynamic_Capture_v14
mkdir results\unit_sim\dm_l_finder
cd results\unit_sim\dm_l_finder
xvlog --sv ..\..\..\03_dm_l_finder\dm_l_finder.sv ..\..\..\03_dm_l_finder\tb_dm_l_finder.sv
xelab tb_dm_l_finder -s dm_l_finder_sim
xsim dm_l_finder_sim -runall
```
