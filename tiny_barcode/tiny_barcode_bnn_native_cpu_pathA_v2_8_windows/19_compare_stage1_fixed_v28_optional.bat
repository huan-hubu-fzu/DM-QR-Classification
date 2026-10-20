@echo off
setlocal EnableExtensions
cd /d "%~dp0"

set "RESULT_DIR=results\latest\optional_compare\stage1_fixed_v28"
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

echo [compare] Running V2.8 default stage1 baseline ...
set "TB_STAGE1_FIXED_KERNEL=baseline"
"%EXE%" 700 > "%RESULT_DIR%\profile_stage1_baseline.txt" 2>&1

echo [compare] Running optional stage1 split-only ...
set "TB_STAGE1_FIXED_KERNEL=split"
"%EXE%" 700 > "%RESULT_DIR%\profile_stage1_split.txt" 2>&1

echo [compare] Running optional stage1 split-xreuse ...
set "TB_STAGE1_FIXED_KERNEL=split_xreuse"
"%EXE%" 700 > "%RESULT_DIR%\profile_stage1_split_xreuse.txt" 2>&1

echo.
echo ========== V2.8 default stage1 baseline profile ==========
type "%RESULT_DIR%\profile_stage1_baseline.txt"
echo.
echo ========== optional stage1 split-only profile ==========
type "%RESULT_DIR%\profile_stage1_split.txt"
echo.
echo ========== optional stage1 split-xreuse profile ==========
type "%RESULT_DIR%\profile_stage1_split_xreuse.txt"
echo.
echo [compare] Saved files under %RESULT_DIR%.
endlocal
