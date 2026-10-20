@echo off
setlocal EnableExtensions
cd /d "%~dp0"

set "RESULT_DIR=results\latest\main"
if not exist "%RESULT_DIR%" mkdir "%RESULT_DIR%"

rem Single-thread hygiene. Native C++ itself does not start worker threads.
set "OMP_NUM_THREADS=1"
set "OPENBLAS_NUM_THREADS=1"
set "MKL_NUM_THREADS=1"
set "NUMEXPR_NUM_THREADS=1"

rem V2.8 default: stem vecq30 + stage1 baseline + stage2 old W16 + stage3 baseline/vector-mask. Still single-thread AVX2.
set "TB_STEM_KERNEL=vecq30"
set "TB_CONVBITS_KERNEL=w16"
set "TB_STAGE2_CONVBITS_KERNEL=old_w16"
set "TB_STAGE3_CONVBITS_KERNEL=baseline"
set "TB_STAGE1_FIXED_KERNEL=baseline"

set "EXE=build\Release\tiny_barcode_native_bench.exe"
set "LOG=%RESULT_DIR%\native_bench.txt"
if not exist "%EXE%" (
    echo [bench] %EXE% not found. Please run 02_build_msvc.bat first.
    exit /b 1
)

echo [bench] Running %EXE% ...
"%EXE%" > "%LOG%" 2>&1
set "EC=%ERRORLEVEL%"
type "%LOG%"
if not "%EC%"=="0" (
    echo [bench] FAILED. See %LOG%
    exit /b %EC%
)
echo [bench] OK. Result saved to %LOG%
endlocal
