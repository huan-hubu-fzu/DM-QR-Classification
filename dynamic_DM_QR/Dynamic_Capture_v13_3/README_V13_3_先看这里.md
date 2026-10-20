# Dynamic_Capture_v13_3：完整学习顺序

## 怎么使用这份目录

`teaching_source`是学习用中文注释版，`runtime_source`是Vivado和摄像头实际运行版。两者功能相同，同名文件不用读两遍。下面未特别标明时，都是阅读`teaching_source`中的文件。

**本版的学习主线是FPGA硬件实现。** 第1～6阶段是必须逐句学会的核心；第7阶段电脑端只需理解它如何向硬件送数据和读结果。阅读RTL时不只要认语法，
    还要能说明：当前时钟拍做什么、数据来自哪里并去往哪里、中间状态保存在哪种寄存器/RAM中、综合后会形成什么电路。

主数据流：`capture.py`采集 → `preprocessing.py`预处理 → `transport.py`通过JTAG/AXI写RAM → 顶层RTL驱动QR/DM/纹理定位 → 
    `candidate_selector.sv`选框 → 裁剪后启动CNN → `tiny_barcode_int8_bnn_core.sv`分类 → Python读回、显示和保存。

## 第0阶段：先认识工程

1. `README_V13_3_先看这里.md`：建立学习地图。
2. `runtime_source/README_V12.md`：看工程功能、目录和运行方式。
3. `runtime_source/VALIDATION_V12.md`：分清已完成的功能验证、时序验证和上板验证。
4. `runtime_source/hardware/rtl/locator/README.md`：先看定位子模块如何分工。
5. `runtime_source/camera/models/README.md`：了解电脑端为什么不加载另一个神经网络定位器。

## 第1阶段：从最小RTL开始

6. `hardware/rtl/locator/qr_run_match.sv`：学模块、端口、组合逻辑和QR的1:1:3:1:1判断。
7. `hardware/rtl/locator/candidate_selector.sv`：学有效位、分数、优先级和多路选择。
8. `hardware/rtl/locator/texture_components.sv`：学时序逻辑、寄存器、计数器和连通区域统计。
9. `hardware/tb/tb_texture_components.sv`：第一次完整学“准备激励→驱动DUT→检查输出”。

## 第2阶段：二维图像硬件化

10. `hardware/rtl/locator/matrix_candidate_locator.sv`：看行列坐标、灰度阈值、边缘/纹理证据如何产生候选框。
11. `hardware/tb/tb_matrix_candidate_locator.sv`：看一帧像素流如何喂给单尺度定位器。
12. `hardware/rtl/locator/multiscale_matrix_locator.sv`：学子模块例化与多尺度并行检测。
13. `hardware/tb/tb_multiscale_matrix_locator.sv`：看多尺度输出怎样验证。

## 第3阶段：DM和QR专用定位路径

14. `hardware/rtl/locator/dm_l_finder.sv`：学DM码L形实线边检测。
15. `hardware/tb/tb_dm_l_finder.sv`：学如何用模拟DM画面验证L形证据。
16. `hardware/rtl/locator/qr_finder_locator.sv`：学连续黑白段计数、调用`qr_run_match`和QR证据聚合。
17. `hardware/tb/tb_qr_finder_locator.sv`：完整阅读QR专用路径的激励与断言。

## 第4阶段：INT8+BNN CNN核

18. `hardware/rtl/tiny_barcode_int8_bnn_core.sv`：分七次读：①端口/层参数 ②RAM、ROM和权重数组 ③`popcount64`等函数 ④INT8卷积数据路径 ⑤BNN的XNOR-popcount和并行输出 ⑥重量化与Head ⑦串起各层的主状态机。
19. `hardware/tb/tiny_barcode_v19_golden_core.sv`：理解为什么需要优化前的参考核。
20. `hardware/tb/tb_compare_v19_v20_layers.sv`：学逐层比对中间特征，不只看最终类别。

## 第5阶段：FPGA顶层集成

21. `hardware/rtl/tiny_barcode_mk7325fa_jtag_top.sv`：按差分时钟→MMCM→复位→JTAG AXI→共享RAM→地址译码→像素扫描→定位器例化→候选选择→裁剪→CNN启动→结果回写的顺序分段阅读。
22. `hardware/constraints/mk7325fa_jtag_locked.xdc`：学RTL端口绑定芯片引脚和67.5 MHz时钟约束。

## 第6阶段：验证与Vivado工程流

23. `tests/qr_reference.py`：先用软件表达QR规则，帮助理解RTL数学含义。
24. `tests/test_qr_reference.py`：验证QR参考规则。
25. `tests/test_scan_views.py`：验证多视图数据。
26. `tests/test_timing_policy.py`：验证超时与轮询参数。
27. `tests/check_rtl.py`：检查RTL文件和关键连线。
28. `hardware/scripts/preflight.py`：用几秒的预检查避免几小时后才发现低级错误。
29. `hardware/scripts/verify_sim.bat`：学`xvlog`、`xelab`、`xsim`的仿真流程。
30. `hardware/scripts/build_fpga.tcl`：学添加RTL/XDC、综合、实现、bitstream与报告生成。
31. `hardware/scripts/check_timing.tcl`：学读WNS/TNS并判断是否满足时钟。
32. `hardware/RUN_ALL_SIM_VIVADO_FPGA.bat`：看硬件子工程的一键调度。
33. 根目录`RUN_ALL_SIM_VIVADO_FPGA.bat`：看用户入口如何进入`runtime_source`调用上一个BAT。

## 第7阶段：电脑端，从底层通信向上看

34. `camera/config.py`：认识摄像头、图像、阈值、FPGA地址和超时参数。
35. `camera/fpga/tcl/axi.tcl`：学最底层JTAG-to-AXI寄存器读写。
36. `camera/fpga/tcl/jtag_server.tcl`：看Vivado Tcl如何作为常驻服务访问FPGA。
37. `camera/fpga/mailbox_io.py`：学Python和Tcl的命令/回复协议。
38. `camera/fpga/transport.py`：学图像分块写RAM、启动硬件、轮询`done`和读回结果。
39. `camera/fpga/preprocessing.py`：学裁剪、缩放、灰度化和字节打包。
40. `camera/fpga/scan_views.py`：学远距离/模糊情况的多视图输入。
41. `camera/acquisition/frame_quality.py`：学清晰度、明暗和过曝指标。
42. `camera/acquisition/capture.py`：学OpenCV打开摄像头、取帧和释放设备。
43. `camera/storage/storage.py`：学创建独立结果目录并保存图像/判断数据。
44. `camera/ui/display.py`：学画框、类别、延时和状态；它只显示，不做FPGA计算。
45. `camera/runtime/startup.py`：学连接、下载bitstream和版本检查。
46. `camera/runtime/pipeline_fpga.py`：看主业务如何串联采集、FPGA请求、去重、显示和保存。
47. `camera/main.py`：看Python入口如何启动pipeline。
48. 根目录`RUN_CAMERA.bat`：看Windows双击入口如何运行`camera.main`。

## 第8阶段：辅助与数据文件

49. 6个`__init__.py`：`camera`、`acquisition`、`fpga`、`runtime`、`storage`、`ui`各一个；用于Python包组织，一次看完即可。
50. `requirements.txt`：查看Python第三方依赖。
51. `hardware/model/fpga_mem/summary.json`：查看导出权重的层名、尺寸和格式。
52. `hardware/model/fpga_mem/*.mem`：RTL读取的权重、阈值、偏置、重量化参数和测试数据；不逐数值阅读，只核对位宽、深度和它在CNN核中的消费者。
53. `hardware/model/source_checkpoint/best_bnn_qat.pth`：训练检查点，不是Verilog直接读取的文本权重，无需逐字节阅读。

## 学习规则

不要第一个就读几千行的CNN核或顶层，也不要逐行读`.mem`数值。每看完一个RTL模块，应该能用自己的话回答：上游是谁、输入是什么、保存了什么状态、输出给谁、综合成什么硬件。

## 运行

点击根目录`RUN_ALL_SIM_VIVADO_FPGA.bat`即可进入`runtime_source`运行完整流程。结果保存在`runtime_source/hardware/results`和`runtime_source/camera/results`。
