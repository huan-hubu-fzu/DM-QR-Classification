set root [file normalize [file join [file dirname [info script]] ".."]]
set project [file join $root "build" "vivado_project" "v22_int8_pe4_bnn_pe4_quantpipe.xpr"]
set report_dir [file join $root "results" "reports"]
set bit_dir [file join $root "build" "bitstream"]
open_project $project
reset_run impl_1
set_property strategy Performance_ExplorePostRoutePhysOpt [get_runs impl_1]
launch_runs impl_1 -to_step write_bitstream -jobs 4
wait_on_run impl_1
if {[string first "Complete" [get_property STATUS [get_runs impl_1]]] < 0} { error "Implementation retry failed" }
open_run impl_1
report_utilization -file [file join $report_dir "utilization_routed.rpt"]
report_timing_summary -report_unconstrained -file [file join $report_dir "timing_routed.rpt"]
report_drc -file [file join $report_dir "drc_routed.rpt"]
set path [get_timing_paths -delay_type max -max_paths 1 -nworst 1]
set wns [get_property SLACK [lindex $path 0]]
puts "PERFORMANCE RETRY WNS=$wns ns"
if {$wns < 0.00} { error "Performance retry timing failed: WNS=$wns ns" }
set impl_dir [file join $root "build" "vivado_project" "v22_int8_pe4_bnn_pe4_quantpipe.runs" "impl_1"]
file mkdir $bit_dir
file copy -force [file join $impl_dir "tiny_barcode_mk7325fa_jtag_top.bit"] [file join $bit_dir "tiny_barcode_v22_int8_pe4_bnn_pe4_quantpipe_67p5m.bit"]
write_debug_probes -force [file join $bit_dir "tiny_barcode_v22_int8_pe4_bnn_pe4_quantpipe_67p5m.ltx"]
close_project
quit
