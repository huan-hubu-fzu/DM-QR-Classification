@echo off
setlocal EnableExtensions
chcp 65001 >nul 2>nul
cd /d "%~dp0"
set "PYEXE="
where python.exe >nul 2>nul && set "PYEXE=python.exe"
if not defined PYEXE where py.exe >nul 2>nul && set "PYEXE=py.exe -3"
if not defined PYEXE goto :NO_PYTHON
set "VIVADO="
set "VHLS="
where vivado.bat >nul 2>nul && set "VIVADO=vivado.bat"
where vivado_hls.bat >nul 2>nul && set "VHLS=vivado_hls.bat"
if not defined VIVADO if exist "D:\Xilinx\Vivado\2019.2\bin\vivado.bat" set "VIVADO=D:\Xilinx\Vivado\2019.2\bin\vivado.bat"
if not defined VHLS if exist "D:\Xilinx\Vivado\2019.2\bin\vivado_hls.bat" set "VHLS=D:\Xilinx\Vivado\2019.2\bin\vivado_hls.bat"
if not defined VIVADO goto :NO_VIVADO
if not defined VHLS goto :NO_VIVADO
if not exist results\logs mkdir results\logs

echo ============================================================
echo FP32 V18 NO-DDR K9-II1 SELECTIVE-PE2 FIXED FLOW
echo Device: xc7k325tffg900-2  Core clock: 67.5 MHz
echo Model: exact FP32 teacher; single FSM; K9 plus 5-lane interleaved accumulation
echo ============================================================
echo [1/6] Export locked FP32 weights and golden test vector...
%PYEXE% model\export_fp32_hls.py || goto :FAIL
%PYEXE% model\make_hls_test_vector.py || goto :FAIL
echo [2/6] HLS C simulation and RTL synthesis...
if exist "build\BOARD_READY.txt" if exist "build\bitstream\tiny_barcode_fp32_v18_selective_pe2_fixed_no_ddr_67p5m.bit" if exist "build\bitstream\tiny_barcode_fp32_v18_selective_pe2_fixed_no_ddr_67p5m.ltx" goto :FPGA_READY
if exist "build\hls_project\solution1\syn\verilog\tiny_barcode_fp32_hls.v" (
  if exist "results\logs\vivado_hls.log" (
    findstr /C:"HLS_SYNTH_PASS:" "results\logs\vivado_hls.log" >nul && goto :HLS_READY
  )
)
call "%VHLS%" -f hls\build_hls.tcl > results\logs\vivado_hls.log 2>&1
if errorlevel 1 goto :FAIL
findstr /C:"ERROR:" results\logs\vivado_hls.log >nul && goto :HLS_FAIL
if not exist "build\hls_project\solution1\syn\verilog\tiny_barcode_fp32_hls.v" goto :HLS_FAIL
%PYEXE% runtime\check_hls_ii.py results\logs\vivado_hls.log || goto :HLS_II_FAIL
:HLS_READY
echo [2/6] HLS RTL ready.
echo [3/6] Vivado synthesis, implementation and bitstream...
call "%VIVADO%" -mode batch -source scripts\build_fpga.tcl -log results\logs\vivado_build.log -journal results\logs\vivado_build.jou
if errorlevel 1 goto :FAIL
if not exist build\BOARD_READY.txt goto :FAIL
:FPGA_READY
echo [3/6] Existing FP18 bitstream ready; hardware rebuild skipped.
echo [4/6] Prepare exact FP32 CPU golden and 802 raw-u8 images...
%PYEXE% -c "import numpy, PIL" >nul 2>nul || %PYEXE% -m pip install -r runtime\requirements.txt
%PYEXE% runtime\build_cpu_golden.py || goto :FAIL
%PYEXE% runtime\prepare_802.py || goto :FAIL
echo [5/6] Program FPGA and run 802 real images...
call "%VIVADO%" -mode batch -source scripts\program_fpga_802.tcl -log results\logs\vivado_fpga_802.log -journal results\logs\vivado_fpga_802.jou
if errorlevel 1 goto :FAIL
echo [6/6] Compare FPGA with FP32 ONNX CPU golden...
%PYEXE% runtime\summarize_802.py || goto :FAIL
echo [PASS] Complete FP32 flow finished.
type results\fpga\LATEST_802_SUMMARY.txt
pause
exit /b 0
:NO_PYTHON
echo [FAIL] Python 3 not found.
pause
exit /b 3
:NO_VIVADO
echo [FAIL] Vivado and Vivado HLS 2019.2 are required.
pause
exit /b 4
:HLS_FAIL
echo [FAIL] Vivado HLS did not generate synthesizable RTL.
echo [FAIL] Check results\logs\vivado_hls.log.
pause
exit /b 5
:HLS_II_FAIL
echo [FAIL] V18 required pipeline did not reach II=1. Vivado implementation was not started.
echo [FAIL] Check scheduling warnings in results\logs\vivado_hls.log.
pause
exit /b 6
:FAIL
echo [FAIL] Flow stopped. Check results\logs.
pause
exit /b 1
