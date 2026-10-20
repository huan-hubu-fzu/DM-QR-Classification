# Vivado project-mode flow for the complete tiny_barcode Path-A INT8+BNN model.
# Run from the project root:
#   vivado -mode batch -source 05_vivado/run_vivado_full_model.tcl
# Optional environment variables:
#   TB_FPGA_PART=xc7k325tffg900-2       # change to your actual FPGA part
#   TB_SKIP_SIM=1                      # skip long behavioral simulation
#   TB_JOBS=4                          # Vivado parallel jobs

set root [file normalize [file join [file dirname [info script]] ".."]]
set results_dir [file join $root "06_results"]
set sim_dir     [file join $results_dir "simulation"]
set synth_dir   [file join $results_dir "synthesis"]
set timing_dir  [file join $results_dir "timing"]
set util_dir    [file join $results_dir "utilization"]
set power_dir   [file join $results_dir "power"]
set logs_dir    [file join $results_dir "logs"]
foreach d [list $results_dir $sim_dir $synth_dir $timing_dir $util_dir $power_dir $logs_dir] { file mkdir $d }

if {[info exists ::env(TB_FPGA_PART)]} {
    set part $::env(TB_FPGA_PART)
} else {
    set part "xc7k325tffg900-2"
}
if {[info exists ::env(TB_JOBS)]} {
    set jobs $::env(TB_JOBS)
} else {
    set jobs 4
}
if {[info exists ::env(TB_SKIP_SIM)] && $::env(TB_SKIP_SIM) ne "0"} {
    set run_sim 0
} else {
    set run_sim 1
}

set project_dir [file join $results_dir "vivado_project"]
create_project -force tiny_barcode_int8_bnn_pathA $project_dir -part $part

set memroot [file normalize [file join $root "02_mem"]]
set define_arg "TB_MEM_ROOT=\"$memroot/\""
if {[info exists ::env(TB_INPUT_MEM)]} {
    set input_mem [file normalize $::env(TB_INPUT_MEM)]
} else {
    set input_mem [file normalize [file join $memroot "input_128x128_int8.mem"]]
}

add_files -fileset sources_1 [file join $root "03_rtl" "tiny_barcode_int8_bnn_core.sv"]
set_property file_type SystemVerilog [get_files [file join $root "03_rtl" "tiny_barcode_int8_bnn_core.sv"]]
set_property verilog_define [list $define_arg] [get_filesets sources_1]
set_property top tiny_barcode_int8_bnn_core [get_filesets sources_1]

add_files -fileset constrs_1 [file join $root "05_vivado" "constraints" "tiny_barcode_40mhz.xdc"]

add_files -fileset sim_1 [file join $root "04_tb" "tb_tiny_barcode_int8_bnn_core.sv"]
set_property file_type SystemVerilog [get_files [file join $root "04_tb" "tb_tiny_barcode_int8_bnn_core.sv"]]
set_property verilog_define [list $define_arg] [get_filesets sim_1]
set_property top tb_tiny_barcode_int8_bnn_core [get_filesets sim_1]
set_property xsim.simulate.runtime 5000ms [get_filesets sim_1]
set xsim_plusarg [format {-testplusarg INPUT_MEM=%s} $input_mem]
set_property -name xsim.simulate.xsim.more_options -value $xsim_plusarg -objects [get_filesets sim_1]

update_compile_order -fileset sources_1
update_compile_order -fileset sim_1

set report_info [open [file join $logs_dir "run_config.txt"] "w"]
puts $report_info "root=$root"
puts $report_info "part=$part"
puts $report_info "memroot=$memroot"
puts $report_info "input_mem=$input_mem"
puts $report_info "run_sim=$run_sim"
puts $report_info "jobs=$jobs"
close $report_info

if {$run_sim} {
    puts "=== Running behavioral simulation. This full sequential reference model can take a long time. ==="
    launch_simulation -simset sim_1 -mode behavioral
    run all
    close_sim
}

puts "=== Running synthesis ==="
launch_runs synth_1 -jobs $jobs
wait_on_run synth_1
open_run synth_1
report_timing_summary -file [file join $timing_dir "timing_summary_synth.rpt"]
report_utilization    -file [file join $util_dir "utilization_synth.rpt"]
report_power          -file [file join $power_dir "power_synth.rpt"]
write_checkpoint -force [file join $synth_dir "post_synth.dcp"]

puts "=== Running implementation through route_design ==="
launch_runs impl_1 -to_step route_design -jobs $jobs
wait_on_run impl_1
open_run impl_1
report_timing_summary -file [file join $timing_dir "timing_summary_routed.rpt"]
report_utilization    -file [file join $util_dir "utilization_routed.rpt"]
report_clock_utilization -file [file join $util_dir "clock_utilization_routed.rpt"]
report_power          -file [file join $power_dir "power_routed.rpt"]
report_drc            -file [file join $logs_dir "drc_routed.rpt"]
write_checkpoint -force [file join $synth_dir "post_route.dcp"]

puts "=== Done. Key reports: ==="
puts "  [file join $timing_dir timing_summary_synth.rpt]"
puts "  [file join $util_dir utilization_synth.rpt]"
puts "  [file join $timing_dir timing_summary_routed.rpt]"
puts "  [file join $util_dir utilization_routed.rpt]"
quit
