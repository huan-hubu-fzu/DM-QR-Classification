@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
set "VERSION_ROOT=%CD%"
set "VIVADO_BIN="
if exist "D:\Xilinx\Vivado\2019.2\bin" set "VIVADO_BIN=D:\Xilinx\Vivado\2019.2\bin"
if not defined VIVADO_BIN if exist "C:\Xilinx\Vivado\2019.2\bin" set "VIVADO_BIN=C:\Xilinx\Vivado\2019.2\bin"
if not defined VIVADO_BIN goto :FAIL
if not exist "results\logs" mkdir "results\logs"
set "SIM_WORK=%VERSION_ROOT%\results\temporary\sim_%RANDOM%_%RANDOM%"
mkdir "%SIM_WORK%"
cd /d "%SIM_WORK%"
set "LR=%VERSION_ROOT%\rtl\locator"
set "TB=%VERSION_ROOT%\tb"
call "%VIVADO_BIN%\xvlog.bat" -sv "%LR%\qr_run_match.sv" "%LR%\qr_finder_locator.sv" "%LR%\candidate_selector.sv" "%LR%\texture_components.sv" "%LR%\matrix_candidate_locator.sv" "%LR%\multiscale_matrix_locator.sv" "%LR%\dm_l_finder.sv" "%TB%\tb_qr_finder_locator.sv" "%TB%\tb_texture_components.sv" "%TB%\tb_matrix_candidate_locator.sv" "%TB%\tb_multiscale_matrix_locator.sv" "%TB%\tb_dm_l_finder.sv" -log "%VERSION_ROOT%\results\logs\xvlog_locators.log"
if errorlevel 1 goto :FAIL
call :RUN_TEST tb_qr_finder_locator qr_path "[QR PATH PASS]"
if errorlevel 1 goto :FAIL
call :RUN_TEST tb_texture_components components "[COMPONENT PASS]"
if errorlevel 1 goto :FAIL
call :RUN_TEST tb_matrix_candidate_locator matrix "[LOCATOR PASS] uniform background rejected"
if errorlevel 1 goto :FAIL
call :RUN_TEST tb_multiscale_matrix_locator multiscale "[MULTISCALE PASS]"
if errorlevel 1 goto :FAIL
call :RUN_TEST tb_dm_l_finder dm "[DM LOCATOR PASS] uniform background rejected"
if errorlevel 1 goto :FAIL
echo Locator regressions passed. Starting slower classifier comparison...
call "%VIVADO_BIN%\xvlog.bat" -sv -d "TB_MEM_ROOT=\"%VERSION_ROOT:\=/%/model/fpga_mem/\"" "%TB%\tiny_barcode_v19_golden_core.sv" "%VERSION_ROOT%\rtl\tiny_barcode_int8_bnn_core.sv" "%TB%\tb_compare_v19_v20_layers.sv" -log "%VERSION_ROOT%\results\logs\xvlog_classifier.log"
if errorlevel 1 goto :FAIL
call :RUN_TEST tb_compare_v19_v20_layers classifier "[COMPARE PASS]"
if errorlevel 1 goto :FAIL
echo [PASS] V11 simulation checks finished.
exit /b 0
:RUN_TEST
call "%VIVADO_BIN%\xelab.bat" -debug typical %~1 -s v11_%~2 -log "%VERSION_ROOT%\results\logs\xelab_%~2.log"
if errorlevel 1 exit /b 1
call "%VIVADO_BIN%\xsim.bat" v11_%~2 -runall -log "%VERSION_ROOT%\results\logs\xsim_%~2.log"
if errorlevel 1 exit /b 1
findstr /L /C:"%~3" "%VERSION_ROOT%\results\logs\xsim_%~2.log" >nul
exit /b %ERRORLEVEL%
:FAIL
echo [FAIL] Simulation/preparation failed. See hardware\results\logs.
exit /b 1
