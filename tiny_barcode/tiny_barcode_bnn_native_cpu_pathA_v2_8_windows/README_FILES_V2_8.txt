tiny_barcode_bnn_native_cpu_pathA_v2_8_windows 文件说明

一、主流程脚本
- 00_start_new_result_run.bat
  创建 results\latest，并把上一次 latest 自动归档，避免每轮结果混淆。
- 00_export_pathA_params_from_pth.bat
  从 model\best_bnn_qat.pth 导出 generated\tiny_barcode_native_params.h。
- 01_prepare_inputs_i8.bat
  把 data\test 下图片转换成 inputs_i8_test 的 int8 bin 输入。
- 02_build_msvc.bat
  使用 MSVC Release x64 AVX2 编译 exe。
- 03_run_bench.bat
  单图重复测速，默认 V2.8：stem_vecq30 + stage1 baseline + stage2 old_w16 + stage3 baseline/vector-mask。
- 04_run_profile.bat
  分层测速，默认 V2.8。重点看 stem_conv、stage1.0、stage1.1、stage2.0、stage3.0 和 TOTAL。
- 05_eval_dataset.bat
  测试集 eval，并输出 native_eval_predictions.csv。现阶段主要用于确认速度路径没有运行异常。
- 06_run_all_with_new_results.bat
  一键执行导出、预处理、编译、bench、profile、eval。

二、V2.8 专项测速脚本
- 14_compare_stem_v28_optional.bat
  在 V2.8 默认 stage1/stage2/stage3 配置下，对比 stem_vecq30、stem_v1/simple、stem_split。
- 16_stability_profile_v28_5runs.bat
  连续 5 次运行 V2.8 默认 profile，用来观察真实稳定性。
- 17_compare_stage3_v28_optional.bat
  单次对比 stage3 baseline/vector-mask 与 split-inner。V2.8 默认是 baseline。
- 18_compare_stage3_v28_5runs_optional.bat
  交替 5 轮对比 stage3 baseline 和 split-inner，用来判断 split-inner 是否真的稳定赢。
- 19_compare_stage1_fixed_v28_optional.bat
  单次对比 stage1 baseline、split-only、split-xreuse 三种 fixed-shape kernel。
- 20_compare_stage1_fixed_v28_5runs_optional.bat
  交替 5 轮对比 stage1 baseline 和 baseline。这个脚本最适合判断 stage1 新路径是否值得保留。

三、核心代码
- csrc\tiny_barcode_native.cpp
  native C++ 推理核心。V2.8 的主要改动：
  1) stage3.0 默认恢复为 baseline/vector-mask；
  2) 新增 stage1.0/stage1.1 fixed-shape split-only 与 split-xreuse 实验 kernel；
  3) 默认保留上一版 measured-stable stage1 baseline，stage1 新 kernel 放在 optional 对比脚本里。
- csrc\tiny_barcode_native.h
  native API 与 profile 结构体定义。
- csrc\bench_native.cpp
  单图重复测速入口。
- csrc\profile_native.cpp
  分层测速入口。
- csrc\eval_bin_dataset.cpp
  测试集测速/eval 入口。

四、数据、模型、生成文件
- model\best_bnn_qat.pth
  当前 Path-A checkpoint。
- generated\tiny_barcode_native_params.h
  导出的 C++ 参数头。重新导出会覆盖它。
- data\test
  放测试图片。
- inputs_i8_test
  由 01_prepare_inputs_i8.bat 生成的 int8 bin。
- results\latest
  每次运行的主输出、日志和 optional 对比结果。

五、重要环境变量
- TB_STEM_KERNEL=vecq30 / v1 / split
- TB_CONVBITS_KERNEL=w16 / oc8 / oc4
- TB_STAGE2_CONVBITS_KERNEL=old_w16 / xreuse
- TB_STAGE3_CONVBITS_KERNEL=baseline / split_inner
- TB_STAGE1_FIXED_KERNEL=split_xreuse / baseline

V2.8 仍然是单线程 CPU native C++ 路径，没有引入 SE、attention、动态分支、多线程、batch 偷速度或 im2col 大缓存展开。

六、补丁文件
- patches\V2_8_FROM_V2_7.patch.txt
  从 V2.7 到 V2.8 的源码/脚本差异，排除了 model、build、results、inputs_i8_test 等运行产物。
