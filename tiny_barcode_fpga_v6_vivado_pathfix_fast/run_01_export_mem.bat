@echo off
cd /d %~dp0
python 01_export_fpga_mem\export_int8_bnn_pathA_mem.py
pause
