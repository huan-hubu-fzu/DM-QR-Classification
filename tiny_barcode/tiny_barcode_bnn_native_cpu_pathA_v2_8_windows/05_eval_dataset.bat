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

set "EXE=build\Release\tiny_barcode_native_eval.exe"
set "LOG=%RESULT_DIR%\native_eval.txt"
if not exist "%EXE%" (
    echo [eval] %EXE% not found. Please run 02_build_msvc.bat first.
    exit /b 1
)
if not exist "inputs_i8_test" (
    echo [eval] inputs_i8_test not found. Please run 01_prepare_inputs_i8.bat first.
    exit /b 1
)

echo [eval] Running %EXE% on inputs_i8_test ...
"%EXE%" inputs_i8_test "%RESULT_DIR%\native_eval_predictions.csv" > "%LOG%" 2>&1
set "EC=%ERRORLEVEL%"

type "%LOG%"
if not "%EC%"=="0" (
    echo [eval] FAILED. See %LOG%
    exit /b %EC%
)
echo [eval] OK. Result saved to %LOG%
if exist "%RESULT_DIR%\native_eval_predictions.csv" echo [eval] CSV saved to %RESULT_DIR%\native_eval_predictions.csv
endlocal
