@echo off
setlocal
chcp 65001 >nul 2>nul
cd /d "%~dp0.."
python tools\verify_package.py
pause
