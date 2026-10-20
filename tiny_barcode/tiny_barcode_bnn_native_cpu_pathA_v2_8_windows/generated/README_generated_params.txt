这里用于保存自动导出的 C++ 参数头文件：

    generated\tiny_barcode_native_params.h

不要手动复制旧测速包里的同名文件。旧 header 对应旧 stride 结构，会导致速度和精度结果都不可信。
请运行：

    00_export_pathA_params_from_pth.bat

或直接运行：

    06_run_all_with_new_results.bat
