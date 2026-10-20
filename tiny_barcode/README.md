# tiny_barcode

面向 DM 码 / QR 码二分类的轻量化工程模板。当前版本把公共资源与不同精度/量化阶段解耦：

- `data/`：公共数据集，FP32、INT8、BNN、INT8+BNN 都共用。
- `datasets/`：公共数据读取代码。
- `utils/`：公共指标、训练辅助函数。
- `tools/`：公共工具脚本。
- `FP32/`：FP32 teacher 阶段专属代码、模型、权重、实验日志、测试结果。
- `INT8/`、`BNN/`、`INT8_BNN_FPGA/`：预留给后续量化阶段，建议按 `FP32/` 内部结构复制。

## 推荐目录结构

```text
tiny_barcode/
  data/
    train/DM/
    train/QR/
    val/DM/
    val/QR/
    test/DM/
    test/QR/

  datasets/
  utils/
  tools/

  FP32/
    models/
    tiny_barcode_fp32_teacher/
    checkpoints/fp32_teacher/
    experiments/fp32_teacher/
    results/fp32_teacher/

  INT8/
  BNN/
  INT8_BNN_FPGA/
```

## 数据放置

```text
tiny_barcode/data/
  train/
    DM/*.png
    QR/*.png
  val/
    DM/*.png
    QR/*.png
  test/
    DM/*.png
    QR/*.png
```

## 训练 FP32 teacher

在 `tiny_barcode/` 根目录执行：

```bash
python FP32/tiny_barcode_fp32_teacher/train_fp32_teacher.py       --data-root data       --epochs 80       --batch-size 64       --lr 3e-4       --img-size 128       --in-chans 1       --activation hardtanh
```

默认输出：

```text
FP32/checkpoints/fp32_teacher/<run_name>/best_fp32_teacher.pth
FP32/checkpoints/fp32_teacher/<run_name>/last_fp32_teacher.pth
FP32/experiments/fp32_teacher/<run_name>/history.json
FP32/experiments/fp32_teacher/<run_name>/history.csv
FP32/experiments/fp32_teacher/<run_name>/config.json
```

## 测试 FP32 teacher

```bash
python FP32/tiny_barcode_fp32_teacher/test_fp32_teacher.py       --data-root data       --ckpt FP32/checkpoints/fp32_teacher/<run_name>/best_fp32_teacher.pth       --split test
```

默认输出：

```text
FP32/results/fp32_teacher/<run_name>/test_metrics.json
FP32/results/fp32_teacher/<run_name>/test_predictions.csv
FP32/results/fp32_teacher/<run_name>/test_wrong_samples.csv
```

## 查看参数量

```bash
python tools/count_params.py --stage FP32 --model tiny_barcode_fp32_teacher
```

## 后续扩展建议

后续可以保持同样模式：

```text
tiny_barcode/
  INT8/
    models/
    tiny_barcode_int8_qat/
    checkpoints/
    experiments/
    results/

  BNN/
    models/
    tiny_barcode_bnn/
    checkpoints/
    experiments/
    results/
```

这样公共数据与公共工具不会重复，FP32 / INT8 / BNN 的模型代码、权重、日志和结果也不会混在一起。
