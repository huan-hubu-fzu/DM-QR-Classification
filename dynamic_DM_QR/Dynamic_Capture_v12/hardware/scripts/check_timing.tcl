# Actual setup and hold violations block delivery. Preferred margin is separate.
set setup_paths [get_timing_paths -delay_type max -max_paths 1 -nworst 1]
set hold_paths [get_timing_paths -delay_type min -max_paths 1 -nworst 1]
if {[llength $setup_paths] == 0 || [llength $hold_paths] == 0} {
    error "Missing setup/hold timing paths"
}
set wns [get_property SLACK [lindex $setup_paths 0]]
set whs [get_property SLACK [lindex $hold_paths 0]]
if {$wns < 0.0} { error "Setup timing failed: WNS=$wns ns" }
if {$whs < 0.0} { error "Hold timing failed: WHS=$whs ns" }
set preferred_setup_margin_ns 0.50
if {$wns < $preferred_setup_margin_ns} {
    puts "WARNING: setup meets constraints, but WNS=$wns ns is below preferred $preferred_setup_margin_ns ns. More margin is recommended before production."
}
puts "TIMING CHECK: WNS=$wns ns WHS=$whs ns"
