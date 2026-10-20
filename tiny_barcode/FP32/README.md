# FP32

FP32 teacher 阶段专属目录。

```text
FP32/
  models/                         # FP32 模型定义
  tiny_barcode_fp32_teacher/       # FP32 训练 / 评估脚本
  checkpoints/fp32_teacher/        # FP32 权重文件
  experiments/fp32_teacher/        # FP32 训练日志、配置、history
  results/fp32_teacher/            # FP32 测试结果、错误样本列表
```

后续 INT8、BNN、INT8_BNN_FPGA 建议复制这个内部结构，避免不同阶段的权重和日志混在一起。
