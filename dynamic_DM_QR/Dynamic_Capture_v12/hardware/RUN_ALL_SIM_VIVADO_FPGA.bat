@echo off
setlocal EnableExtensions
cd /d "%~dp0"
set "PYEXE=python"
if exist "D:\anaconda\envs\shixi\python.exe" set "PYEXE=D:\anaconda\envs\shixi\python.exe"
set "VIVADO="
if exist "D:\Xilinx\Vivado\2019.2\bin\vivado.bat" set "VIVADO=D:\Xilinx\Vivado\2019.2\bin\vivado.bat"
if not defined VIVADO if exist "C:\Xilinx\Vivado\2019.2\bin\vivado.bat" set "VIVADO=C:\Xilinx\Vivado\2019.2\bin\vivado.bat"
if not defined VIVADO goto :NO_VIVADO
if not exist "results\logs" mkdir "results\logs"
echo ============================================================
echo V11 QR + DM + TEXTURE FPGA FLOW -- 60 MHz -- xc7k325tffg900-2
echo [1/3] Source preflight and old readiness invalidation
"%PYEXE%" "scripts\preflight.py" >"results\logs\preflight.log" 2>&1
if errorlevel 1 goto :FAIL
echo [2/3] Locator regressions then locked-classifier RTL simulation
call "scripts\verify_sim.bat"
if errorlevel 1 goto :FAIL
cd /d "%~dp0"
echo [3/3] Vivado synthesis, route, setup/hold checks and bitstream
call "%VIVADO%" -mode batch -source "scripts\build_fpga.tcl" -log "results\logs\vivado_build.log" -journal "results\logs\vivado_build.jou"
if errorlevel 1 goto :FAIL
if not exist "build\BOARD_READY.txt" goto :FAIL
echo [PASS] Build complete. The root BAT now starts the camera and programs FPGA.
exit /b 0
:NO_VIVADO
echo [FAIL] Vivado 2019.2 not found in D:\Xilinx or C:\Xilinx.
:FAIL
echo [FAIL] Stopped. Read hardware\results\logs. No old bitstream is accepted.
pause
exit /b 1
