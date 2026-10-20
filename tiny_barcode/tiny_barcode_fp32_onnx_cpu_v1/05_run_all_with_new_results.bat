@echo off
setlocal EnableExtensions
cd /d "%~dp0"
set "PROJECT_DIR=%CD%"
set "RESULTS_DIR=%PROJECT_DIR%\results"
set "RESULT_DIR=%RESULTS_DIR%\latest"
if not exist "%RESULTS_DIR%" mkdir "%RESULTS_DIR%"
if exist "%RESULT_DIR%" (
  for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"') do set "TS=%%i"
  move "%RESULT_DIR%" "%RESULTS_DIR%\latest_%TS%" >nul
  echo Archived previous result: results\latest -^> results\latest_%TS%
)
mkdir "%RESULT_DIR%"
echo New result dir: results\latest
set "PYTHONPATH=%PROJECT_DIR%;%PROJECT_DIR%\models;%PROJECT_DIR%\FP32;%PROJECT_DIR%\FP32\models;%PROJECT_DIR%\..;%PROJECT_DIR%\..\FP32;%PROJECT_DIR%\..\FP32\models;%PYTHONPATH%"

echo [export] Exporting FP32 ONNX...
python tools\export_fp32_to_onnx.py --project-dir "%PROJECT_DIR%" --result-dir "%RESULT_DIR%"
if errorlevel 1 (
  echo [export] FAILED. Check results\latest\export_onnx_log.txt or export_onnx_log_python_*.txt
  exit /b 1
)

echo [single-thread] Running benchmark/eval...
if exist "tools\ort_fp32_single_thread_bench_eval.py" (
  python tools\ort_fp32_single_thread_bench_eval.py --project-dir "%PROJECT_DIR%" --result-dir "%RESULT_DIR%"
  if errorlevel 1 (
    echo [single-thread] FAILED. Check results\latest logs.
    exit /b 1
  )
) else (
  echo [single-thread] SKIPPED: tools\ort_fp32_single_thread_bench_eval.py not found.
  echo Export has completed successfully.
)

echo All done. Current result folder: %RESULT_DIR%
