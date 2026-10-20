# tiny_barcode_fpga_v6_vivado_pathfix_fast

This version changes only the Vivado simulation/deployment engineering flow.
The neural-network structure and RTL compute schedule are unchanged.

V6 fixes:
1. Fast simulation uses a fresh simulation-only Vivado project every run, so an old copied `06_results/vivado_project` cannot carry an old `TB_MEM_ROOT`.
2. `TB_MEM_ROOT` is rebuilt from the current package path every run.
3. XSim input plusarg uses Vivado 2019.2-compatible `-testplusarg INPUT_MEM=...` syntax.
4. Removed the redundant second `run 5000 ms` after `launch_simulation`.
5. Added the missing `allow_unconstrained_io_test_only.tcl` helper to remove the stale missing-file warning for test-only bitstream flow.
6. Added separate one-click simulation/deploy batch launchers; generated files remain under `06_results/`.
