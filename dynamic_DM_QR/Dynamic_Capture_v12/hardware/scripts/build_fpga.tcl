set version_root [file normalize [file join [file dirname [info script]] ".."]]
set workspace_root $version_root
set part "xc7k325tffg900-2"
set project_name "v11_qr_dm_texture"
set build_root [file join $version_root "build"]
set project_dir [file join $build_root "vivado_project"]
set bit_dir [file join $build_root "bitstream"]
set report_dir [file join $version_root "results" "reports"]
set memroot [file normalize [file join $workspace_root "model" "fpga_mem"]]
set core_file [file normalize [file join $version_root "rtl" "tiny_barcode_int8_bnn_core.sv"]]
set top_file [file normalize [file join $version_root "rtl" "tiny_barcode_mk7325fa_jtag_top.sv"]]
set locator_file [file normalize [file join $version_root "rtl" "locator" "matrix_candidate_locator.sv"]]
set dm_locator_file [file normalize [file join $version_root "rtl" "locator" "dm_l_finder.sv"]]
set selector_file [file normalize [file join $version_root "rtl" "locator" "candidate_selector.sv"]]
set component_file [file join $version_root rtl locator texture_components.sv]
set multiscale_file [file join $version_root rtl locator multiscale_matrix_locator.sv]
set qr_file [file join $version_root rtl locator qr_finder_locator.sv]
set qr_ratio_file [file join $version_root rtl locator qr_run_match.sv]
set xdc_file [file normalize [file join $workspace_root "constraints" "mk7325fa_jtag_locked.xdc"]]

catch {close_project}
if {[file exists $build_root]} { file delete -force $build_root }
foreach d [list $project_dir $bit_dir $report_dir] { file mkdir $d }
foreach f [list $core_file $locator_file $dm_locator_file $selector_file $component_file $multiscale_file $qr_file $qr_ratio_file $top_file $xdc_file] {
    if {![file exists $f]} { error "Required file not found: $f" }
}

puts "V11 explicit QR / DM / texture locator with V25 classifier: 60 MHz, $part"
create_project -force $project_name $project_dir -part $part
set_property target_language Verilog [current_project]
set_property simulator_language Mixed [current_project]
add_files -fileset sources_1 [list $core_file $locator_file $dm_locator_file $selector_file $component_file $multiscale_file $qr_file $qr_ratio_file $top_file]
foreach f [list $core_file $locator_file $dm_locator_file $selector_file $component_file $multiscale_file $qr_file $qr_ratio_file $top_file] { set_property file_type SystemVerilog [get_files $f] }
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
set_property -dict [list CONFIG.DATA_WIDTH {32} CONFIG.ID_WIDTH {1} CONFIG.MEM_DEPTH {8192} CONFIG.PROTOCOL {AXI4} CONFIG.SINGLE_PORT_BRAM {1} CONFIG.BMG_INSTANCE {EXTERNAL} CONFIG.READ_LATENCY {1}] [get_ips axi_bram_ctrl_0]
generate_target all [get_ips axi_bram_ctrl_0]
update_compile_order -fileset sources_1

launch_runs synth_1 -jobs 4
wait_on_run synth_1
set synth_status [get_property STATUS [get_runs synth_1]]
if {[string first "Complete" $synth_status] < 0} { error "Synthesis failed: $synth_status" }
open_run synth_1
report_utilization -file [file join $report_dir "utilization_synth.rpt"]
report_timing_summary -report_unconstrained -file [file join $report_dir "timing_synth.rpt"]
report_drc -file [file join $report_dir "drc_synth.rpt"]
close_design

set_property strategy Performance_ExplorePostRoutePhysOpt [get_runs impl_1]
launch_runs impl_1 -to_step write_bitstream -jobs 4
wait_on_run impl_1
set impl_status [get_property STATUS [get_runs impl_1]]
if {[string first "Complete" $impl_status] < 0} { error "Implementation failed: $impl_status" }
open_run impl_1
report_utilization -file [file join $report_dir "utilization_routed.rpt"]
report_timing_summary -report_unconstrained -file [file join $report_dir "timing_routed.rpt"]
report_drc -file [file join $report_dir "drc_routed.rpt"]
source [file join $version_root scripts check_timing.tcl]
set util_text [report_utilization -return_string]
if {![regexp {\| Slice LUTs\s+\|\s+([0-9]+)} $util_text -> used_lut]} { error "Could not read Slice LUT count" }
if {![regexp {\| Block RAM Tile\s+\|\s+([0-9.]+)} $util_text -> used_bram]} { error "Could not read Block RAM count" }
if {![regexp {\| DSPs\s+\|\s+([0-9]+)} $util_text -> used_dsp]} { error "Could not read DSP count" }
set available_lut 203800
set available_bram 445
set available_dsp 840
if {$used_lut > $available_lut || $used_bram > $available_bram || $used_dsp > $available_dsp} {
    error "Device capacity exceeded: LUT=$used_lut/$available_lut BRAM=$used_bram/$available_bram DSP=$used_dsp/$available_dsp"
}
if {$used_bram > 400} { puts "WARNING: BRAM usage $used_bram/$available_bram leaves limited growth margin" }

set built_bit [file join $project_dir "${project_name}.runs" "impl_1" "tiny_barcode_mk7325fa_jtag_top.bit"]
if {![file exists $built_bit]} { error "Bitstream not found: $built_bit" }
set out_bit [file join $bit_dir "tiny_barcode_v11_qr_dm_60m.bit"]
set out_ltx [file join $bit_dir "tiny_barcode_v11_qr_dm_60m.ltx"]
file copy -force $built_bit $out_bit
write_debug_probes -force $out_ltx
set fh [open [file join $build_root "BOARD_READY.txt"] w]
puts $fh "version=V11_QR_DM_TEXTURE_60M"
puts $fh "version_magic=0x563B4C31"
puts $fh "part=$part"
puts $fh "core_clock_hz=60000000"
puts $fh "routed_wns_ns=$wns"
puts $fh "routed_whs_ns=$whs"
puts $fh "preferred_setup_margin_ns=$preferred_setup_margin_ns"
puts $fh "lut=$used_lut bram=$used_bram dsp=$used_dsp"
puts $fh "bitstream=$out_bit"
close $fh
puts "BUILD PASS: BIT=$out_bit WNS=$wns ns"
close_project
quit
