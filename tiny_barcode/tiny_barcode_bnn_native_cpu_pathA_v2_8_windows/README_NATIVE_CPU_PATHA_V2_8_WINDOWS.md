# tiny_barcode BNN native CPU Path-A V2.8 Windows

V2.8 是 CPU 单线程速度专项版，基于 V2.7 修改。

默认配置采用更稳的路径：

```bat
set "TB_STEM_KERNEL=vecq30"
set "TB_CONVBITS_KERNEL=w16"
set "TB_STAGE2_CONVBITS_KERNEL=old_w16"
set "TB_STAGE3_CONVBITS_KERNEL=baseline"
set "TB_STAGE1_FIXED_KERNEL=baseline"
```

默认 kernel variant 应类似：

```text
AVX2 pathA_v2_8_stem_vecq30_stage1_v27_stage2_old_w16_stage3_base_singlethread
```

## V2.8 改动

1. **stage3.0 默认恢复 baseline/vector-mask**  
   你的 V2.7 repeated A/B 结果显示 `stage3_splitinner` 没有稳定赢 `stage3_base`，所以 V2.8 把 stage3 默认恢复为更稳的 baseline/vector-mask。`split_inner` 仍保留为 optional。

2. **新增 stage1.0 / stage1.1 实验 kernel，但不强行设为默认**  
   V2.8 新增两个可选 stage1 fixed-shape kernel：

```bat
set "TB_STAGE1_FIXED_KERNEL=split"
set "TB_STAGE1_FIXED_KERNEL=split_xreuse"
```

   它们只改 CPU 实现，不改模型数学：
   - 对固定形状 stage1.0 `64x64 -> 32x32 stride2 pad1` 和 stage1.1 `32x32 -> 32x32 stride1 pad1` 分离 padding border 与 interior；
   - `split` 版本保留原来的 per-OC W16 dot；
   - `split_xreuse` 版本额外尝试把一个输入向量的 u8->u16 展开复用到 OC8。

   我没有把它们直接设为默认，是因为这类 stage1 微优化对 CPU、编译器和寄存器分配比较敏感，必须以你 Windows/MSVC repeated A/B 为准。

3. **保留上一版 stage1 fixed baseline**  
   默认：

```bat
set "TB_STAGE1_FIXED_KERNEL=baseline"
```

   这样 V2.8 的主流程是“稳态默认版”，不会因为实验 stage1 kernel 引入速度波动。

## 为什么仍然满足 FPGA 友好

V2.8 没有引入 SE、attention、动态分支、多线程、batch 偷速度、im2col 大缓存展开、浮点替代或模型结构变化。

stage1 的可选实验只是 CPU 上的循环组织和 SIMD 复用方式，算子仍然是：

```text
uint8 activation * int8 weight -> int32 accumulation -> fixed-point requant -> uint8 output
```

stage3 的默认路径仍然是：

```text
INT8 3x3 MAC -> int32 accumulator -> threshold compare -> bit pack
```

这些都对应 FPGA 上直接的 MAC、比较器和 bit-pack 逻辑。

## 推荐运行

```bat
cd /d D:\tiny_barcode\tiny_barcode_bnn_native_cpu_pathA_v2_8_windows
06_run_all_with_new_results.bat
16_stability_profile_v28_5runs.bat
17_compare_stage3_v28_optional.bat
18_compare_stage3_v28_5runs_optional.bat
19_compare_stage1_fixed_v28_optional.bat
20_compare_stage1_fixed_v28_5runs_optional.bat
```

最关键看：

```text
stage1.0 INT8 conv
stage1.1 INT8 conv
stage3.0 conv->bits
TOTAL
bench Average
eval Average
```

## 输出目录

主流程输出：

```text
results\latest\main\native_bench.txt
results\latest\main\native_profile.txt
results\latest\main\native_eval.txt
results\latest\main\native_eval_predictions.csv
```

V2.8 optional 对比输出：

```text
results\latest\optional_compare\stability_v28_default
results\latest\optional_compare\stage3_v28
results\latest\optional_compare\stage3_v28_5runs
results\latest\optional_compare\stage1_fixed_v28
results\latest\optional_compare\stage1_fixed_v28_5runs
results\latest\optional_compare\stem_v28
```

## 判断建议

- 如果 `18_compare_stage3_v28_5runs_optional.bat` 继续显示 `stage3_base` 平均快于 `split_inner`，就保留 V2.8 默认。
- 如果 `20_compare_stage1_fixed_v28_5runs_optional.bat` 里 `split` 或 `split_xreuse` 明确、稳定赢 `baseline`，下一版再把胜出的 stage1 kernel 升为默认。
- 如果 stage1 两个实验路径都不稳定赢，就继续保持 `TB_STAGE1_FIXED_KERNEL=baseline`。
