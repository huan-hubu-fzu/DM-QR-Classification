@echo off
setlocal
cd /d "%~dp0"
set "PYTHON=python"
if exist "D:\anaconda\envs\shixi\python.exe" set "PYTHON=D:\anaconda\envs\shixi\python.exe"
"%PYTHON%" -c "import cv2,numpy,PIL,zxingcpp" >nul 2>&1
if errorlevel 1 (
  echo Install dependencies: python -m pip install -r requirements.txt
  pause
  exit /b 1
)
"%PYTHON%" camera_app\main.py
pause
