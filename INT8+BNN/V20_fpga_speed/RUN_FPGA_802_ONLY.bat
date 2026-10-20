@echo off
setlocal EnableExtensions
chcp 65001 >nul 2>nul
cd /d "%~dp0"

set "PYEXE="
where python.exe >nul 2>nul && set "PYEXE=python.exe"
if not defined PYEXE where py.exe >nul 2>nul && set "PYEXE=py.exe -3"
if not defined PYEXE goto :NO_PYTHON

set "VIVADO="
where vivado.bat >nul 2>nul && set "VIVADO=vivado.bat"
if not defined VIVADO if exist "D:\Xilinx\Vivado\2019.2\bin\vivado.bat" set "VIVADO=D:\Xilinx\Vivado\2019.2\bin\vivado.bat"
if not defined VIVADO if exist "C:\Xilinx\Vivado\2019.2\bin\vivado.bat" set "VIVADO=C:\Xilinx\Vivado\2019.2\bin\vivado.bat"
if not defined VIVADO goto :NO_VIVADO

if not exist "build\BOARD_READY.txt" goto :NO_BIT
if not exist "build\bitstream\tiny_barcode_v20_int8_pe4_bnn_pe4_67p5m.bit" goto :NO_BIT
if not exist "build\bitstream\tiny_barcode_v20_int8_pe4_bnn_pe4_67p5m.ltx" goto :NO_BIT
if not exist "results\logs" mkdir "results\logs"

echo ============================================================
echo V20 INT8 PE4 + BNN64xPE4 FPGA 802 TEST ONLY
echo Reuse existing verified 67.5 MHz BIT/LTX; no simulation/build.
echo ============================================================

if exist "results\temporary\manifest.tsv" goto :DATA_READY
echo [1/3] Prepare 802 images...
%PYEXE% "runtime\prepare_802.py"
if errorlevel 1 goto :FAIL

:DATA_READY
echo [2/3] Program FPGA and run 802 images...
call "%VIVADO%" -mode batch -source "scripts\program_fpga_802.tcl" -log "results\logs\vivado_fpga_802.log" -journal "results\logs\vivado_fpga_802.jou"
if errorlevel 1 goto :FAIL
if not exist "results\temporary\LAST_RESULT_DIR.txt" goto :NO_RESULT

echo [3/3] Summarize FPGA results...
%PYEXE% "runtime\summarize_802.py"
if errorlevel 1 goto :FAIL
echo [PASS] FPGA 802 test finished.
if exist "results\fpga\LATEST_802_SUMMARY.txt" type "results\fpga\LATEST_802_SUMMARY.txt"
pause
exit /b 0

:NO_BIT
echo [FAIL] Existing BOARD_READY/BIT/LTX is missing. Run RUN_ALL_SIM_VIVADO_FPGA.bat first.
pause
exit /b 2
:NO_RESULT
echo [FAIL] Vivado did not generate LAST_RESULT_DIR.txt. Check results\logs\vivado_fpga_802.log.
pause
exit /b 3
:NO_PYTHON
echo [FAIL] Python 3 not found.
pause
exit /b 4
:NO_VIVADO
echo [FAIL] Vivado 2019.2 not found.
pause
exit /b 5
:FAIL
echo [FAIL] FPGA-only flow stopped. Check results\logs and results\fpga.
pause
exit /b 1
