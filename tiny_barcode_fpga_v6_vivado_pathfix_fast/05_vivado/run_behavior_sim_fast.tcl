# V6 standalone clean simulation project.
set root [file normalize [file join [file dirname [info script]] ".."]]
set memroot [file normalize [file join $root "02_mem"]]
set define_arg "TB_MEM_ROOT=\"$memroot/\""
set part "xc7k325tffg900-2"
if {[info exists ::env(TB_FPGA_PART)]} { set part $::env(TB_FPGA_PART) }
if {[info exists ::env(TB_INPUT_MEM)]} {
    set input_mem [file normalize $::env(TB_INPUT_MEM)]
} else {
    set input_mem [file normalize [file join $memroot "input_128x128_int8.mem"]]
}
set proj_dir [file join $root "06_results" "simulation_fast_min" "vivado_project"]
catch {close_sim}
set opened_projects [get_projects -quiet]
if {[llength $opened_projects] > 0} { close_project }
create_project -force tb_fast_sim_v6 $proj_dir -part $part
add_files -fileset sources_1 [file join $root "03_rtl" "tiny_barcode_int8_bnn_core.sv"]
add_files -fileset sim_1 [file join $root "04_tb" "tb_tiny_barcode_int8_bnn_core_fast.sv"]
set_property file_type SystemVerilog [get_files *tiny_barcode_int8_bnn_core.sv]
set_property file_type SystemVerilog [get_files *tb_tiny_barcode_int8_bnn_core_fast.sv]
set_property verilog_define [list $define_arg] [get_filesets sources_1]
set_property verilog_define [list $define_arg] [get_filesets sim_1]
set_property top tb_tiny_barcode_int8_bnn_core_fast [get_filesets sim_1]
set_property xsim.simulate.runtime 5000ms [get_filesets sim_1]
set xsim_plusarg [format {-testplusarg INPUT_MEM=%s} $input_mem]
set_property -name xsim.simulate.xsim.more_options -value $xsim_plusarg -objects [get_filesets sim_1]
update_compile_order -fileset sources_1
update_compile_order -fileset sim_1
puts "TB_FAST root      = $root"
puts "TB_FAST memroot   = $memroot"
puts "TB_FAST input_mem = $input_mem"
launch_simulation -simset sim_1 -mode behavioral
catch {close_sim}
close_project
