@echo off
setlocal EnableExtensions
cd /d "%~dp0"

call 00_start_new_result_run.bat
if errorlevel 1 exit /b %ERRORLEVEL%

call 00_export_pathA_params_from_pth.bat
if errorlevel 1 exit /b %ERRORLEVEL%

call 01_prepare_inputs_i8.bat
if errorlevel 1 exit /b %ERRORLEVEL%

call 02_build_msvc.bat
if errorlevel 1 exit /b %ERRORLEVEL%

call 03_run_bench.bat
if errorlevel 1 exit /b %ERRORLEVEL%

call 04_run_profile.bat
if errorlevel 1 exit /b %ERRORLEVEL%

call 05_eval_dataset.bat
if errorlevel 1 exit /b %ERRORLEVEL%

echo.
echo All done. Current result folder: %CD%\results\latest
echo Main outputs: %CD%\results\latest\main
echo Logs        : %CD%\results\latest\logs
endlocal
