@echo off
setlocal EnableExtensions
cd /d "%~dp0"

set "RESULT_DIR=results\latest"
set "LOG_DIR=%RESULT_DIR%\logs"
if not exist "%LOG_DIR%" mkdir "%LOG_DIR%"
set "LOG=%LOG_DIR%\prepare_inputs_i8_log.txt"

rem Expected image layout:
rem   data\test\DM\*.png/jpg/...
rem   data\test\QR\*.png/jpg/...
rem If no images are copied into this package, an existing inputs_i8_test folder with .bin files will be reused.

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ext=@('.png','.jpg','.jpeg','.bmp','.webp','.tif','.tiff'); $n=0; foreach($d in @('data\test\DM','data\test\QR')){ if(Test-Path $d){ $n += @(Get-ChildItem -Path $d -Recurse -File -ErrorAction SilentlyContinue | Where-Object { $ext -contains $_.Extension.ToLower() }).Count } }; if($n -gt 0){ exit 0 } else { exit 1 }"
if errorlevel 1 (
    dir /s /b "inputs_i8_test\*.bin" >nul 2>nul
    if not errorlevel 1 (
        echo [prepare] No images found under data\test, but existing inputs_i8_test bins were found. Skipping conversion. > "%LOG%"
        type "%LOG%"
        echo [prepare] OK. Existing inputs_i8_test will be used.
        exit /b 0
    )
    echo [prepare] FAILED: no test images found and no existing .bin files found. > "%LOG%"
    echo Expected either: >> "%LOG%"
    echo   data\test\DM\*.png,jpg,bmp,webp,tif... >> "%LOG%"
    echo   data\test\QR\*.png,jpg,bmp,webp,tif... >> "%LOG%"
    echo or prebuilt bin files under: >> "%LOG%"
    echo   inputs_i8_test\DM\*.bin >> "%LOG%"
    echo   inputs_i8_test\QR\*.bin >> "%LOG%"
    type "%LOG%"
    exit /b 2
)

echo [prepare] Converting data\test images to inputs_i8_test ...
python tools\make_i8_bins.py > "%LOG%" 2>&1
set "EC=%ERRORLEVEL%"
type "%LOG%"
if not "%EC%"=="0" (
    echo [prepare] FAILED. See %LOG%
    exit /b %EC%
)

dir /s /b "inputs_i8_test\*.bin" >nul 2>nul
if errorlevel 1 (
    echo [prepare] FAILED: conversion produced 0 .bin files. Check data\test\DM and data\test\QR.
    exit /b 2
)

echo [prepare] OK. Log saved to %LOG%
endlocal
