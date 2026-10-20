@echo off
setlocal EnableExtensions
chcp 65001 >nul 2>nul
cd /d "%~dp0"
set "VERSION_ROOT=%CD%"
set "SHORT_DRIVE="
set "PYEXE="
where python.exe >nul 2>nul && set "PYEXE=python.exe"
if not defined PYEXE where py.exe >nul 2>nul && set "PYEXE=py.exe -3"
if not defined PYEXE goto :NO_PYTHON
set "VIVADO="
where vivado.bat >nul 2>nul && set "VIVADO=vivado.bat"
if not defined VIVADO if exist "D:\Xilinx\Vivado\2019.2\bin\vivado.bat" set "VIVADO=D:\Xilinx\Vivado\2019.2\bin\vivado.bat"
if not defined VIVADO if exist "C:\Xilinx\Vivado\2019.2\bin\vivado.bat" set "VIVADO=C:\Xilinx\Vivado\2019.2\bin\vivado.bat"
if not defined VIVADO goto :NO_VIVADO
if not exist "results\logs" mkdir "results\logs"

echo ============================================================
echo V15-P3.1 INT8+BNN DUAL-OUTPUT COMPLETE FLOW
echo Device: xc7k325tffg900-2   Core clock: 67.5 MHz
echo Output folders: build\ and results\
echo ============================================================
echo [1/5] Bit-exact RTL simulation...
if exist "results\logs\xsim_verify.log" findstr /C:"[COMPARE PASS]" "results\logs\xsim_verify.log" >nul && goto :SIM_READY
call "scripts\verify_sim.bat"
if errorlevel 1 goto :FAIL
:SIM_READY
cd /d "%~dp0"
echo [2/5] Vivado synthesis, implementation, timing and bitstream...
for %%D in (V U T S R Q) do if not exist "%%D:\NUL" if not defined SHORT_DRIVE (
  subst %%D: "%VERSION_ROOT%" >nul 2>nul
  if not errorlevel 1 set "SHORT_DRIVE=%%D:"
)
if not defined SHORT_DRIVE goto :NO_SHORT_DRIVE
echo [INFO] Vivado short path: %SHORT_DRIVE% maps to %VERSION_ROOT%
cd /d "%SHORT_DRIVE%\"
call "%VIVADO%" -mode batch -source "%SHORT_DRIVE%\scripts\build_fpga.tcl" -log "%SHORT_DRIVE%\results\logs\vivado_build.log" -journal "%SHORT_DRIVE%\results\logs\vivado_build.jou"
set "BUILD_RC=%ERRORLEVEL%"
cd /d "%VERSION_ROOT%"
subst %SHORT_DRIVE% /d >nul 2>nul
set "SHORT_DRIVE="
if not "%BUILD_RC%"=="0" goto :FAIL
if not exist "build\BOARD_READY.txt" (
  echo [FAIL] Vivado did not create build\BOARD_READY.txt.
  echo [FAIL] Check results\logs\vivado_build.log.
  goto :FAIL
)
echo [3/5] Check Python dependencies...
%PYEXE% -c "import numpy, PIL" >nul 2>nul
if errorlevel 1 %PYEXE% -m pip install -r "runtime\requirements.txt"
if errorlevel 1 goto :FAIL
echo [4/5] Prepare fixed 802-image test set...
%PYEXE% "runtime\prepare_802.py"
if errorlevel 1 goto :FAIL
echo [5/5] Program FPGA, run 802 images and summarize...
call "%VIVADO%" -mode batch -source "scripts\program_fpga_802.tcl" -log "results\logs\vivado_fpga_802.log" -journal "results\logs\vivado_fpga_802.jou"
if errorlevel 1 goto :FAIL
if not exist "results\temporary\LAST_RESULT_DIR.txt" (
  echo [FAIL] FPGA run did not produce LAST_RESULT_DIR.txt.
  echo [FAIL] Check results\logs\vivado_fpga_802.log.
  goto :FAIL
)
%PYEXE% "runtime\summarize_802.py"
if errorlevel 1 goto :FAIL
echo [PASS] Complete flow finished. Summary: results\fpga\LATEST_802_SUMMARY.txt
if exist "results\fpga\LATEST_802_SUMMARY.txt" type "results\fpga\LATEST_802_SUMMARY.txt"
pause
exit /b 0
:NO_PYTHON
echo [FAIL] Python 3 not found in PATH.
pause
exit /b 3
:NO_VIVADO
echo [FAIL] Vivado 2019.2 not found.
pause
exit /b 4
:NO_SHORT_DRIVE
echo [FAIL] Cannot allocate a short temporary drive letter from V,U,T,S,R,Q.
echo Close any conflicting mapped drive and run this BAT again.
pause
exit /b 5
:FAIL
if defined SHORT_DRIVE subst %SHORT_DRIVE% /d >nul 2>nul
echo [FAIL] Flow stopped. Check results\logs and results\fpga.
pause
exit /b 1
