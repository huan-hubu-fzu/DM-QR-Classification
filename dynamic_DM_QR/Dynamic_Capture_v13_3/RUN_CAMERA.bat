@echo off
setlocal EnableExtensions
cd /d "%~dp0runtime_source"
call "RUN_CAMERA.bat"
exit /b %ERRORLEVEL%
