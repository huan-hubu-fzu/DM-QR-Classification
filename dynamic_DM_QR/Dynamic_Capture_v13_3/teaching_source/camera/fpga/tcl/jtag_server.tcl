# 【文件对应】runtime_source/camera/fpga/tcl/jtag_server.tcl
# 【完整语句：原第1行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
set root [file normalize [file dirname [info script]]]
# 【完整语句：原第2行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：.】端口名连接或对象成员访问
source [file join $root axi.tcl]
# 【完整语句：原第3行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
set box $::env(CAMERA_MAILBOX)
# 【完整语句：原第4至11行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：clock】时钟相关信号或参数
# 【组成：+】加法
# 【组成：3000】不带显式位宽的整数常量
# 【组成：1】不带显式位宽的整数常量
# 【组成：if】条件判断
# 【组成：>=】大于等于比较
# 【组成：return】Python函数返回结果
# 【组成：-】减法或负号
# 【组成：20】不带显式位宽的整数常量
proc retry_file {operation} {
    set deadline [expr {[clock milliseconds]+3000}]
    while {[catch {uplevel 1 $operation} result options]} {
        if {[clock milliseconds] >= $deadline} {return -options $options $result}
        after 20
    }
    return $result
}
# 【完整语句：原第12至19行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：.】端口名连接或对象成员访问
# 【组成：-】减法或负号
# 【组成：8】不带显式位宽的整数常量
proc publish {name text} {
    global box
    set f [open [file join $box "$name.tmp"] w]
    fconfigure $f -encoding utf-8
    puts $f $text
    close $f
    retry_file [list file rename -force [file join $box "$name.tmp"] [file join $box "$name.txt"]]
}
# 【完整语句：原第20至86行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：-】减法或负号
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：*】乘法
# 【组成：if】条件判断
# 【组成：!=】不相等比较
# 【组成：1】不带显式位宽的整数常量
# 【组成：0】不带显式位宽的整数常量
# 【组成：!】逻辑非
# 【组成：.】端口名连接或对象成员访问
# 【组成：reset_hw_axi】复位相关信号或参数
# 【组成：300】不带显式位宽的整数常量
# 【组成：/】除法
# 【组成：address】工程地址信号或地址变量，用来选择存储位置或寄存器
# 【组成：4】不带显式位宽的整数常量
# 【组成：data】承载信息的数据总线
# 【组成：+】加法
# 【组成：Burst】复位相关信号或参数
# 【组成：ready】接收方已经准备好
# 【组成：10】不带显式位宽的整数常量
# 【组成：integer】整数变量类型
# 【组成：||】逻辑或
# 【组成：<=】小于等于比较：左侧数值不大于右侧时结果为1
# 【组成：clock】时钟相关信号或参数
# 【组成：end】代码块结束
# 【组成：10000】不带显式位宽的整数常量
# 【组成：==】相等比较
# 【组成：3】不带显式位宽的整数常量
# 【组成：&&】逻辑与
# 【组成：Invalid】有效标志，表示同一时刻的数据或结果可以被使用
# 【组成：return】Python函数返回结果
# 【组成：2】不带显式位宽的整数常量
# 【组成：x0】区域左边界坐标
# 【组成：y0】区域上边界坐标
# 【组成：x1】区域右边界坐标
# 【组成：y1】区域下边界坐标
# 【组成：score】候选结果评分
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
# 【完整语句：原第87至92行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：if】条件判断
# 【组成：-】减法或负号
# 【组成：1】不带显式位宽的整数常量
if {[catch {serve} message options]} {
    publish error $message
    puts stderr [dict get $options -errorinfo]
    catch {close_hw_manager}
    exit 1
}
# 【完整语句：原第93行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
catch {close_hw_manager}
# 【完整语句：原第94行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：0】不带显式位宽的整数常量
exit 0
