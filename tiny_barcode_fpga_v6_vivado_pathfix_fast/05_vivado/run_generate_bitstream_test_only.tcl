# Generate bitstream with a TEST-ONLY UCIO-1 waiver.
# Reason:
#   tiny_barcode_int8_bnn_core currently exposes many simulation/debug/data ports
#   directly as top-level FPGA IO. They have IOSTANDARD constraints but no
#   PACKAGE_PIN/LOC constraints, so Vivado blocks bitstream generation with
#   [DRC UCIO-1]. This script adds a write_bitstream pre-hook that downgrades
#   UCIO-1 to Warning for temporary experiments.
#
# Usage in Vivado Tcl Console:
#   source <your_project_root>/05_vivado/run_generate_bitstream_test_only.tcl
#
# For real deployment, do NOT use this waiver. Create a board wrapper or add
# real pin constraints for every external port.

set root [file normalize [file join [file dirname [info script]] ".."]]
set project_xpr [file join $root "06_results" "vivado_project" "tiny_barcode_int8_bnn_pathA.xpr"]
set pre_hook [file normalize [file join $root "05_vivado" "allow_unconstrained_io_test_only.tcl"]]

if {[catch {current_project} p] || $p eq ""} {
    if {![file exists $project_xpr]} {
        puts "\[BITGEN_TEST\] \[ERROR\] Project not found: $project_xpr"
        puts "\[BITGEN_TEST\] First run: source $root/05_vivado/run_vivado_full_model.tcl"
        return
    }
    open_project $project_xpr
}

if {![file exists $pre_hook]} { error "Missing test-only pre-hook: $pre_hook" }
set_property STEPS.WRITE_BITSTREAM.TCL.PRE $pre_hook [get_runs impl_1]
puts "\[BITGEN_TEST\] Added pre-hook: $pre_hook"
puts "\[BITGEN_TEST\] Launching impl_1 to write_bitstream..."
launch_runs impl_1 -to_step write_bitstream -jobs 4
wait_on_run impl_1
puts "\[BITGEN_TEST\] Done. Check 06_results/vivado_project/tiny_barcode_int8_bnn_pathA.runs/impl_1/*.bit"
