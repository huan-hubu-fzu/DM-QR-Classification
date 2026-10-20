# FP32 V18 no-DDR K9 II1 selective PE2 fixed, single-control-thread, 67.5 MHz full board test.
# Exact FP32 teacher values are used after mathematically exact Conv-BN/head-BN folding.
# The proven host transport rule carried forward from the validated baseline is:
# reverse 32-bit WORD order inside EACH 256-word JTAG multi-word WRITE.
# No per-image staging/CRC debug gate is used in this 802 validation run.

set root [file normalize [file join [file dirname [info script]] ".."]]
set bitfile [file normalize [file join $root "build" "bitstream" "tiny_barcode_fp32_v18_selective_pe2_fixed_no_ddr_67p5m.bit"]]
set ltxfile [file normalize [file join $root "build" "bitstream" "tiny_barcode_fp32_v18_selective_pe2_fixed_no_ddr_67p5m.ltx"]]
set probe_golden [file normalize [file join $root "hls" "testdata" "hls_probe_golden.txt"]]
set manifest [file normalize [file join $root "results" "temporary" "manifest.tsv"]]
set hexroot [file normalize [file join $root "results" "temporary" "image_hex"]]
set result_root [file normalize [file join $root "results" "fpga"]]
set last_result_file [file normalize [file join $root "results" "temporary" "LAST_RESULT_DIR.txt"]]

set A_CTRL       00004000
set A_STATUS     00004004
set A_CLASS      00004008
set A_LOGIT0     0000400C
set A_LOGIT1     00004010
set A_CYCLES     00004014
set A_SEQ        00004018
set A_VERSION    0000401C
set A_PROF_STEM  0000403C
set A_PROF_S10   00004040
set A_PROF_S11   00004044
set A_PROF_S20   00004048
set A_PROF_S21   0000404C
set A_PROF_S22   00004050
set A_PROF_S30   00004054
set A_PROF_S31   00004058
set A_PROF_HEAD  0000405C
set A_SCRATCH    00007FFC
set A_BURST_TEST 00007FE0
set VERSION_EXPECTED 0x46503138
set CORE_CLOCK_HZ 67500000.0
set EXPECTED_TOTAL 802

foreach f [list $bitfile $ltxfile $manifest $probe_golden] {
    if {![file exists $f]} { error "Required file missing: $f" }
}

set stamp [clock format [clock seconds] -format "%Y%m%d_%H%M%S"]
set outdir [file join $result_root $stamp]
file mkdir $outdir
set csvfile [file join $outdir "raw_predictions.csv"]
set logfile [file join $outdir "vivado_jtag_802.log"]
set logfh [open $logfile w]
fconfigure $logfh -encoding utf-8

proc vlog {fh msg} {
    puts $msg
    puts $fh $msg
    flush $fh
}
proc clean_hex32 {s} {
    set t [string trim $s]
    regsub -all -nocase {0x} $t "" t
    regsub -all {[_[:space:]]} $t "" t
    if {[string length $t] > 8} { set t [string range $t end-7 end] }
    return $t
}
proc u32_from_txn {txn} {
    run_hw_axi $txn
    set raw [clean_hex32 [get_property DATA $txn]]
    if {![regexp -nocase {^[0-9a-f]{1,8}$} $raw]} { error "Invalid JTAG-AXI DATA for $txn: '$raw'" }
    if {[scan $raw %x value] != 1} { error "Failed to parse JTAG-AXI DATA: '$raw'" }
    return [expr {$value & 0xFFFFFFFF}]
}
proc s32 {u} {
    if {$u >= 2147483648} { return [expr {$u - 4294967296}] }
    return $u
}
proc u32_to_float {u} {
    # 'I' emits a big-endian 32-bit word.  Decode it with big-endian IEEE754
    # ('R'); using native-endian 'f' on Windows reverses all four bytes.
    binary scan [binary format I $u] R value
    return $value
}
proc delete_txn_if_exists {name} {
    set old [get_hw_axi_txns -quiet $name]
    if {[llength $old] != 0} { delete_hw_axi_txn $old }
}
proc write_u32 {axi name addr value} {
    delete_txn_if_exists $name
    create_hw_axi_txn $name $axi -type WRITE -address $addr -len 1 -data [format %08X $value]
    set txn [get_hw_axi_txns $name]
    run_hw_axi $txn
    delete_hw_axi_txn $txn
}
proc read_u32_once {axi name addr} {
    delete_txn_if_exists $name
    create_hw_axi_txn $name $axi -type READ -address $addr -len 1
    set txn [get_hw_axi_txns $name]
    set v [u32_from_txn $txn]
    delete_hw_axi_txn $txn
    return $v
}
proc csvq {s} {
    set x [string map [list "\"" "\"\""] $s]
    return "\"$x\""
}

vlog $logfh "============================================================"
vlog $logfh "FP32 V18 NO-DDR K9-II1 SELECTIVE-PE2-FIXED 67.5 MHz FPGA TEST"
vlog $logfh "FPGA       : XC7K325T-2FFG900I / xc7k325tffg900-2"
vlog $logfh "CNN model  : exact FP32 teacher; folded BN; no DDR"
vlog $logfh "RTL        : single FSM; K9; 5 accumulators; replicated 3-row read cache"
vlog $logfh "Images     : 802 real test images (401 DM + 401 QR)"
vlog $logfh "JTAG rule  : reverse WORD order inside each 256-word burst only"
vlog $logfh "Per-image staging debug checks: DISABLED for full validation"
vlog $logfh "============================================================"

open_hw_manager
connect_hw_server -allow_non_jtag
open_hw_target
set devices [get_hw_devices -quiet *xc7k325t*]
if {[llength $devices] == 0} { close $logfh; close_hw_manager; error "No XC7K325T device found." }
set dev [lindex $devices 0]
current_hw_device $dev
refresh_hw_device $dev
set_property PROGRAM.FILE $bitfile $dev
set_property PROBES.FILE $ltxfile $dev
program_hw_devices $dev
refresh_hw_device $dev
vlog $logfh "PROGRAM PASS: $dev"

after 300
set axis [get_hw_axis -quiet]
if {[llength $axis] == 0} { close $logfh; close_hw_manager; error "JTAG-to-AXI core not found." }
set axi [lindex $axis 0]
reset_hw_axi $axi
vlog $logfh "JTAG-AXI READY: $axi"

foreach n {rd_status rd_class rd_logit0 rd_logit1 rd_cycles rd_seq rd_version rd_scratch rd_prof_stem rd_prof_s10 rd_prof_s11 rd_prof_s20 rd_prof_s21 rd_prof_s22 rd_prof_s30 rd_prof_s31 rd_prof_head} {
    delete_txn_if_exists $n
}
create_hw_axi_txn rd_status  $axi -type READ -address $A_STATUS  -len 1
create_hw_axi_txn rd_class   $axi -type READ -address $A_CLASS   -len 1
create_hw_axi_txn rd_logit0  $axi -type READ -address $A_LOGIT0  -len 1
create_hw_axi_txn rd_logit1  $axi -type READ -address $A_LOGIT1  -len 1
create_hw_axi_txn rd_cycles  $axi -type READ -address $A_CYCLES  -len 1
create_hw_axi_txn rd_seq     $axi -type READ -address $A_SEQ     -len 1
create_hw_axi_txn rd_version $axi -type READ -address $A_VERSION -len 1
create_hw_axi_txn rd_scratch $axi -type READ -address $A_SCRATCH -len 1
create_hw_axi_txn rd_prof_stem $axi -type READ -address $A_PROF_STEM -len 1
create_hw_axi_txn rd_prof_s10  $axi -type READ -address $A_PROF_S10  -len 1
create_hw_axi_txn rd_prof_s11  $axi -type READ -address $A_PROF_S11  -len 1
create_hw_axi_txn rd_prof_s20  $axi -type READ -address $A_PROF_S20  -len 1
create_hw_axi_txn rd_prof_s21  $axi -type READ -address $A_PROF_S21  -len 1
create_hw_axi_txn rd_prof_s22  $axi -type READ -address $A_PROF_S22  -len 1
create_hw_axi_txn rd_prof_s30  $axi -type READ -address $A_PROF_S30  -len 1
create_hw_axi_txn rd_prof_s31  $axi -type READ -address $A_PROF_S31  -len 1
create_hw_axi_txn rd_prof_head $axi -type READ -address $A_PROF_HEAD -len 1

# Fast preflight only. These three checks take little time and prevent wasting an 802-image run.
set version 0
set version_ok 0
for {set attempt 1} {$attempt <= 20} {incr attempt} {
    set version [u32_from_txn [get_hw_axi_txns rd_version]]
    if {$version == $VERSION_EXPECTED} { set version_ok 1; break }
    after 50
}
if {!$version_ok} {
    vlog $logfh [format {FATAL BITSTREAM_ID_MISMATCH: got 0x%08X expected 0x%08X} $version $VERSION_EXPECTED]
    close $logfh; close_hw_manager; error "BITSTREAM_ID_MISMATCH"
}
vlog $logfh [format {PRE-FLIGHT PASS 1/3: VERSION = 0x%08X} $version]

set scratch_expected 0xA55A3CC3
write_u32 $axi wr_scratch $A_SCRATCH $scratch_expected
set scratch_got [u32_from_txn [get_hw_axi_txns rd_scratch]]
if {$scratch_got != $scratch_expected} {
    vlog $logfh [format {FATAL RAM_RW_FAIL: got 0x%08X expected 0x%08X} $scratch_got $scratch_expected]
    close $logfh; close_hw_manager; error "JTAG AXI scratch RAM R/W failed."
}
write_u32 $axi wr_scratch_clear $A_SCRATCH 0
vlog $logfh [format {PRE-FLIGHT PASS 2/3: AXI RAM R/W = 0x%08X} $scratch_got]

delete_txn_if_exists wr_burst_order
create_hw_axi_txn wr_burst_order $axi -type WRITE -address $A_BURST_TEST -len 4 -data {DDEEFF00_99AABBCC_55667788_11223344}
run_hw_axi [get_hw_axi_txns wr_burst_order]
delete_hw_axi_txn [get_hw_axi_txns wr_burst_order]
set burst_expected [list 0x11223344 0x55667788 0x99AABBCC 0xDDEEFF00]
set burst_ok 1
for {set j 0} {$j < 4} {incr j} {
    set addr [expr {0x7FE0 + $j * 4}]
    set got [read_u32_once $axi [format "rd_burst_%d" $j] [format %08X $addr]]
    set exp [lindex $burst_expected $j]
    if {$got != $exp} {
        set burst_ok 0
        vlog $logfh [format {BURST ORDER FAIL addr=0x%08X got=0x%08X expected=0x%08X} $addr $got $exp]
    }
}
if {!$burst_ok} {
    close $logfh; close_hw_manager; error "JTAG_BURST_ORDER_FAIL"
}
vlog $logfh "PRE-FLIGHT PASS 3/3: per-burst WORD reversal is exact."

set mf [open $manifest r]
fconfigure $mf -encoding utf-8
set manifest_lines [split [read $mf] "\n"]
close $mf

set csvfh [open $csvfile w]
fconfigure $csvfh -encoding utf-8
puts $csvfh "index,image,true_name,true_id,pred_name,pred_id,correct,logit0_q20,logit1_q20,logit0,logit1,inference_cycles,jtag_load_ms,fpga_inference_ms,jtag_end_to_end_ms,probe_stem,probe_s10,probe_s11,probe_s20,probe_s21,probe_s22,probe_s30,probe_s31,probe_head"
flush $csvfh

array set expected_probe {}
set pf [open $probe_golden r]
foreach pline [split [read $pf] "\n"] {
    if {[scan [string trim $pline] "%s %x" pname pvalue] == 2} { set expected_probe($pname) [expr {$pvalue & 0xFFFFFFFF}] }
}
close $pf

set prof_stem 0; set prof_s10 0; set prof_s11 0; set prof_s20 0
set prof_s21 0; set prof_s22 0; set prof_s30 0; set prof_s31 0; set prof_head 0

set total 0
set correct_count 0
foreach line [lrange $manifest_lines 1 end] {
    if {[string trim $line] eq ""} { continue }
    set cols [split $line "\t"]
    if {[llength $cols] < 6} { error "Bad manifest line: $line" }
    set idx [lindex $cols 0]
    set true_name [lindex $cols 1]
    set true_id [lindex $cols 2]
    set relpath [lindex $cols 3]
    set hexname [lindex $cols 4]
    set hexfile [file join $hexroot $hexname]
    if {![file exists $hexfile]} { error "Missing packed image: $hexfile" }

    set hf [open $hexfile r]
    set words {}
    while {[gets $hf w] >= 0} {
        set w [string trim $w]
        if {$w ne ""} { lappend words $w }
    }
    close $hf
    if {[llength $words] != 4096} { error "$hexname: expected 4096 words, got [llength $words]" }

    set t0 [clock milliseconds]

    # Proven transport rule: 16 bursts x 256 words; reverse WORD order inside each burst only.
    set wr_objs {}
    for {set burst 0} {$burst < 16} {incr burst} {
        set first [expr {$burst * 256}]
        set last  [expr {$first + 255}]
        set logical_words [lrange $words $first $last]
        set tx_words [lreverse $logical_words]
        set data [join $tx_words "_"]
        set addr [expr {$burst * 256 * 4}]
        set name [format "wr_%04d_%02d" $idx $burst]
        delete_txn_if_exists $name
        create_hw_axi_txn $name $axi -type WRITE -address [format %08X $addr] -len 256 -data $data
        lappend wr_objs [get_hw_axi_txns $name]
    }
    run_hw_axi -queue {*}$wr_objs
    foreach txn $wr_objs { delete_hw_axi_txn $txn }
    set t_load [clock milliseconds]

    write_u32 $axi [format "start_%04d" $idx] $A_CTRL $idx

    set deadline [expr {[clock milliseconds] + 120000}]
    set status 0
    while {1} {
        set status [u32_from_txn [get_hw_axi_txns rd_status]]
        if {$status == 3} { break }
        if {$status > 3} { error [format {Invalid STATUS=0x%08X at image %d} $status $idx] }
        if {[clock milliseconds] > $deadline} { error "Timeout waiting for FPGA result at image $idx; last STATUS=$status" }
        after 2
    }

    set pred_id [u32_from_txn [get_hw_axi_txns rd_class]]
    set logit0_u [u32_from_txn [get_hw_axi_txns rd_logit0]]
    set logit1_u [u32_from_txn [get_hw_axi_txns rd_logit1]]
    set cycles [u32_from_txn [get_hw_axi_txns rd_cycles]]
    set seq_echo [u32_from_txn [get_hw_axi_txns rd_seq]]
    set t1 [clock milliseconds]

    # Read the nine correctness signatures once on the first image.  These are
    # layer-output probes, not cycle counters.
    if {$idx == 1} {
        set prof_stem [u32_from_txn [get_hw_axi_txns rd_prof_stem]]
        set prof_s10  [u32_from_txn [get_hw_axi_txns rd_prof_s10]]
        set prof_s11  [u32_from_txn [get_hw_axi_txns rd_prof_s11]]
        set prof_s20  [u32_from_txn [get_hw_axi_txns rd_prof_s20]]
        set prof_s21  [u32_from_txn [get_hw_axi_txns rd_prof_s21]]
        set prof_s22  [u32_from_txn [get_hw_axi_txns rd_prof_s22]]
        set prof_s30  [u32_from_txn [get_hw_axi_txns rd_prof_s30]]
        set prof_s31  [u32_from_txn [get_hw_axi_txns rd_prof_s31]]
        set prof_head [u32_from_txn [get_hw_axi_txns rd_prof_head]]
        set probe_names {stem s10 s11 s20 s21 s22 s30 s31 head_logit0}
        set probe_vals [list $prof_stem $prof_s10 $prof_s11 $prof_s20 $prof_s21 $prof_s22 $prof_s30 $prof_s31 $prof_head]
        for {set pi 0} {$pi < 9} {incr pi} {
            set pn [lindex $probe_names $pi]; set pv [lindex $probe_vals $pi]
            if {![info exists expected_probe($pn)]} { error "Missing HLS golden probe: $pn" }
            vlog $logfh [format {LAYER PROBE %-9s FPGA=0x%08X HLS=0x%08X} $pn $pv $expected_probe($pn)]
            if {$pv != $expected_probe($pn)} { error [format {FIRST LAYER MISMATCH: %s FPGA=0x%08X HLS=0x%08X} $pn $pv $expected_probe($pn)] }
        }
    }

    if {$seq_echo != $idx} { error "Sequence echo mismatch: sent $idx got $seq_echo" }
    if {$pred_id != 0 && $pred_id != 1} { error "Invalid class id $pred_id at image $idx" }
    if {$cycles == 0} { error "Invalid zero inference cycle count at image $idx" }

    set logit0 $logit0_u
    set logit1 $logit1_u
    set pred_name [expr {$pred_id == 0 ? "DM" : "QR"}]
    set ok [expr {$pred_id == $true_id ? 1 : 0}]
    incr total
    if {$ok} { incr correct_count }

    set load_ms [expr {double($t_load - $t0)}]
    set fpga_ms [expr {double($cycles) / $CORE_CLOCK_HZ * 1000.0}]
    set e2e_ms [expr {double($t1 - $t0)}]
    set l0f [u32_to_float $logit0_u]
    set l1f [u32_to_float $logit1_u]
    if {(($logit0_u & 0x7F800000) == 0x7F800000) || (($logit1_u & 0x7F800000) == 0x7F800000)} {
        error [format {FP32 NaN/Inf logit at image %d: raw=(0x%08X,0x%08X); stopping early} $idx $logit0_u $logit1_u]
    }
    if {abs($l0f) > 100.0 || abs($l1f) > 100.0} {
        error [format {FP32 logit sanity failure at image %d: (%g,%g); stopping early} $idx $l0f $l1f]
    }
    set mark [expr {$ok ? "PASS" : "WRONG"}]

    puts $csvfh [join [list $idx [csvq $relpath] $true_name $true_id $pred_name $pred_id $ok $logit0 $logit1 \
        [format %.8f $l0f] [format %.8f $l1f] $cycles [format %.3f $load_ms] [format %.6f $fpga_ms] [format %.3f $e2e_ms] \
        $prof_stem $prof_s10 $prof_s11 $prof_s20 $prof_s21 $prof_s22 $prof_s30 $prof_s31 $prof_head] ","]
    flush $csvfh
    vlog $logfh [format {[%03d/802] %s -> %s %s | logits=(%+.6f,%+.6f) | FPGA %.6f ms | JTAG load %.1f ms | E2E %.1f ms} \
        $idx $true_name $pred_name $mark $l0f $l1f $fpga_ms $load_ms $e2e_ms]
}
close $csvfh

if {$total != $EXPECTED_TOTAL} {
    close $logfh; close_hw_manager; error "Incomplete run: total=$total expected=$EXPECTED_TOTAL"
}

set ptr [open $last_result_file w]
fconfigure $ptr -encoding utf-8
puts $ptr $outdir
close $ptr

vlog $logfh "============================================================"
vlog $logfh "JTAG 802 RUN FINISHED: correct=$correct_count / total=$total"
vlog $logfh "RAW RESULTS: $csvfile"
vlog $logfh "============================================================"
close $logfh
close_hw_manager
quit
