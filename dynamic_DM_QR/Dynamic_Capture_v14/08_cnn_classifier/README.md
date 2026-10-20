# 08：INT8+BNN完整分类核心

## 模块用途

`tiny_barcode_int8_bnn_core`接收裁剪并预处理后的128×128输入，依次执行stem、Stage1、Stage2、Stage3和head，输出两个logit及最终DM/QR类别。

## 为什么暂时仍是一个大模块

现有可运行工程把层调度、RAM、INT8卷积、BNN和重定量化集中在一个RTL模块中。V14先保留其位精确参考行为，使用`tiny_barcode_v19_golden_core`逐层对比。学习到本目录时，再把它拆成：RAM接口、INT8 MAC、BNN XNOR-popcount、重定量化、层控制器。这比一开始直接改动完整核心更安全。

上述拆分现在已经放入`teaching_modules`目录，每个子模块均包含RTL、testbench和中文README。它们用于逐项学习和验证；上一级完整核心继续作为位精确集成参考，暂不改动其已验证数据通路。

## 文件

- `tiny_barcode_int8_bnn_core.sv`：被测分类核心。
- `tiny_barcode_v19_golden_core.sv`：旧版位精确参考核心，只用于仿真。
- `tb_compare_v19_v20_layers.sv`：逐层比较testbench。
- `model/fpga_mem`：两边共同使用的权重和测试输入。

## 手动运行

先进入V14根目录并创建结果目录：

```bat
cd /d D:\A-SHIXI\camera\Dynamic_Capture_v14
mkdir results\unit_sim\cnn_classifier
cd results\unit_sim\cnn_classifier
```

然后编译。`TB_MEM_ROOT`必须使用正斜杠：

```bat
xvlog --sv -d "TB_MEM_ROOT=\"D:/A-SHIXI/camera/Dynamic_Capture_v14/08_cnn_classifier/model/fpga_mem/\"" ..\..\..\08_cnn_classifier\tiny_barcode_v19_golden_core.sv ..\..\..\08_cnn_classifier\tiny_barcode_int8_bnn_core.sv ..\..\..\08_cnn_classifier\tb_compare_v19_v20_layers.sv
xelab tb_compare_v19_v20_layers -s cnn_classifier_sim
xsim cnn_classifier_sim -runall
```

该测试远慢于前7个小模块，必须看到`[COMPARE PASS]`才算通过。
