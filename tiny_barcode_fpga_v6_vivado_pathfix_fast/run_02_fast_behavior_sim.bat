@echo off
cd /d %~dp0
vivado -mode batch -source 05_vivado\run_behavior_sim_batch_fast.tcl
pause
