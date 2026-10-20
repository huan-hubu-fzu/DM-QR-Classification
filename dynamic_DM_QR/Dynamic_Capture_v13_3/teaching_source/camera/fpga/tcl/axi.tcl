# 【文件对应】runtime_source/camera/fpga/tcl/axi.tcl
# 【完整语句：原第1至12行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：addr】存储器或寄存器地址
# 【组成：-】减法或负号
# 【组成：address】工程地址信号或地址变量，用来选择存储位置或寄存器
# 【组成：%】取余
# 【组成：1】不带显式位宽的整数常量
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：DATA】承载信息的数据总线
# 【组成：if】条件判断
# 【组成：!】逻辑非
# 【组成：^】按位异或
# 【组成：0】不带显式位宽的整数常量
# 【组成：8】不带显式位宽的整数常量
# 【组成：Invalid】有效标志，表示同一时刻的数据或结果可以被使用
# 【组成：return】Python函数返回结果
# 【组成：&】按位与或归约与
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
# 【完整语句：原第13至18行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：addr】存储器或寄存器地址
# 【组成：-】减法或负号
# 【组成：address】工程地址信号或地址变量，用来选择存储位置或寄存器
# 【组成：%】取余
# 【组成：1】不带显式位宽的整数常量
# 【组成：data】承载信息的数据总线
proc write32 {addr value} {
    global axi
    create_hw_axi_txn camera_write $axi -type WRITE -address [format %08X $addr] -len 1 -data [format %08X $value]
    run_hw_axi [get_hw_axi_txns camera_write]
    delete_hw_axi_txn [get_hw_axi_txns camera_write]
}
# 【完整语句：原第19至21行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：return】Python函数返回结果
# 【组成：>=】大于等于比较
# 【组成：2147483648】不带显式位宽的整数常量
# 【组成：-】减法或负号
# 【组成：4294967296】不带显式位宽的整数常量
proc signed32 {v} {
    return [expr {$v >= 2147483648 ? $v-4294967296 : $v}]
}
# 【完整语句：原第22至36行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：if】条件判断
# 【组成：!=】不相等比较
# 【组成：4096】不带显式位宽的整数常量
# 【组成：!】逻辑非
# 【组成：-】减法或负号
# 【组成：^】按位异或
# 【组成：0】不带显式位宽的整数常量
# 【组成：8】不带显式位宽的整数常量
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：for】固定规则循环
# 【组成：16】不带显式位宽的整数常量
# 【组成：data】承载信息的数据总线
# 【组成：*】乘法
# 【组成：256】不带显式位宽的整数常量
# 【组成：+】加法
# 【组成：255】不带显式位宽的整数常量
# 【组成：address】工程地址信号或地址变量，用来选择存储位置或寄存器
# 【组成：%】取余
# 【组成：1024】不带显式位宽的整数常量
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
