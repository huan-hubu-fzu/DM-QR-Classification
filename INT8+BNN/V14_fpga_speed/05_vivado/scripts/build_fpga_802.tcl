# V13.7 802 FULL TEST - build the unchanged locked CNN + existing JTAG wrapper.
# No model/weight/MEM/RTL architecture change is made here.

set root [file normalize [file join [file dirname [info script]] ".." ".."]]
set part "xc7k325tffg900-2"
set project_name "tiny_barcode_fpga_v13_7_802"
set build_root [file join $root "vbuild_802"]
set project_dir [file join $build_root "vivado_project"]
set bit_dir [file join $build_root "bitstream"]
set report_dir [file join $root "06_results" "vivado_reports"]
set memroot [file normalize [file join $root "02_mem"]]

set core_file [file normalize [file join $root "03_rtl" "tiny_barcode_int8_bnn_core.sv"]]
set top_file  [file normalize [file join $root "03_rtl" "tiny_barcode_mk7325fa_jtag_top.sv"]]
set xdc_file  [file normalize [file join $root "05_vivado" "constraints" "mk7325fa_jtag_locked.xdc"]]

catch {close_project}
if {[file exists $build_root]} { file delete -force $build_root }
foreach d [list $project_dir $bit_dir $report_dir] { file mkdir $d }

puts "============================================================"
puts " V13.7 FPGA 802 FULL TEST BUILD"
puts " PART       : $part"
puts " CORE CLOCK : 40 MHz"
puts " MODEL      : LOCKED / UNCHANGED"
puts " RTL        : LOCKED / UNCHANGED"
puts " BIT ID     : 0x56313544"
puts " BUILD DIR  : $build_root"
puts "============================================================"

foreach f [list $core_file $top_file $xdc_file] {
    if {![file exists $f]} { error "Required file not found: $f" }
}

create_project -force $project_name $project_dir -part $part
set_property target_language Verilog [current_project]
set_property simulator_language Mixed [current_project]
add_files -fileset sources_1 [list $core_file $top_file]
foreach f [list $core_file $top_file] { set_property file_type SystemVerilog [get_files $f] }
set_property top tiny_barcode_mk7325fa_jtag_top [get_filesets sources_1]
set mem_define "TB_MEM_ROOT=\"$memroot/\""
set_property verilog_define [list $mem_define] [get_filesets sources_1]
add_files -fileset constrs_1 $xdc_file
set_property target_constrs_file $xdc_file [get_filesets constrs_1]

create_ip -name jtag_axi -vendor xilinx.com -library ip -module_name jtag_axi_0
catch {set_property CONFIG.WR_TXN_QUEUE_LENGTH {16} [get_ips jtag_axi_0]}
catch {set_property CONFIG.RD_TXN_QUEUE_LENGTH {16} [get_ips jtag_axi_0]}
catch {set_property CONFIG.M_AXI_ADDR_WIDTH {32} [get_ips jtag_axi_0]}
catch {set_property CONFIG.M_AXI_DATA_WIDTH {32} [get_ips jtag_axi_0]}
catch {set_property CONFIG.M_AXI_ID_WIDTH {1} [get_ips jtag_axi_0]}
generate_target all [get_ips jtag_axi_0]

create_ip -name axi_bram_ctrl -vendor xilinx.com -library ip -module_name axi_bram_ctrl_0
set_property -dict [list \
    CONFIG.DATA_WIDTH {32} \
    CONFIG.ID_WIDTH {1} \
    CONFIG.MEM_DEPTH {8192} \
    CONFIG.PROTOCOL {AXI4} \
    CONFIG.SINGLE_PORT_BRAM {1} \
    CONFIG.BMG_INSTANCE {EXTERNAL} \
    CONFIG.READ_LATENCY {1} \
] [get_ips axi_bram_ctrl_0]
generate_target all [get_ips axi_bram_ctrl_0]

update_compile_order -fileset sources_1

puts "=== STEP 1/2: SYNTHESIS ==="
launch_runs synth_1 -jobs 4
wait_on_run synth_1
set synth_status [get_property STATUS [get_runs synth_1]]
puts "SYNTH STATUS: $synth_status"
if {[string first "Complete" $synth_status] < 0} { error "Synthesis failed: $synth_status" }
open_run synth_1
report_utilization -file [file join $report_dir "v13_7_802_utilization_synth.rpt"]
report_drc -file [file join $report_dir "v13_7_802_drc_synth.rpt"]
report_timing_summary -report_unconstrained -file [file join $report_dir "v13_7_802_timing_synth.rpt"]
close_design

puts "=== STEP 2/2: IMPLEMENTATION + BITSTREAM ==="
launch_runs impl_1 -to_step write_bitstream -jobs 4
wait_on_run impl_1
set impl_status [get_property STATUS [get_runs impl_1]]
puts "IMPL STATUS : $impl_status"
if {[string first "Complete" $impl_status] < 0} { error "Implementation/bitstream failed: $impl_status" }
open_run impl_1
report_utilization -file [file join $report_dir "v13_7_802_utilization_routed.rpt"]
report_timing_summary -report_unconstrained -file [file join $report_dir "v13_7_802_timing_routed.rpt"]
report_drc -file [file join $report_dir "v13_7_802_drc_routed.rpt"]
set setup_paths [get_timing_paths -delay_type max -max_paths 1 -nworst 1]
if {[llength $setup_paths] == 0} { error "No setup timing path found." }
set wns [get_property SLACK [lindex $setup_paths 0]]
puts "ROUTED WNS : $wns ns"
if {$wns < 0.0} { error "Timing FAILED: routed WNS is negative ($wns ns)." }

set built_bit [file join $project_dir "${project_name}.runs" "impl_1" "tiny_barcode_mk7325fa_jtag_top.bit"]
if {![file exists $built_bit]} { error "Bitstream not found: $built_bit" }
set out_bit [file join $bit_dir "tiny_barcode_v13_7_802.bit"]
file copy -force $built_bit $out_bit
set out_ltx [file join $bit_dir "tiny_barcode_v13_7_802.ltx"]
write_debug_probes -force $out_ltx

set fh [open [file join $build_root "BOARD_READY.txt"] w]
puts $fh "BOARD_BUILD_PASSED=1"
puts $fh "version=V13.7_FPGA_802_FULL"
puts $fh "version_magic=0x56313544"
puts $fh "part=$part"
puts $fh "top=tiny_barcode_mk7325fa_jtag_top"
puts $fh "model_core=LOCKED_UNCHANGED"
puts $fh "rtl=LOCKED_UNCHANGED"
puts $fh "core_clock_hz=40000000"
puts $fh "routed_wns_ns=$wns"
puts $fh "bitstream=$out_bit"
puts $fh "probes=$out_ltx"
close $fh

puts "============================================================"
puts "V13.7 802 BITSTREAM READY"
puts "BITSTREAM : $out_bit"
puts "PROBES    : $out_ltx"
puts "IDENTITY  : 0x56313544"
puts "============================================================"
close_project
quit
