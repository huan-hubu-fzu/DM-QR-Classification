@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
if not exist results\latest python tools\start_new_result_run.py
python tools\eval_onnx_dataset.py
endlocal
