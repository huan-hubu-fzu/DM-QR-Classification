@echo off
setlocal EnableExtensions
cd /d "%~dp0"

set "RESULT_DIR=results\latest"
set "LOG_DIR=%RESULT_DIR%\logs"
if not exist "%LOG_DIR%" mkdir "%LOG_DIR%"
set "LOG=%LOG_DIR%\export_pathA_params_log.txt"

if "%TB_PATHA_CKPT%"=="" set "TB_PATHA_CKPT=model\best_bnn_qat.pth"
set "TB_PARAM_HEADER=generated\tiny_barcode_native_params.h"

if not exist "%TB_PATHA_CKPT%" (
    echo [export] FAILED: checkpoint not found: %TB_PATHA_CKPT% > "%LOG%"
    echo. >> "%LOG%"
    echo Please copy your current Path-A checkpoint to: >> "%LOG%"
    echo   model\best_bnn_qat.pth >> "%LOG%"
    echo or set TB_PATHA_CKPT before running this script. >> "%LOG%"
    echo Example: >> "%LOG%"
    echo   set TB_PATHA_CKPT=D:\your_path\best_bnn_qat.pth >> "%LOG%"
    type "%LOG%"
    exit /b 2
)

echo [export] Exporting Path-A checkpoint to %TB_PARAM_HEADER% ...
python tools\export_params_from_pth.py --checkpoint "%TB_PATHA_CKPT%" --out "%TB_PARAM_HEADER%" > "%LOG%" 2>&1
set "EC=%ERRORLEVEL%"
type "%LOG%"
if not "%EC%"=="0" (
    echo [export] FAILED. See %LOG%
    exit /b %EC%
)
if not exist "%TB_PARAM_HEADER%" (
    echo [export] FAILED: %TB_PARAM_HEADER% was not produced.
    exit /b 2
)
echo [export] OK. Header saved to %TB_PARAM_HEADER%
endlocal
