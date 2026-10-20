# Vivado run guide fix v4

Fast behavioral simulation:

```tcl
source 05_vivado/run_behavior_sim_fast.tcl
```

Full behavioral simulation:

```tcl
source 05_vivado/run_behavior_sim_5s.tcl
```

Full flow from command line:

```bat
run_02_vivado_full_model.bat
```

Optional input override:

```bat
set TB_INPUT_MEM=%cd%\02_mem\input_128x128_int8.mem
run_02_vivado_full_model.bat
```
