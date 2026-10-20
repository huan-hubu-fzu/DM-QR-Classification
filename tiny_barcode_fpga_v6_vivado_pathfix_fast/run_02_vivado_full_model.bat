@echo off
cd /d %~dp0
vivado -mode batch -source 05_vivado\run_vivado_full_model.tcl
pause
