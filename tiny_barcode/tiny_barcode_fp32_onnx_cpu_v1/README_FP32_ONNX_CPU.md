# tiny_barcode FP32 ONNX CPU benchmark v1

这个文件夹用于把 `best_fp32_teacher.pth` 导出为 FP32 ONNX，并用 ONNX Runtime CPUExecutionProvider 做真实 CPU 推理测速、profile 和测试集评估。

## 一、目录说明

```text
tiny_barcode_fp32_onnx_cpu_v1/
├─ checkpoints/
│  └─ best_fp32_teacher.pth              # FP32 teacher checkpoint
├─ model/
│  └─ tiny_barcode_fp32_teacher.py       # FP32 模型结构定义
├─ tools/
│  ├─ common.py                          # 公共函数：加载模型、预处理、结果目录、metrics
│  ├─ start_new_result_run.py            # 创建 results/latest，并归档旧 latest
│  ├─ export_fp32_to_onnx.py             # PyTorch .pth -> ONNX
│  ├─ bench_onnx_cpu.py                  # ONNX Runtime CPU 随机输入测速
│  ├─ profile_onnx_cpu.py                # ONNX Runtime CPU profile
│  └─ eval_onnx_dataset.py               # ONNX Runtime CPU 测试集评估
├─ onnx_models/
│  └─ tiny_barcode_fp32_teacher.onnx      # 运行 01_export_onnx.bat 后生成
├─ results/
│  └─ latest/                            # 当前轮结果；旧 latest 会自动加时间戳归档
├─ data/test/DM/                         # 可把测试集 DM 图片放这里
├─ data/test/QR/                         # 可把测试集 QR 图片放这里
├─ 00_start_new_result_run.bat
├─ 01_export_onnx.bat
├─ 02_run_bench.bat
├─ 03_run_profile.bat
├─ 04_eval_dataset.bat
├─ 05_run_all_with_new_results.bat
└─ requirements_onnx_cpu.txt
```

## 二、安装依赖

进入这个文件夹后运行：

```bat
pip install -r requirements_onnx_cpu.txt
```

如果你的 PyTorch 已经装好了，也可以只补装：

```bat
pip install onnx onnxruntime
```

## 三、数据集放置方式

推荐放在本工程下：

```text
data/test/DM/*.png
data/test/QR/*.png
```

脚本也会自动尝试寻找：

```text
../data/test/DM
../data/test/QR
../tiny_barcode_bnn_native_cpu_v1/data/test/DM
../tiny_barcode_bnn_native_cpu_v1/data/test/QR
```

## 四、最简单运行方式

```bat
cd /d D:\tiny_barcode\tiny_barcode_fp32_onnx_cpu_v1
05_run_all_with_new_results.bat
```

它会依次执行：

```text
1. 创建 results/latest，旧 latest 自动归档为 latest_YYYYMMDD_HHMMSS
2. 导出 onnx_models/tiny_barcode_fp32_teacher.onnx
3. 使用 ONNX Runtime CPU 做随机输入 benchmark
4. 使用 ONNX Runtime CPU 做 profile
5. 使用 ONNX Runtime CPU 跑测试集 accuracy 和真实推理速度
```

## 五、单独运行

```bat
01_export_onnx.bat
02_run_bench.bat
03_run_profile.bat
04_eval_dataset.bat
```

## 六、主要结果文件

```text
results/latest/export_onnx_log.txt
results/latest/onnx_export_meta.json
results/latest/onnx_bench.txt
results/latest/onnx_bench.json
results/latest/onnx_profile.txt
results/latest/onnx_profile_events.json
results/latest/onnx_profile_nodes.csv
results/latest/onnx_eval.txt
results/latest/onnx_eval_metrics.json
results/latest/onnx_eval_predictions.csv
results/latest/onnx_eval_wrong_samples.csv
```

另外，ONNX Runtime 会保存 CPU 图优化后的模型：

```text
results/latest/tiny_barcode_fp32_teacher_ort_optimized_*.onnx
```

原始 ONNX 适合给别人用 Netron 看结构；ORT optimized ONNX 适合看 CPU Runtime 实际优化后的图。

## 七、公平测速说明

`bench_onnx_cpu.py` 默认同时跑两种模式：

```text
single_thread：ORT_ENABLE_ALL + CPUExecutionProvider + 单线程
ort_default  ：ORT_ENABLE_ALL + CPUExecutionProvider + ORT 默认线程策略
```

这样可以同时得到“更公平单线程”和“更接近工业默认部署”的两个速度结果。

`eval_onnx_dataset.py` 会先把图片全部 decode/resize/normalize 到内存，然后计时 ONNX Runtime 推理，所以输出里会分别报告：

```text
Preprocess time：图片预处理耗时
Infer time     ：纯 ONNX Runtime 模型推理耗时
```

这和 native C++ 版本先准备 `inputs_i8_test` 再计时推理的方式更接近。
