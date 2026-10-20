set root [file normalize [file join [file dirname [info script]] ".."]]
set part "xc7k325tffg900-2"
set project_name "tiny_barcode_fp32_v18_selective_pe2_fixed_no_ddr"
set build_root [file join $root build]
set project_dir [file join $build_root vivado_project]
set bit_dir [file join $build_root bitstream]
set report_dir [file join $root results reports]
set hls_rtl_dir [file join $build_root hls_project solution1 syn verilog]
set top_file [file join $root rtl tiny_barcode_mk7325fa_jtag_top.sv]
set xdc_file [file join $root constraints mk7325fa_jtag_locked.xdc]

if {![file exists [file join $hls_rtl_dir tiny_barcode_fp32_hls.v]]} { error "HLS RTL missing: run hls/build_hls.tcl first" }
catch {close_project}
if {[file exists $project_dir]} { file delete -force $project_dir }
file mkdir $project_dir; file mkdir $bit_dir; file mkdir $report_dir
create_project -force $project_name $project_dir -part $part
set_property target_language Verilog [current_project]
set_property simulator_language Mixed [current_project]
foreach ip_script [lsort [glob [file join $hls_rtl_dir *_ip.tcl]]] { source $ip_script }
add_files -fileset sources_1 [glob [file join $hls_rtl_dir *.v]]
add_files -fileset sources_1 [glob [file join $hls_rtl_dir *.dat]]

add_files -fileset sources_1 $top_file
set_property file_type SystemVerilog [get_files $top_file]
set_property top tiny_barcode_mk7325fa_jtag_top [get_filesets sources_1]
add_files -fileset constrs_1 $xdc_file
set_property target_constrs_file $xdc_file [get_filesets constrs_1]

create_ip -name jtag_axi -vendor xilinx.com -library ip -module_name jtag_axi_0
catch {set_property CONFIG.WR_TXN_QUEUE_LENGTH {16} [get_ips jtag_axi_0]}
catch {set_property CONFIG.RD_TXN_QUEUE_LENGTH {16} [get_ips jtag_axi_0]}
catch {set_property CONFIG.M_AXI_ADDR_WIDTH {32} [get_ips jtag_axi_0]}
catch {set_property CONFIG.M_AXI_DATA_WIDTH {32} [get_ips jtag_axi_0]}
catch {set_property CONFIG.M_AXI_ID_WIDTH {1} [get_ips jtag_axi_0]}
create_ip -name axi_bram_ctrl -vendor xilinx.com -library ip -module_name axi_bram_ctrl_0
set_property -dict [list CONFIG.DATA_WIDTH {32} CONFIG.ID_WIDTH {1} CONFIG.MEM_DEPTH {8192} CONFIG.PROTOCOL {AXI4} CONFIG.SINGLE_PORT_BRAM {1} CONFIG.BMG_INSTANCE {EXTERNAL} CONFIG.READ_LATENCY {1}] [get_ips axi_bram_ctrl_0]
generate_target all [get_ips]

launch_runs synth_1 -jobs 4
wait_on_run synth_1
if {[string first "Complete" [get_property STATUS [get_runs synth_1]]] < 0} { error "Synthesis failed" }
open_run synth_1
set synth_util [report_utilization -return_string]
set synth_util_file [open [file join $report_dir utilization_synth.rpt] w]
puts $synth_util_file $synth_util
close $synth_util_file
if {![regexp {\| Slice LUTs\*?\s+\|\s+([0-9]+)} $synth_util -> synth_lut]} { error "Could not read synthesized LUT count" }
if {![regexp {\| Block RAM Tile\s+\|\s+([0-9.]+)} $synth_util -> synth_bram]} { error "Could not read synthesized BRAM count" }
if {$synth_bram > 445} { error "PRE-IMPLEMENTATION RESOURCE GATE: BRAM=$synth_bram exceeds device limit 445/445" }
if {$synth_lut > 180000} { error "PRE-IMPLEMENTATION RESOURCE GATE: LUT=$synth_lut exceeds safe limit 180000/203800" }
puts "PRE-IMPLEMENTATION RESOURCE PASS: LUT=$synth_lut BRAM=$synth_bram"
close_design

launch_runs impl_1 -to_step write_bitstream -jobs 4
wait_on_run impl_1
if {[string first "Complete" [get_property STATUS [get_runs impl_1]]] < 0} { error "Implementation failed: [get_property STATUS [get_runs impl_1]]" }
open_run impl_1
report_utilization -file [file join $report_dir utilization_routed.rpt]
report_timing_summary -file [file join $report_dir timing_routed.rpt]
set wns [get_property SLACK [get_timing_paths -delay_type max -max_paths 1]]
if {$wns < 0.0} { error "Timing failed: WNS=$wns ns" }
set util_text [report_utilization -return_string]
if {![regexp {\| Slice LUTs\s+\|\s+([0-9]+)} $util_text -> used_lut]} { error "Could not read LUT count" }
if {![regexp {\| Block RAM Tile\s+\|\s+([0-9.]+)} $util_text -> used_bram]} { error "Could not read BRAM count" }
if {![regexp {\| DSPs\s+\|\s+([0-9]+)} $util_text -> used_dsp]} { error "Could not read DSP count" }
if {$used_bram > 445 || $used_dsp > 840} { error "Resource budget failed: BRAM=$used_bram DSP=$used_dsp" }
set src_bit [file join $project_dir "${project_name}.runs" impl_1 tiny_barcode_mk7325fa_jtag_top.bit]
if {![file exists $src_bit]} { error "Bitstream not found: $src_bit" }
set out_bit [file join $bit_dir tiny_barcode_fp32_v18_selective_pe2_fixed_no_ddr_67p5m.bit]
file copy -force $src_bit $out_bit
set out_ltx [file join $bit_dir tiny_barcode_fp32_v18_selective_pe2_fixed_no_ddr_67p5m.ltx]
write_debug_probes -force $out_ltx
set fh [open [file join $build_root BOARD_READY.txt] w]
puts $fh "FP32 V18 no-DDR K9 II1 selective-PE2 fixed bitstream ready"
puts $fh "Part=$part Clock=67.5MHz WNS=$wns"
puts $fh "LUT=$used_lut BRAM=$used_bram DSP=$used_dsp"
close $fh
puts "\[PASS\] FP32 V18 bitstream: $out_bit"
close_project
