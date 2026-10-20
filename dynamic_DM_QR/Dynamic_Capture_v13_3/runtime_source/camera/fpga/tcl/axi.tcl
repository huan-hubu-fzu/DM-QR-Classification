proc read32 {addr} {
    global axi
    create_hw_axi_txn camera_read $axi -type READ -address [format %08X $addr] -len 1
    set txn [get_hw_axi_txns camera_read]
    run_hw_axi $txn
    set raw [get_property DATA $txn]
    delete_hw_axi_txn $txn
    regsub -all {[_[:space:]]} $raw {} raw
    if {![regexp -nocase {^[0-9a-f]{8}$} $raw]} {error "Invalid AXI data: $raw"}
    scan $raw %x value
    return [expr {$value & 0xffffffff}]
}
proc write32 {addr value} {
    global axi
    create_hw_axi_txn camera_write $axi -type WRITE -address [format %08X $addr] -len 1 -data [format %08X $value]
    run_hw_axi [get_hw_axi_txns camera_write]
    delete_hw_axi_txn [get_hw_axi_txns camera_write]
}
proc signed32 {v} {
    return [expr {$v >= 2147483648 ? $v-4294967296 : $v}]
}
proc send_image {words} {
    global axi
    if {[llength $words] != 4096} {error "Expected 4096 words"}
    foreach w $words {
        if {![regexp -nocase {^[0-9a-f]{8}$} $w]} {error "Bad image word"}
    }
    set transactions {}
    for {set b 0} {$b < 16} {incr b} {
        set data [join [lreverse [lrange $words [expr {$b*256}] [expr {$b*256+255}]]] _]
        create_hw_axi_txn camera_b$b $axi -type WRITE -address [format %08X [expr {$b*1024}]] -len 256 -data $data
        lappend transactions [get_hw_axi_txns camera_b$b]
    }
    run_hw_axi -queue {*}$transactions
    foreach t $transactions {delete_hw_axi_txn $t}
}
