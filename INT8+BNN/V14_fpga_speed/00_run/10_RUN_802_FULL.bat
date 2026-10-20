@echo off
setlocal EnableExtensions
chcp 65001 >nul 2>nul
cd /d "%~dp0.."
set "PROJECT_ROOT=%CD%"

set "PYEXE="
where python.exe >nul 2>nul && set "PYEXE=python.exe"
if not defined PYEXE where py.exe >nul 2>nul && set "PYEXE=py.exe -3"
if not defined PYEXE (
  echo [FAIL] Python 3 not found in PATH.
  pause
  exit /b 3
)

set "VIVADO="
where vivado.bat >nul 2>nul && set "VIVADO=vivado.bat"
if not defined VIVADO if exist "C:\Xilinx\Vivado\2019.2\bin\vivado.bat" set "VIVADO=C:\Xilinx\Vivado\2019.2\bin\vivado.bat"
if not defined VIVADO if exist "D:\Xilinx\Vivado\2019.2\bin\vivado.bat" set "VIVADO=D:\Xilinx\Vivado\2019.2\bin\vivado.bat"
if not defined VIVADO (
  echo [FAIL] Vivado 2019.2 vivado.bat not found.
  pause
  exit /b 4
)

if not exist "06_results\runtime_logs" mkdir "06_results\runtime_logs" >nul 2>nul
if not exist "06_results\fpga_802" mkdir "06_results\fpga_802" >nul 2>nul

cls
echo ============================================================
echo V13.7 FULL 802 REAL FPGA TEST
echo FPGA       : xc7k325tffg900-2
echo CNN model  : LOCKED / UNCHANGED
echo RTL        : LOCKED / UNCHANGED
echo Test set   : 802 real images = 401 DM + 401 QR
echo JTAG write : V13.6.1 validated per-256-word burst reversal
echo Debug gate : DISABLED for per-image staging/CRC checks
echo Project    : %PROJECT_ROOT%
echo ============================================================
echo.

echo [1/5] Verify package, dataset, CPU golden, and locked model/RTL hashes...
%PYEXE% "tools\verify_package.py"
if errorlevel 1 goto :FAIL

echo.
echo [2/5] Check Python runtime dependencies...
%PYEXE% -c "import numpy, PIL" >nul 2>nul
if errorlevel 1 (
  echo Installing required Python packages...
  %PYEXE% -m pip install -r "08_jtag_runtime\requirements.txt"
  if errorlevel 1 goto :FAIL
)

rem Reuse a bitstream already validated by the V13.6.1 12-image run whenever possible.
if exist "vbuild_802\bitstream\tiny_barcode_v13_7_802.bit" if exist "vbuild_802\bitstream\tiny_barcode_v13_7_802.ltx" goto :BIT_READY
set "VALIDATED_SRC="
if exist "00_config\validated_bitstream_source.txt" set /p VALIDATED_SRC=<"00_config\validated_bitstream_source.txt"
if defined VALIDATED_SRC (
  if exist "%VALIDATED_SRC%\tiny_barcode_v13_5_INPUT_DEBUG.bit" if exist "%VALIDATED_SRC%\tiny_barcode_v13_5_INPUT_DEBUG.ltx" (
    echo.
    echo [INFO] Reusing the already validated V13.6.1 BIT/LTX; no rebuild needed.
    if not exist "vbuild_802\bitstream" mkdir "vbuild_802\bitstream" >nul 2>nul
    copy /y "%VALIDATED_SRC%\tiny_barcode_v13_5_INPUT_DEBUG.bit" "vbuild_802\bitstream\tiny_barcode_v13_7_802.bit" >nul
    copy /y "%VALIDATED_SRC%\tiny_barcode_v13_5_INPUT_DEBUG.ltx" "vbuild_802\bitstream\tiny_barcode_v13_7_802.ltx" >nul
    >"vbuild_802\IMPORTED_VALIDATED_BITSTREAM.txt" echo source=%VALIDATED_SRC%
    >>"vbuild_802\IMPORTED_VALIDATED_BITSTREAM.txt" echo model=LOCKED_UNCHANGED
    >>"vbuild_802\IMPORTED_VALIDATED_BITSTREAM.txt" echo rtl=UNCHANGED
    goto :BIT_READY
  )
)

echo.
echo [INFO] Validated BIT/LTX not found in the configured source folder.
echo [INFO] Building the unchanged FPGA design once...
call "%VIVADO%" -mode batch -source "05_vivado\scripts\build_fpga_802.tcl" -log "06_results\runtime_logs\vivado_802_build_latest.log" -journal "06_results\runtime_logs\vivado_802_build_latest.jou"
if errorlevel 1 goto :FAIL

:BIT_READY
echo.
echo [3/5] Prepare all 802 images using the fixed model preprocessing...
%PYEXE% "08_jtag_runtime\prepare_802.py"
if errorlevel 1 goto :FAIL

echo.
echo [4/5] Program FPGA and run all 802 images...
call "%VIVADO%" -mode batch -source "05_vivado\scripts\program_run_802.tcl" -log "06_results\runtime_logs\vivado_802_run_latest.log" -journal "06_results\runtime_logs\vivado_802_run_latest.jou"
if errorlevel 1 goto :FAIL

echo.
echo [5/5] Compare FPGA against true labels and the full CPU golden...
%PYEXE% "08_jtag_runtime\summarize_802.py"
if errorlevel 1 goto :FAIL

echo.
echo ============================================================
echo V13.7 FULL 802 TEST FINISHED
echo Main summary:
echo   06_results\fpga_802\LATEST_802_SUMMARY.txt
echo Full timestamped results:
echo   06_results\fpga_802\YYYYMMDD_HHMMSS\
echo ============================================================
echo.
if exist "06_results\fpga_802\LATEST_802_SUMMARY.txt" type "06_results\fpga_802\LATEST_802_SUMMARY.txt"
echo.
pause
exit /b 0

:FAIL
echo.
echo ============================================================
echo V13.7 FULL 802 TEST STOPPED / FAILED
echo Check:
echo   06_results\runtime_logs\vivado_802_build_latest.log
echo   06_results\runtime_logs\vivado_802_run_latest.log
echo   newest 06_results\fpga_802\...\vivado_jtag_802.log
echo ============================================================
pause
exit /b 1
