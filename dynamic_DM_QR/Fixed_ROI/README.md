# Fixed ROI（固定框，V26.4核心）

## 使用
本目录放在 D:\A-SHIXI\camera\Fixed_ROI。
本目录hardware包含完整V25硬件、权重及bitstream，不再依赖其他摄像头版本。
关闭旧程序并等待Vivado退出，双击RUN_CAMERA.bat。
终端先连接、烧写及自检，每5秒报告等待时间；成功才打开摄像头。
点击摄像头窗口，完整条码放入框内，按一次空格测试一次。长按不连发，忙时不排队。
结果一直保留到下次测试。Q/ESC退出。
此次无需综合/802图测试，仍提供RUN_ALL_SIM_VIVADO_FPGA.bat作为可选完整流程。

## 本次修改及原因
V26.2把“有效解码”作为分类前置条件；这会把能看出类型、但无法读出内容的DM挡掉。
新流程：
1. 解码成功：沿用位置裁剪/透视校正，解码类型只记日志，不替代FPGA输出。
2. 解码失败：尝试QR几何定位（不要求解码）；可选局部对比度增强仅用于找位置。
3. 仍定位失败、画面近乎均匀：返回None，含义为没有清晰候选，不证明绝对没有码。
4. 仍定位失败、画面非均匀：整框送FPGA，明确标记presence UNVERIFIED。
   这是用户按键固定框的回退路径，不是已经实现通用DM检测。
5. 多个有效码：MULTIPLE，避免任意挑一个。

DM/QR仍由原V25 FPGA输出。该二分类器没有背景类，因此回退时人像、文字、
桌面纹理也可能被分成DM/QR。UNVERIFIED结果只能视为“假设框中有码的分类”，
不能作为条码存在的证明。要可靠地区分无条码背景，仍需有背景样本验证的检测模型。
不会使用解码器类型覆盖模型，也不通过多数投票掩盖误判。
不对模型输入做锐化/增强，只在定位时使用增强图，裁剪仍来自原图。

## 计时与保存
Python总耗时和起点统一使用perf_counter，修复Windows下毫秒级操作显示total_ms=0。
保留core_ms/load_ms/e2e_ms/detect_ms/preprocess_ms/total_ms。
core_ms是FPGA硬件计数；总耗时包含检测、预处理和通信，不含曝光/驱动缓存及保存图片。
None或MULTIPLE不运行FPGA时，硬件耗时null，界面N/A。
每次按键保存ROI及真实输入PNG，日志保存输入来源、存在确认状态与质量指标。
数据全部留在results/camera/时间戳；照片可能包含人脸，不上传。
startup_seconds.txt记录初始化时长；本次改变启动顺序，不宣称消除Vivado启动时间。

## 验证结果
6项软件测试通过，覆盖空白、清晰QR/DM、非码纹理标注、单次按键、启动失败、None计时。
原V26.2共11次保存的图像已离线回放：2张可解码图正常定位，
9张原None困难DM都走unverified_roi，可送入FPGA。
这只验证前处理不再拦截，尚未实测9张图的FPGA分类准确率。
未运行Vivado仿真、综合、烧写或摄像头。模型权重、RTL未修改。

## 每个文件的作用
|文件|职责|
|---|---|
|RUN_CAMERA.bat|日常单次测试入口|
|RUN_ALL_SIM_VIVADO_FPGA.bat|可选全流程验证后打开新版|
|requirements.txt|依赖列表|
|camera_app/config.py|路径、摄像头、空白阈值及超时|
|camera_app/main.py|采集、窗口与任务调度|
|camera_app/startup.py|终端等待硬件就绪|
|camera_app/keyboard.py|按键边沿、焦点及忙碌限制|
|camera_app/capture.py|摄像头打开|
|camera_app/localization.py|固定ROI定义|
|camera_app/detection.py|解码/几何定位/空白/回退决策|
|camera_app/quality.py|对比度、亮度和清晰度指标|
|camera_app/region.py|透视校正与白边|
|camera_app/preprocessing.py|原V25灰度缩放与量化打包|
|camera_app/pipeline.py|单次推理、耗时和图片记录|
|camera_app/display.py|结果、警示、耗时及实际输入图|
|camera_app/transport.py|Vivado进程、请求与校验|
|camera_app/mailbox_io.py|Windows短暂占用重试|
|transport/axi.tcl|寄存器读写和突发图像传输|
|transport/jtag_server.tcl|烧写、自检及请求服务|
|tests/test_revision.py|软件单元验证|
|tests/replay_detection.py|历史ROI离线检测回放，不运行FPGA|
|results/camera/|用户运行产生的图片、日志与临时数据|
