# 02：纹理连通区域模块

## 模块用途

`texture_components`在`W×H`二值网格中寻找相互连接的1，统计每个连通区域的格子数量、外接矩形和密度，然后输出最合适的候选区域。默认`W=16、H=16、CELL=8`，对应128×128图像的16×16粗网格。

## 关键输入

- `clk`：时钟，每个上升沿推进一步状态机。
- `rst_n`：低有效复位。
- `start`：高一个周期，命令模块开始处理当前`mask`。
- `mask[255:0]`：16×16二值网格。`mask[y*16+x]=1`表示第`(x,y)`格属于高频纹理候选。

## 输出

- `done`：本次搜索完成脉冲。
- `valid`：找到了满足条件的区域。
- `x0,y0,x1,y1`：转换成像素后的候选框。
- `score`：候选区域的工程评分。

## 参数含义

- `MIN_COUNT=6`：连通区域至少6格，太小视为噪点。
- `MIN_DENSITY_PERCENT=55`：连通区域中的1至少占外接矩形面积55%，防止稀疏散点组成巨大框。
- `PAD_CELLS=1`：输出框四周额外扩展一格，保留二维码静区。

## 实现方法

状态机依次执行`IDLE→SEED→POP→NEIGHBOUR→EVALUATE→FINISH`。`seen`记录已访问格子，队列保存待检查格子。它不是一次完成全部搜索，而是多个时钟周期逐步执行。

## testbench预期

testbench构造中央4×4连通块，并在四角放置孤立噪点。中央区域原像素范围为48～79，向外扩展一格后预期为40～87；全1和全0掩码均不得被错误接受。

## 手动运行

```bat
cd /d D:\A-SHIXI\camera\Dynamic_Capture_v14
mkdir results\unit_sim\texture_components
cd results\unit_sim\texture_components
xvlog --sv ..\..\..\02_texture_components\texture_components.sv ..\..\..\02_texture_components\tb_texture_components.sv
xelab tb_texture_components -s texture_components_sim
xsim texture_components_sim -runall
```
