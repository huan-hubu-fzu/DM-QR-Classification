# V5 clean structure

Removed:
- demo images not needed for FPGA flow
- duplicated full reference testbench
- unused standalone xsim launcher
- old temporary DRC helper
- old fix notes

Kept:
- RTL
- TB main
- MEM files
- Vivado scripts
- CPU reference
- export tools

Added:
- 05_vivado/run_behavior_sim_batch_fast.tcl

This version is only for FPGA deployment workflow.
No neural network structure is changed.
