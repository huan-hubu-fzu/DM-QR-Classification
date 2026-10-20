@echo off
setlocal EnableExtensions
cd /d "%~dp0"

set "RESULT_DIR=results\latest"
set "LOG_DIR=%RESULT_DIR%\logs"
if not exist "%LOG_DIR%" mkdir "%LOG_DIR%"

if not exist "generated\tiny_barcode_native_params.h" (
    echo [build] generated\tiny_barcode_native_params.h not found. Trying to export from Path-A checkpoint first...
    call 00_export_pathA_params_from_pth.bat
    if errorlevel 1 exit /b %ERRORLEVEL%
)

set "LOG=%LOG_DIR%\build_msvc_log.txt"
echo [build] Configuring and building Release x64 with MSVC AVX2 ...
(
    cmake -S . -B build -G "Visual Studio 17 2022" -A x64
    cmake --build build --config Release --parallel
) > "%LOG%" 2>&1
set "EC=%ERRORLEVEL%"
type "%LOG%"
if not "%EC%"=="0" (
    echo [build] FAILED. See %LOG%
    exit /b %EC%
)
echo [build] OK. Log saved to %LOG%
endlocal
