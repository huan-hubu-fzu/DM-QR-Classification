set root [file normalize [pwd]]
set build_dir [file join $root build]
file mkdir $build_dir
cd $build_dir
open_project -reset hls_project
set_top tiny_barcode_fp32_hls
add_files [file join $root hls tiny_barcode_fp32_hls.cpp] -cflags "-I[file join $root hls] -I[file join $root model]"
foreach weight_unit [lsort [glob [file join $root model fp32_weight_*.cpp]]] {
    add_files $weight_unit -cflags "-I[file join $root model]"
}
add_files -tb [file join $root hls tb_fp32.cpp] -cflags "-I[file join $root hls] -I[file join $root model]"
open_solution -reset solution1
set_part {xc7k325tffg900-2}
create_clock -period 14.814 -name default
config_compile -name_max_length 80
set test_input [string map {\\ /} [file normalize [file join $root hls testdata input_u8.bin]]]
set test_expected [string map {\\ /} [file normalize [file join $root hls testdata expected.bin]]]
if {![file exists $test_input] || ![file exists $test_expected]} {
    error "HLS test vectors missing: $test_input / $test_expected"
}
csim_design -argv [list $test_input $test_expected]
set probe_src [file join $build_dir hls_project solution1 csim build hls_probe_golden.txt]
set probe_dst [file join $root hls testdata hls_probe_golden.txt]
if {![file exists $probe_src]} { error "HLS probe golden missing: $probe_src" }
file copy -force $probe_src $probe_dst
csynth_design
set rtl_top [file join $build_dir hls_project solution1 syn verilog tiny_barcode_fp32_hls.v]
set synth_report [file join $build_dir hls_project solution1 syn report tiny_barcode_fp32_hls_csynth.rpt]
if {![file exists $rtl_top] || ![file exists $synth_report]} {
    error "HLS synthesis did not create RTL/report"
}
puts "HLS_SYNTH_PASS: $rtl_top"
exit
