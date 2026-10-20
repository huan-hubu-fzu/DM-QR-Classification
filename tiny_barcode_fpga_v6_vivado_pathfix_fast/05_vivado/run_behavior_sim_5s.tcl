# V6 robust behavioral simulation launcher for Vivado 2019.2.
# Reuses/creates the main Vivado project but ALWAYS refreshes TB_MEM_ROOT and INPUT_MEM.
# No model/RTL compute structure is modified.

set root [file normalize [file join [file dirname [info script]] ".."]]
set project_dir [file join $root "06_results" "vivado_project"]
set project_xpr [file join $project_dir "tiny_barcode_int8_bnn_pathA.xpr"]
set rtl_file [file normalize [file join $root "03_rtl" "tiny_barcode_int8_bnn_core.sv"]]
set tb_file  [file normalize [file join $root "04_tb" "tb_tiny_barcode_int8_bnn_core.sv"]]
set xdc_file [file normalize [file join $root "05_vivado" "constraints" "tiny_barcode_40mhz.xdc"]]
set memroot [file normalize [file join $root "02_mem"]]
set define_arg "TB_MEM_ROOT=\"$memroot/\""

if {[info exists ::env(TB_INPUT_MEM)]} {
    set input_mem [file normalize $::env(TB_INPUT_MEM)]
} else {
    set input_mem [file normalize [file join $memroot "input_128x128_int8.mem"]]
}
if {[info exists ::env(TB_FPGA_PART)]} {
    set part $::env(TB_FPGA_PART)
} else {
    set part "xc7k325tffg900-2"
}
if {[info exists ::env(TB_SIM_RUNTIME)]} {
    set sim_runtime $::env(TB_SIM_RUNTIME)
} else {
    set sim_runtime "5000ms"
}

foreach f [list $rtl_file $tb_file $input_mem] {
    if {![file exists $f]} { error "Required file not found: $f" }
}

catch {close_sim}
set opened_projects [get_projects -quiet]
if {[llength $opened_projects] > 0} { close_project }

file mkdir $project_dir
if {[file exists $project_xpr]} {
    puts "Opening existing main project: $project_xpr"
    open_project $project_xpr
} else {
    puts "Creating main project: $project_dir"
    create_project -force tiny_barcode_int8_bnn_pathA $project_dir -part $part
    add_files -fileset sources_1 $rtl_file
    add_files -fileset sim_1 $tb_file
    if {[file exists $xdc_file]} { add_files -fileset constrs_1 $xdc_file }
}

set_property file_type SystemVerilog [get_files $rtl_file]
set_property top tiny_barcode_int8_bnn_core [get_filesets sources_1]
set_property verilog_define [list $define_arg] [get_filesets sources_1]
set_property file_type SystemVerilog [get_files $tb_file]
set_property top tb_tiny_barcode_int8_bnn_core [get_filesets sim_1]
set_property verilog_define [list $define_arg] [get_filesets sim_1]

set sim_fs [get_filesets sim_1]
set xsim_plusarg [format {-testplusarg INPUT_MEM=%s} $input_mem]
set_property -name xsim.simulate.xsim.more_options -value $xsim_plusarg -objects $sim_fs
set_property -name xsim.simulate.runtime -value $sim_runtime -objects $sim_fs

update_compile_order -fileset sources_1
update_compile_order -fileset sim_1

puts "root         = $root"
puts "memroot      = $memroot"
puts "input_mem    = $input_mem"
puts "runtime      = $sim_runtime"
puts "sources define = [get_property verilog_define [get_filesets sources_1]]"
puts "sim define     = [get_property verilog_define [get_filesets sim_1]]"
puts "Launching behavioral simulation..."

# Do NOT issue a second run command here. launch_simulation already invokes xsim
# with the configured runtime, and the testbench exits on $finish after done.
launch_simulation -simset sim_1 -mode behavioral
puts "Simulation returned. Check class_id/logits are numeric, not x."
