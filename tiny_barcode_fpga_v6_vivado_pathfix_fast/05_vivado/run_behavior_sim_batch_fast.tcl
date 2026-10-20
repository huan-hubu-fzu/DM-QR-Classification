# V6 - clean-path behavioral simulation launcher for Vivado 2019.2
# No neural-network/RTL compute structure is changed by this script.
#
# Main fixes:
#   1) Always creates a fresh simulation-only Vivado project under 06_results.
#      It never reuses the synthesis/implementation project or an old copied .xpr.
#   2) Always rebuilds TB_MEM_ROOT from THIS package directory.
#   3) Passes INPUT_MEM using Vivado 2019.2 -testplusarg syntax.
#   4) launch_simulation already runs the configured simulation runtime; there is
#      deliberately NO second "run 5000 ms" command after launch_simulation.
#
# Run in Vivado Tcl Console:
#   cd D:/tiny_barcode_fpga_v6_vivado_pathfix_fast
#   source ./05_vivado/run_behavior_sim_batch_fast.tcl

set root [file normalize [file join [file dirname [info script]] ".."]]
set memroot [file normalize [file join $root "02_mem"]]
set input_mem [file normalize [file join $memroot "input_128x128_int8.mem"]]
set rtl_file [file normalize [file join $root "03_rtl" "tiny_barcode_int8_bnn_core.sv"]]
set tb_file  [file normalize [file join $root "04_tb" "tb_tiny_barcode_int8_bnn_core.sv"]]
set sim_root [file normalize [file join $root "06_results" "simulation_fast"]]
set project_dir [file join $sim_root "vivado_project"]
set project_name "tiny_barcode_int8_bnn_sim_v6"
set part "xc7k325tffg900-2"
set sim_runtime "5000ms"

puts "=============================================="
puts " V6 FAST BEHAVIOR SIMULATION START"
puts " ROOT      : $root"
puts " MEM ROOT  : $memroot"
puts " INPUT MEM : $input_mem"
puts " SIM PROJ  : $project_dir"
puts " FPGA PART : $part"
puts "=============================================="

foreach f [list $rtl_file $tb_file $input_mem] {
    if {![file exists $f]} {
        error "Required file not found: $f"
    }
}

# The RTL reads these model parameter files directly with $readmemh.
set required_model_mem [list \
    "stem_w_i8.mem" \
    "stage1_0_w_ohwi_i8.mem" \
    "stage1_1_w_ohwi_i8.mem" \
    "stage2_0_w_ohwi_i8.mem" \
    "stage3_0_w_ohwi_i8.mem" \
    "stem_rq_mul_i32.mem" \
    "stem_rq_bias_i64.mem" \
    "stage1_0_rq_mul_i32.mem" \
    "stage1_0_rq_bias_i64.mem" \
    "stage1_1_rq_mul_i32.mem" \
    "stage1_1_rq_bias_i64.mem" \
    "stage2_0_rq_mul_i32.mem" \
    "stage2_0_rq_bias_i64.mem" \
    "stage3_0_rq_mul_i32.mem" \
    "stage3_0_rq_bias_i64.mem" \
    "stage2_0_acc_threshold_i32.mem" \
    "stage3_0_acc_threshold_i32.mem" \
    "stage2_1_w_bits_u64.mem" \
    "stage2_1_dot_threshold_i32.mem" \
    "stage2_1_direction_i32.mem" \
    "stage2_2_w_bits_u64.mem" \
    "stage2_2_rq_mul_i32.mem" \
    "stage2_2_rq_bias_i64.mem" \
    "stage3_1_w_bits_u64.mem" \
    "stage3_1_rq_mul_i32.mem" \
    "stage3_1_rq_bias_i64.mem" \
    "head_norm_rq_mul_i32.mem" \
    "head_norm_rq_bias_i64.mem" \
    "head_fc_w_i8.mem" \
    "head_fc_out_mul_q30_i64.mem" \
    "head_fc_out_bias_q20_i64.mem" \
    "head_sum_mul_q30_i64.mem" \
]
foreach name $required_model_mem {
    set p [file join $memroot $name]
    if {![file exists $p]} {
        error "Model MEM missing: $p"
    }
}
puts "MEM CHECK : all required model MEM files exist"

# Close anything currently open in Vivado. This prevents accidental reuse of the
# old v4/v5 project and its cached TB_MEM_ROOT define.
catch {close_sim}
set opened_projects [get_projects -quiet]
if {[llength $opened_projects] > 0} {
    puts "Closing currently opened project before clean simulation..."
    close_project
}

# Use a dedicated simulation-only project. It is safe to recreate because all
# generated simulation files live under 06_results/simulation_fast.
file mkdir $sim_root
create_project -force $project_name $project_dir -part $part

add_files -fileset sources_1 $rtl_file
set_property file_type SystemVerilog [get_files $rtl_file]
set_property top tiny_barcode_int8_bnn_core [get_filesets sources_1]

add_files -fileset sim_1 $tb_file
set_property file_type SystemVerilog [get_files $tb_file]
set_property top tb_tiny_barcode_int8_bnn_core [get_filesets sim_1]

# IMPORTANT: regenerate the absolute MEM root from the current package every run.
set define_arg "TB_MEM_ROOT=\"$memroot/\""
set_property verilog_define [list $define_arg] [get_filesets sources_1]
set_property verilog_define [list $define_arg] [get_filesets sim_1]

set sim_fs [get_filesets sim_1]
set_property -name xsim.simulate.runtime -value $sim_runtime -objects $sim_fs
set xsim_more_options [format {-testplusarg INPUT_MEM=%s} $input_mem]
set_property -name xsim.simulate.xsim.more_options -value $xsim_more_options -objects $sim_fs

update_compile_order -fileset sources_1
update_compile_order -fileset sim_1

puts "TB_MEM_ROOT define (sources_1): [get_property verilog_define [get_filesets sources_1]]"
puts "TB_MEM_ROOT define (sim_1)    : [get_property verilog_define [get_filesets sim_1]]"
puts "XSIM plusarg                  : $xsim_more_options"
puts "Launching behavioral simulation..."

# launch_simulation runs xsim using xsim.simulate.runtime. The testbench calls
# $finish immediately after done, normally around 3008 ms simulated time.
launch_simulation -simset sim_1 -mode behavioral

puts "Behavioral simulation returned to Vivado."
puts "Check the Tcl log above for:"
puts "  \[TB\]\[PASS\] inference done"
puts "  class_id = 0/1 (not x)"
puts "  logit0_q20/logit1_q20 = numeric values (not x)"

catch {close_sim}
close_project
puts "V6 FAST BEHAVIOR SIMULATION DONE"
