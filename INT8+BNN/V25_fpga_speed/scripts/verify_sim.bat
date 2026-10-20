@echo off
setlocal EnableExtensions
chcp 65001 >nul 2>nul
cd /d "%~dp0.."
set "VERSION_ROOT=%CD%"
set "VIVADO_BIN="
if exist "D:\Xilinx\Vivado\2019.2\bin" set "VIVADO_BIN=D:\Xilinx\Vivado\2019.2\bin"
if not defined VIVADO_BIN if exist "C:\Xilinx\Vivado\2019.2\bin" set "VIVADO_BIN=C:\Xilinx\Vivado\2019.2\bin"
if not defined VIVADO_BIN goto :NO_VIVADO
if not exist "results\logs" mkdir "results\logs"
if not exist "results\temporary\sim_work" mkdir "results\temporary\sim_work"
cd /d "%VERSION_ROOT%\results\temporary\sim_work"
echo [1/3] Compile locked golden, V25 registered-requant candidate and layer checker...
call "%VIVADO_BIN%\xvlog.bat" -sv -d "TB_MEM_ROOT=\"%VERSION_ROOT:\=/%/model/fpga_mem/\"" "%VERSION_ROOT%\tb\tiny_barcode_v19_golden_core.sv" "%VERSION_ROOT%\rtl\tiny_barcode_int8_bnn_core.sv" "%VERSION_ROOT%\tb\tb_compare_v19_v20_layers.sv" -log "%VERSION_ROOT%\results\logs\xvlog_verify.log"
if errorlevel 1 goto :FAIL
echo [2/3] Elaborate...
call "%VIVADO_BIN%\xelab.bat" -debug typical tb_compare_v19_v20_layers -s v25_requant_prefetch_verify -log "%VERSION_ROOT%\results\logs\xelab_verify.log"
if errorlevel 1 goto :FAIL
echo [3/3] Run locked golden versus V25 bit-exact layer comparison...
call "%VIVADO_BIN%\xsim.bat" v25_requant_prefetch_verify -runall -log "%VERSION_ROOT%\results\logs\xsim_verify.log"
if errorlevel 1 goto :FAIL
findstr /C:"[COMPARE PASS]" "%VERSION_ROOT%\results\logs\xsim_verify.log" >nul || goto :FAIL
echo [PASS] V25 registered-requant RTL is bit-exact against the locked golden core.
exit /b 0
:NO_VIVADO
echo [FAIL] Vivado 2019.2 not found.
exit /b 4
:FAIL
echo [FAIL] Verification failed. See results\logs.
exit /b 1
