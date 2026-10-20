@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"

set "RESULT_DIR=results\latest\optional_compare\stability_v28_default"
if not exist "results\latest" mkdir "results\latest"
if not exist "results\latest\optional_compare" mkdir "results\latest\optional_compare"
if not exist "%RESULT_DIR%" mkdir "%RESULT_DIR%"

set "EXE=build\Release\tiny_barcode_native_profile.exe"
if not exist "%EXE%" (
    echo [stability] %EXE% not found. Please run 02_build_msvc.bat first.
    exit /b 1
)

set "OMP_NUM_THREADS=1"
set "OPENBLAS_NUM_THREADS=1"
set "MKL_NUM_THREADS=1"
set "NUMEXPR_NUM_THREADS=1"
set "TB_STEM_KERNEL=vecq30"
set "TB_CONVBITS_KERNEL=w16"
set "TB_STAGE2_CONVBITS_KERNEL=old_w16"
set "TB_STAGE3_CONVBITS_KERNEL=baseline"
set "TB_STAGE1_FIXED_KERNEL=baseline"

for /L %%i in (1,1,5) do (
    echo [stability] Running V2.8 default baseline-stage1 profile %%i/5 ...
    "%EXE%" 700 > "%RESULT_DIR%\profile_run_%%i.txt" 2>&1
)

echo.
echo ========== Stability summary: stem_conv, stage1.0, stage1.1, stage2.0, stage3.0, TOTAL ==========
for /L %%i in (1,1,5) do (
    echo ---- run %%i ----
    findstr /C:"Kernel variant" /C:"stem_conv" /C:"stage1.0 INT8 conv" /C:"stage1.1 INT8 conv" /C:"stage2.0 conv->bits" /C:"stage3.0 conv->bits" /C:"TOTAL" "%RESULT_DIR%\profile_run_%%i.txt"
)
echo.
echo [stability] Full logs saved under %RESULT_DIR%.
endlocal
