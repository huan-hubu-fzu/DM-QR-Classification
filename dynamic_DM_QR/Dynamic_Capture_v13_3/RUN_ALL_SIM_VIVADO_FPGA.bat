@echo off
setlocal EnableExtensions
cd /d "%~dp0runtime_source"
call "RUN_ALL_SIM_VIVADO_FPGA.bat"
exit /b %ERRORLEVEL%
