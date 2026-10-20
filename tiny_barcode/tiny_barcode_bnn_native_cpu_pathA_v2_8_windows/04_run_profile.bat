@echo off
setlocal EnableExtensions
cd /d "%~dp0"

set "RESULT_DIR=results\latest\main"
if not exist "%RESULT_DIR%" mkdir "%RESULT_DIR%"

set "OMP_NUM_THREADS=1"
set "OPENBLAS_NUM_THREADS=1"
set "MKL_NUM_THREADS=1"
set "NUMEXPR_NUM_THREADS=1"
set "TB_STEM_KERNEL=vecq30"
set "TB_CONVBITS_KERNEL=w16"
set "TB_STAGE2_CONVBITS_KERNEL=old_w16"
set "TB_STAGE3_CONVBITS_KERNEL=baseline"
set "TB_STAGE1_FIXED_KERNEL=baseline"

set "EXE=build\Release\tiny_barcode_native_profile.exe"
set "LOG=%RESULT_DIR%\native_profile.txt"
if not exist "%EXE%" (
    echo [profile] %EXE% not found. Please run 02_build_msvc.bat first.
    exit /b 1
)

echo [profile] Running %EXE% ...
"%EXE%" > "%LOG%" 2>&1
set "EC=%ERRORLEVEL%"
type "%LOG%"
if not "%EC%"=="0" (
    echo [profile] FAILED. See %LOG%
    exit /b %EC%
)
echo [profile] OK. Result saved to %LOG%
endlocal
