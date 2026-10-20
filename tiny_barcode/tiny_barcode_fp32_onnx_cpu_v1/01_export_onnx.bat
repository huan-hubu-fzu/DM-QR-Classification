@echo off
setlocal
cd /d "%~dp0"
set "PROJECT_DIR=%CD%"
set "RESULT_DIR=%PROJECT_DIR%\results\latest"
if not exist "%RESULT_DIR%" mkdir "%RESULT_DIR%"
set "PYTHONPATH=%PROJECT_DIR%;%PROJECT_DIR%\models;%PROJECT_DIR%\FP32;%PROJECT_DIR%\FP32\models;%PROJECT_DIR%\..;%PROJECT_DIR%\..\FP32;%PROJECT_DIR%\..\FP32\models;%PYTHONPATH%"
echo [export] Exporting FP32 ONNX...
python tools\export_fp32_to_onnx.py --project-dir "%PROJECT_DIR%" --result-dir "%RESULT_DIR%"
if errorlevel 1 (
  echo [export] FAILED. Check %RESULT_DIR%\export_onnx_log.txt or export_onnx_log_python_*.txt
  exit /b 1
)
echo [export] OK.
