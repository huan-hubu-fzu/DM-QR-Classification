# 【文件对应】runtime_source/hardware/scripts/check_timing.tcl
# Actual setup and hold violations block delivery. Preferred margin is separate.
# 【完整语句：原第2行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：-】减法或负号
# 【组成：1】不带显式位宽的整数常量
# 【组成：nworst】复位相关信号或参数
set setup_paths [get_timing_paths -delay_type max -max_paths 1 -nworst 1]
# 【完整语句：原第3行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：-】减法或负号
# 【组成：1】不带显式位宽的整数常量
# 【组成：nworst】复位相关信号或参数
set hold_paths [get_timing_paths -delay_type min -max_paths 1 -nworst 1]
# 【完整语句：原第4至6行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：if】条件判断
# 【组成：==】相等比较
# 【组成：0】不带显式位宽的整数常量
# 【组成：||】逻辑或
# 【组成：/】除法
if {[llength $setup_paths] == 0 || [llength $hold_paths] == 0} {
    error "Missing setup/hold timing paths"
}
# 【完整语句：原第7行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：0】不带显式位宽的整数常量
set wns [get_property SLACK [lindex $setup_paths 0]]
# 【完整语句：原第8行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：0】不带显式位宽的整数常量
set whs [get_property SLACK [lindex $hold_paths 0]]
# 【完整语句：原第9行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：if】条件判断
# 【组成：0】不带显式位宽的整数常量
# 【组成：.】端口名连接或对象成员访问
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：ns】nanosecond，纳秒
if {$wns < 0.0} { error "Setup timing failed: WNS=$wns ns" }
# 【完整语句：原第10行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：if】条件判断
# 【组成：0】不带显式位宽的整数常量
# 【组成：.】端口名连接或对象成员访问
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：ns】nanosecond，纳秒
if {$whs < 0.0} { error "Hold timing failed: WHS=$whs ns" }
# 【完整语句：原第11行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：0】不带显式位宽的整数常量
# 【组成：.】端口名连接或对象成员访问
# 【组成：50】不带显式位宽的整数常量
set preferred_setup_margin_ns 0.50
# 【完整语句：原第12至14行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：if】条件判断
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：ns】nanosecond，纳秒
# 【组成：.】端口名连接或对象成员访问
if {$wns < $preferred_setup_margin_ns} {
    puts "WARNING: setup meets constraints, but WNS=$wns ns is below preferred $preferred_setup_margin_ns ns. More margin is recommended before production."
}
# 【完整语句：原第15行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：ns】nanosecond，纳秒
puts "TIMING CHECK: WNS=$wns ns WHS=$whs ns"
