@echo off
setlocal EnableExtensions
cd /d "%~dp0"
call "%~dp0hardware\RUN_ALL_SIM_VIVADO_FPGA.bat"
if errorlevel 1 exit /b %ERRORLEVEL%
call "%~dp0RUN_CAMERA.bat"
exit /b %ERRORLEVEL%
