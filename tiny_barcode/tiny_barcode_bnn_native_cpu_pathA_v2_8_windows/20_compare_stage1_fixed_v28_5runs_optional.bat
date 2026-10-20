@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"

set "RESULT_DIR=results\latest\optional_compare\stage1_fixed_v28_5runs"
if not exist "results\latest" mkdir "results\latest"
if not exist "results\latest\optional_compare" mkdir "results\latest\optional_compare"
if not exist "%RESULT_DIR%" mkdir "%RESULT_DIR%"

set "EXE=build\Release\tiny_barcode_native_profile.exe"
if not exist "%EXE%" (
    echo [compare] %EXE% not found. Please run 02_build_msvc.bat first.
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

for /L %%i in (1,1,5) do (
    echo [compare] Running stage1 baseline %%i/5 ...
    set "TB_STAGE1_FIXED_KERNEL=baseline"
    "%EXE%" 700 > "%RESULT_DIR%\profile_baseline_run_%%i.txt" 2>&1

    echo [compare] Running stage1 split-only %%i/5 ...
    set "TB_STAGE1_FIXED_KERNEL=split"
    "%EXE%" 700 > "%RESULT_DIR%\profile_split_run_%%i.txt" 2>&1

    echo [compare] Running stage1 split-xreuse %%i/5 ...
    set "TB_STAGE1_FIXED_KERNEL=split_xreuse"
    "%EXE%" 700 > "%RESULT_DIR%\profile_split_xreuse_run_%%i.txt" 2>&1
)

echo.
echo ========== V2.8 repeated stage1 A/B/C summary ==========
for /L %%i in (1,1,5) do (
    echo ---- baseline run %%i ----
    findstr /C:"Kernel variant" /C:"stage1.0 INT8 conv" /C:"stage1.1 INT8 conv" /C:"TOTAL" "%RESULT_DIR%\profile_baseline_run_%%i.txt"
    echo ---- split-only run %%i ----
    findstr /C:"Kernel variant" /C:"stage1.0 INT8 conv" /C:"stage1.1 INT8 conv" /C:"TOTAL" "%RESULT_DIR%\profile_split_run_%%i.txt"
    echo ---- split-xreuse run %%i ----
    findstr /C:"Kernel variant" /C:"stage1.0 INT8 conv" /C:"stage1.1 INT8 conv" /C:"TOTAL" "%RESULT_DIR%\profile_split_xreuse_run_%%i.txt"
)
echo.
echo [compare] Full logs saved under %RESULT_DIR%.
endlocal
