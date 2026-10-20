@echo off
cd /d %~dp0
set TB_SKIP_SIM=1
set TB_FPGA_PART=xc7k325tffg900-2
set TB_JOBS=4
vivado -mode batch -source 05_vivado\run_vivado_full_model.tcl
pause
