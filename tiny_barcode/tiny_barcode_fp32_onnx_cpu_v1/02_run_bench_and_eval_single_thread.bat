@echo off
setlocal
cd /d "%~dp0"
REM Strict single-thread ONNX Runtime CPU benchmark + dataset eval.
REM No command-level redirection is used, so Python can safely tee logs by itself.
python tools\ort_fp32_single_thread_bench_eval.py
if errorlevel 1 (
  echo [single-thread bench/eval] FAILED. Check results\latest\fp32_onnx_single_thread_log.txt
  exit /b 1
)
endlocal
