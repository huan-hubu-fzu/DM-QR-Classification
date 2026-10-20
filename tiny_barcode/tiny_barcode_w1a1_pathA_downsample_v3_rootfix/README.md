# tiny_barcode W1A1 Path-A Downsample v3 rootfix

这个版本解决两个问题：

1. **干净目录**：所有 W1A1 Path-A 相关文件都在本文件夹内部，不再把 `.bat/.sh/README/patch` 散落到 tinybarcode 根目录。
2. **路径稳健**：训练、测试脚本会自动定位项目根目录，并优先从本文件夹的上一级寻找 `data/`、`FP32/`、`BNN/`，所以你不需要在命令行里手动指定 checkpoint/data 路径。

推荐放置方式：

```text
tinybarcode/
├── data/
├── FP32/
├── BNN/
├── INT8/
└── tiny_barcode_w1a1_pathA_downsample_v3_rootfix/
    ├── W1A1/
    ├── scripts/linux/
    ├── run_pathA_v4_train.sh
    ├── run_pathA_v4_test.sh
    └── check_pathA_strides.sh
```

## 重新训练 Path-A

```bash
cd tiny_barcode_w1a1_pathA_downsample_v3_rootfix
CUDA_VISIBLE_DEVICES=1 ./run_pathA_v4_train.sh
```

脚本默认会按以下顺序找初始化权重：

```text
1. 本文件夹/W1A1/checkpoints/w1a1_mid_only/w1a1_mid_only_v3_refine/best_bnn_qat.pth
2. 上一级/BNN/checkpoints/bnn_w1a2/bnn_w1a2/best_bnn_qat.pth
3. 上一级/FP32/checkpoints/fp32_teacher/fp32_teacher/best_fp32_teacher.pth
```

如果你只删了本文件夹里的 W1A1 checkpoints，只要上一级的 BNN/FP32 checkpoints 还在，就可以直接重新训练。

## 测试 Path-A

```bash
cd tiny_barcode_w1a1_pathA_downsample_v3_rootfix
CUDA_VISIBLE_DEVICES=1 ./run_pathA_v4_test.sh
```

测试日志里必须看到：

```text
Path-A downsample: True
stage1.0.conv_bn.conv: (2, 2)
stage2.0.conv_bn.conv: (1, 1)
```

如果看到 `Path-A downsample: False`，说明跑到旧脚本或文件没有覆盖成功。

## 文件说明

```text
W1A1/tiny_barcode_w1a1/train_w1a1.py
    通用 W1A1 QAT 训练主程序；已修正默认路径。

W1A1/tiny_barcode_w1a1/train_w1a1_mid_only_v4_pathA_downsample.py
    Path-A 第一阶段训练入口；默认写死所有关键参数。

W1A1/tiny_barcode_w1a1/test_w1a1.py
    通用测试主程序；默认测试 Path-A checkpoint，并会从 checkpoint 自动恢复 stage1_early_downsample。

W1A1/tiny_barcode_w1a1/test_w1a1_mid_only_v4_pathA_downsample.py
    Path-A 测试入口；无需命令行指定 checkpoint。

W1A1/models/tiny_barcode_w1a1.py
    W1A1 模型工厂；已兼容 downsample_policy，避免 Path-A checkpoint 被原始结构测试。

scripts/linux/*.sh
    Linux 下推荐使用的启动脚本。

run_pathA_v4_train.sh / run_pathA_v4_test.sh / check_pathA_strides.sh
    放在本文件夹根部的快捷入口。
```
