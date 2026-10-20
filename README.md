# DM / QR 二分类模型与 FPGA 实现

本仓库用于保存 Data Matrix（DM）码与 QR 码二分类项目的核心源码，覆盖模型训练、FP32 推理、INT8/BNN 量化以及多版 FPGA 实现。

仓库仅保留能够维护和重建工程的主要文件。数据集、模型权重、Vivado/Vitis HLS 构建目录、仿真中间文件和运行结果未纳入 Git，请根据具体子项目说明自行准备。

## 项目结构

```text
DM-QR-/
├─ tiny_barcode/                              # 模型训练、测试、量化与 CPU 推理代码
├─ FP32/                                      # FP32 FPGA 实现及不同优化版本
├─ INT8+BNN/                                  # INT8+BNN FPGA 实现及版本演进
├─ tiny_barcode_fpga_v6_vivado_pathfix_fast/  # 精简的 V6 FPGA 仿真/部署工程
├─ .gitignore                                 # 构建产物、数据、权重与缓存排除规则
└─ README.md
```

### `tiny_barcode/`

模型侧代码，包含：

- FP32 teacher 的训练与测试；
- INT8 QAT；
- BNN/W1A1 训练与测试；
- FP32 ONNX CPU 推理；
- Native C++ 推理及参数导出工具。

该目录的详细说明见 [`tiny_barcode/README.md`](tiny_barcode/README.md)。

### `FP32/`

FP32 FPGA 版本归档，目前包含 `FP32_fpga_v10`、`v13`、`v14` 和 `v18`。各版本保留核心内容，例如：

- HLS C/C++ 源码；
- RTL 顶层；
- Vivado/HLS TCL 脚本；
- XDC 约束；
- Python 数据准备和运行脚本。

自动生成的 `build/`、`.Xil/`、Vivado runs、bitstream 和中间检查点不在仓库中。

### `INT8+BNN/`

INT8 与 BNN 混合精度 FPGA 版本归档，包含从 `V13.7` 到 `V25` 的多轮结构与并行化尝试。各版本用于记录模型参数导出、RTL、仿真验证、FPGA 构建及板端运行流程。

不同版本不应被默认视为同等有效或等价；需要结合各目录中的脚本、注释和验证结果判断。

### `tiny_barcode_fpga_v6_vivado_pathfix_fast/`

相对独立的 INT8+BNN Path-A 完整模型 FPGA 工程，重点修复工程路径、MEM 定位和 Vivado 仿真/部署流程。该版本目标器件配置为 `xc7k325tffg900-2`，详细运行方法见：

- [`README.md`](tiny_barcode_fpga_v6_vivado_pathfix_fast/README.md)
- [`README_RUN.md`](tiny_barcode_fpga_v6_vivado_pathfix_fast/README_RUN.md)
- [`README_VERSION.md`](tiny_barcode_fpga_v6_vivado_pathfix_fast/README_VERSION.md)

## 软件环境

模型侧基础依赖记录在 [`tiny_barcode/requirements.txt`](tiny_barcode/requirements.txt)：

```text
torch>=2.0.0
torchvision>=0.15.0
numpy>=1.23.0
pillow>=9.0.0
tqdm>=4.64.0
```

安装示例：

```bash
cd tiny_barcode
python -m pip install -r requirements.txt
```

FPGA流程还需要与目标版本兼容的 Vivado/Vitis HLS。仓库中的部分脚本明确面向 Vivado 2019.2；运行其他版本前应检查TCL命令和IP兼容性。

## 数据集目录

数据集未上传。训练代码预期的基本结构为：

```text
tiny_barcode/data/
├─ train/
│  ├─ DM/
│  └─ QR/
├─ val/
│  ├─ DM/
│  └─ QR/
└─ test/
   ├─ DM/
   └─ QR/
```

## FP32 teacher 示例

在 `tiny_barcode/` 下运行：

```bash
python FP32/tiny_barcode_fp32_teacher/train_fp32_teacher.py \
  --data-root data \
  --epochs 80 \
  --batch-size 64 \
  --lr 3e-4 \
  --img-size 128 \
  --in-chans 1 \
  --activation hardtanh
```

测试命令：

```bash
python FP32/tiny_barcode_fp32_teacher/test_fp32_teacher.py \
  --data-root data \
  --ckpt FP32/checkpoints/fp32_teacher/<run_name>/best_fp32_teacher.pth \
  --split test
```

以上参数来自现有项目说明，不代表已经证明的最优设置。

## V6 FPGA 工程基本流程

进入：

```text
tiny_barcode_fpga_v6_vivado_pathfix_fast/
```

Windows 下的主要步骤：

```bat
run_01_export_mem.bat
run_00_make_input_mem.bat
run_02_fast_behavior_sim.bat
run_03_vivado_deploy_after_sim.bat
```

其中模型参数导出依赖未纳入 Git 的checkpoint；重新运行前必须先补齐对应权重和测试输入。

## 未纳入仓库的内容

为控制仓库体积并避免提交可重新生成的文件，以下内容默认忽略：

- 数据集与批量测试图片；
- PyTorch、ONNX等模型权重；
- `.Xil/`、`build/`、Vivado runs 和仿真工程；
- bitstream、DCP、波形和中间编译文件；
- 日志、结果目录、缓存及虚拟环境；
- ZIP压缩包和临时文件。

如果某项生成结果具有不可替代的实验价值，应整理成精简报告后单独提交，不建议直接取消全部忽略规则。

## 版本管理建议

- `main`仅保留已经确认可用的稳定源码；
- 新优化在独立的 `experiment/<name>` 分支中进行；
- 验证失败的方案保留分支和实验记录，不合并到 `main`；
- 每次提交说明应包含修改目标，不要只写“更新代码”；
- 性能、准确率、资源与时序结论应同时注明硬件、数据集、工具版本和对应提交。

## 当前限制

- 本仓库没有包含训练数据和模型权重，不能仅凭克隆仓库完整复现实验。
- 多个FPGA目录属于历史演进版本，部分脚本可能依赖本机工具路径或特定器件。
- 仓库根目录目前没有统一的一键构建脚本，应按具体子项目README执行。

