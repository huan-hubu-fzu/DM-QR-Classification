@echo off
setlocal
cd /d "%~dp0"
set "PROJECT_DIR=%CD%"
set "PYTHONPATH=%PROJECT_DIR%;%PROJECT_DIR%\models;%PROJECT_DIR%\FP32;%PROJECT_DIR%\FP32\models;%PROJECT_DIR%\..;%PROJECT_DIR%\..\FP32;%PROJECT_DIR%\..\FP32\models;%PYTHONPATH%"
python tools\check_fp32_model_import.py
pause
