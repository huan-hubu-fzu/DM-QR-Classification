set root [file normalize [file dirname [info script]]]
source [file join $root axi.tcl]
set box $::env(CAMERA_MAILBOX)
proc retry_file {operation} {
    set deadline [expr {[clock milliseconds]+3000}]
    while {[catch {uplevel 1 $operation} result options]} {
        if {[clock milliseconds] >= $deadline} {return -options $options $result}
        after 20
    }
    return $result
}
proc publish {name text} {
    global box
    set f [open [file join $box "$name.tmp"] w]
    fconfigure $f -encoding utf-8
    puts $f $text
    close $f
    retry_file [list file rename -force [file join $box "$name.tmp"] [file join $box "$name.txt"]]
}
proc serve {} {
    global root box axi
    open_hw_manager
    connect_hw_server -allow_non_jtag
    open_hw_target
    set devices [get_hw_devices -quiet *xc7k325t*]
    if {[llength $devices] != 1} {error "Expected exactly one XC7K325T"}
    set dev [lindex $devices 0]
    current_hw_device $dev
    set base [file join $::env(CAMERA_HARDWARE) build bitstream tiny_barcode_v11_qr_dm_60m]
    foreach ext {bit ltx} {if {![file exists "$base.$ext"]} {error "Missing $base.$ext"}}
    set_property PROGRAM.FILE "$base.bit" $dev
    set_property PROBES.FILE "$base.ltx" $dev
    program_hw_devices $dev
    refresh_hw_device $dev
    set axes [get_hw_axis -quiet]
    if {[llength $axes] != 1} {error "Expected one JTAG AXI core"}
    set axi [lindex $axes 0]
    reset_hw_axi $axi
    after 300
    if {[read32 0x401C] != 0x563B4C31} {error "V11 QR/DM bitstream identity mismatch"}
    write32 0x7ffc 0xA55A3CC3
    if {[read32 0x7ffc] != 0xA55A3CC3} {error "Scratch readback failed"}
    create_hw_axi_txn camera_order $axi -type WRITE -address 00007FE0 -len 4 -data DDEEFF00_99AABBCC_55667788_11223344
    run_hw_axi [get_hw_axi_txns camera_order]
    delete_hw_axi_txn [get_hw_axi_txns camera_order]
    set i 0
    foreach expected {0x11223344 0x55667788 0x99AABBCC 0xDDEEFF00} {
        if {[read32 [expr {0x7fe0+4*$i}]] != $expected} {error "Burst order check failed"}
        incr i
    }
    publish ready OK
    while {![file exists [file join $box stop.txt]]} {
        set request [file join $box request.txt]
        if {![file exists $request]} {after 10; continue}
        set f [retry_file [list open $request r]]
        set rows [split [string trim [read $f]] \n]
        close $f
        retry_file [list file delete $request]
        set seq [lindex $rows 0]
        if {![string is integer -strict $seq] || $seq <= 0} {error "Bad sequence"}
        set t0 [clock milliseconds]
        send_image [lrange $rows 1 end]
        set loaded [clock milliseconds]
        write32 0x4000 $seq
        set deadline [expr {[clock milliseconds]+10000}]
        while {1} {
            set status [read32 0x4004]
            set echo [read32 0x4018]
            if {$status == 3 && $echo == $seq} {break}
            if {$status > 3} {error "Invalid FPGA status $status"}
            if {[file exists [file join $box stop.txt]]} {return}
            if {[clock milliseconds] > $deadline} {error "FPGA inference timeout"}
            after 2
        }
        set pred [read32 0x4008]
        set l0 [signed32 [read32 0x400c]]
        set l1 [signed32 [read32 0x4010]]
        set cycles [read32 0x4014]
        set x0 [read32 0x4060]; set y0 [read32 0x4064]
        set x1 [read32 0x4068]; set y1 [read32 0x406c]
        set score [read32 0x4070]
        set source [read32 0x4074]
        if {$pred > 2 || ($pred < 2 && $cycles == 0)} {error "Invalid inference result"}
        publish response "$seq $pred $l0 $l1 $cycles [expr {$loaded-$t0}] [expr {[clock milliseconds]-$t0}] $x0 $y0 $x1 $y1 $score $source"
    }
}
if {[catch {serve} message options]} {
    publish error $message
    puts stderr [dict get $options -errorinfo]
    catch {close_hw_manager}
    exit 1
}
catch {close_hw_manager}
exit 0
