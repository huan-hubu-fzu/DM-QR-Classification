# 【文件对应】runtime_source/hardware/scripts/build_fpga.tcl
# 【为什么有这个文件】自动创建Vivado工程、加入RTL和约束、生成IP、综合、布局布线并导出bitstream。
# 【输入从哪里来】由hardware/RUN_ALL_SIM_VIVADO_FPGA.bat调用。
# 【输出到哪里去】输出报告、Vivado工程和下载文件到build与results。
# 【会生成或使用什么】这是工具控制脚本，不生成模型计算逻辑。
# 【完整语句：原第1行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：.】端口名连接或对象成员访问
set version_root [file normalize [file join [file dirname [info script]] ".."]]
# 【完整语句：原第2行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
set workspace_root $version_root
# 【完整语句：原第3行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：-】减法或负号
# 【组成：2】不带显式位宽的整数常量
set part "xc7k325tffg900-2"
# 【完整语句：原第4行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
set project_name "v11_qr_dm_texture"
# 【完整语句：原第5行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
set build_root [file join $version_root "build"]
# 【完整语句：原第6行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
set project_dir [file join $build_root "vivado_project"]
# 【完整语句：原第7行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
set bit_dir [file join $build_root "bitstream"]
# 【完整语句：原第8行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
set report_dir [file join $version_root "results" "reports"]
# 【完整语句：原第9行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
set memroot [file normalize [file join $workspace_root "model" "fpga_mem"]]
# 【完整语句：原第10行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：.】端口名连接或对象成员访问
set core_file [file normalize [file join $version_root "rtl" "tiny_barcode_int8_bnn_core.sv"]]
# 【完整语句：原第11行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：.】端口名连接或对象成员访问
set top_file [file normalize [file join $version_root "rtl" "tiny_barcode_mk7325fa_jtag_top.sv"]]
# 【完整语句：原第12行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：.】端口名连接或对象成员访问
set locator_file [file normalize [file join $version_root "rtl" "locator" "matrix_candidate_locator.sv"]]
# 【完整语句：原第13行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：.】端口名连接或对象成员访问
set dm_locator_file [file normalize [file join $version_root "rtl" "locator" "dm_l_finder.sv"]]
# 【完整语句：原第14行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：.】端口名连接或对象成员访问
set selector_file [file normalize [file join $version_root "rtl" "locator" "candidate_selector.sv"]]
# 【完整语句：原第15行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：.】端口名连接或对象成员访问
set component_file [file join $version_root rtl locator texture_components.sv]
# 【完整语句：原第16行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：.】端口名连接或对象成员访问
set multiscale_file [file join $version_root rtl locator multiscale_matrix_locator.sv]
# 【完整语句：原第17行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：.】端口名连接或对象成员访问
set qr_file [file join $version_root rtl locator qr_finder_locator.sv]
# 【完整语句：原第18行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：.】端口名连接或对象成员访问
set qr_ratio_file [file join $version_root rtl locator qr_run_match.sv]
# 【完整语句：原第19行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：.】端口名连接或对象成员访问
set xdc_file [file normalize [file join $workspace_root "constraints" "mk7325fa_jtag_locked.xdc"]]

# 【完整语句：原第21行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
catch {close_project}
# 【完整语句：原第22行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：if】条件判断
# 【组成：-】减法或负号
if {[file exists $build_root]} { file delete -force $build_root }
# 【完整语句：原第23行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
foreach d [list $project_dir $bit_dir $report_dir] { file mkdir $d }
# 【完整语句：原第24至26行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：if】条件判断
# 【组成：!】逻辑非
foreach f [list $core_file $locator_file $dm_locator_file $selector_file $component_file $multiscale_file $qr_file $qr_ratio_file $top_file $xdc_file] {
    if {![file exists $f]} { error "Required file not found: $f" }
}

# 【完整语句：原第28行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：/】除法
# 【组成：60】不带显式位宽的整数常量
puts "V11 explicit QR / DM / texture locator with V25 classifier: 60 MHz, $part"
# 【完整语句：原第29行】
# 【整体作用】创建Vivado工程，并指定工程位置和目标器件。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：-】减法或负号
create_project -force $project_name $project_dir -part $part
# 【完整语句：原第30行】
# 【整体作用】读取或设置引脚、电气标准、时钟与时序约束。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
set_property target_language Verilog [current_project]
# 【完整语句：原第31行】
# 【整体作用】读取或设置引脚、电气标准、时钟与时序约束。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
set_property simulator_language Mixed [current_project]
# 【完整语句：原第32行】
# 【整体作用】把指定RTL源码加入Vivado设计。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：-】减法或负号
add_files -fileset sources_1 [list $core_file $locator_file $dm_locator_file $selector_file $component_file $multiscale_file $qr_file $qr_ratio_file $top_file]
# 【完整语句：原第33行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
foreach f [list $core_file $locator_file $dm_locator_file $selector_file $component_file $multiscale_file $qr_file $qr_ratio_file $top_file] { set_property file_type SystemVerilog [get_files $f] }
# 【完整语句：原第34行】
# 【整体作用】读取或设置引脚、电气标准、时钟与时序约束。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
set_property top tiny_barcode_mk7325fa_jtag_top [get_filesets sources_1]
# 【完整语句：原第35行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：/】除法
set mem_define "TB_MEM_ROOT=\"$memroot/\""
# 【完整语句：原第36行】
# 【整体作用】读取或设置引脚、电气标准、时钟与时序约束。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
set_property verilog_define [list $mem_define] [get_filesets sources_1]
# 【完整语句：原第37行】
# 【整体作用】把指定RTL源码加入Vivado设计。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：-】减法或负号
add_files -fileset constrs_1 $xdc_file
# 【完整语句：原第38行】
# 【整体作用】读取或设置引脚、电气标准、时钟与时序约束。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
set_property target_constrs_file $xdc_file [get_filesets constrs_1]

# 【完整语句：原第40行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：-】减法或负号
# 【组成：.】端口名连接或对象成员访问
create_ip -name jtag_axi -vendor xilinx.com -library ip -module_name jtag_axi_0
# 【完整语句：原第41行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：.】端口名连接或对象成员访问
# 【组成：16】不带显式位宽的整数常量
catch {set_property CONFIG.WR_TXN_QUEUE_LENGTH {16} [get_ips jtag_axi_0]}
# 【完整语句：原第42行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：.】端口名连接或对象成员访问
# 【组成：16】不带显式位宽的整数常量
catch {set_property CONFIG.RD_TXN_QUEUE_LENGTH {16} [get_ips jtag_axi_0]}
# 【完整语句：原第43行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：.】端口名连接或对象成员访问
# 【组成：M_AXI_ADDR_WIDTH】工程地址信号或地址变量，用来选择存储位置或寄存器
# 【组成：32】不带显式位宽的整数常量
catch {set_property CONFIG.M_AXI_ADDR_WIDTH {32} [get_ips jtag_axi_0]}
# 【完整语句：原第44行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：.】端口名连接或对象成员访问
# 【组成：M_AXI_DATA_WIDTH】工程数据总线或数据变量
# 【组成：32】不带显式位宽的整数常量
catch {set_property CONFIG.M_AXI_DATA_WIDTH {32} [get_ips jtag_axi_0]}
# 【完整语句：原第45行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：.】端口名连接或对象成员访问
# 【组成：1】不带显式位宽的整数常量
catch {set_property CONFIG.M_AXI_ID_WIDTH {1} [get_ips jtag_axi_0]}
# 【完整语句：原第46行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
generate_target all [get_ips jtag_axi_0]
# 【完整语句：原第47行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：-】减法或负号
# 【组成：.】端口名连接或对象成员访问
create_ip -name axi_bram_ctrl -vendor xilinx.com -library ip -module_name axi_bram_ctrl_0
# 【完整语句：原第48行】
# 【整体作用】读取或设置引脚、电气标准、时钟与时序约束。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：-】减法或负号
# 【组成：.】端口名连接或对象成员访问
# 【组成：DATA_WIDTH】工程数据总线或数据变量
# 【组成：32】不带显式位宽的整数常量
# 【组成：1】不带显式位宽的整数常量
# 【组成：8192】不带显式位宽的整数常量
set_property -dict [list CONFIG.DATA_WIDTH {32} CONFIG.ID_WIDTH {1} CONFIG.MEM_DEPTH {8192} CONFIG.PROTOCOL {AXI4} CONFIG.SINGLE_PORT_BRAM {1} CONFIG.BMG_INSTANCE {EXTERNAL} CONFIG.READ_LATENCY {1}] [get_ips axi_bram_ctrl_0]
# 【完整语句：原第49行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
generate_target all [get_ips axi_bram_ctrl_0]
# 【完整语句：原第50行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：-】减法或负号
update_compile_order -fileset sources_1

# 【完整语句：原第52行】
# 【整体作用】启动或等待Vivado综合、实现任务。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：-】减法或负号
# 【组成：4】不带显式位宽的整数常量
launch_runs synth_1 -jobs 4
# 【完整语句：原第53行】
# 【整体作用】启动或等待Vivado综合、实现任务。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
wait_on_run synth_1
# 【完整语句：原第54行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
set synth_status [get_property STATUS [get_runs synth_1]]
# 【完整语句：原第55行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：if】条件判断
# 【组成：first】复位相关信号或参数
# 【组成：0】不带显式位宽的整数常量
if {[string first "Complete" $synth_status] < 0} { error "Synthesis failed: $synth_status" }
# 【完整语句：原第56行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
open_run synth_1
# 【完整语句：原第57行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：-】减法或负号
# 【组成：.】端口名连接或对象成员访问
report_utilization -file [file join $report_dir "utilization_synth.rpt"]
# 【完整语句：原第58行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：-】减法或负号
# 【组成：.】端口名连接或对象成员访问
report_timing_summary -report_unconstrained -file [file join $report_dir "timing_synth.rpt"]
# 【完整语句：原第59行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：-】减法或负号
# 【组成：.】端口名连接或对象成员访问
report_drc -file [file join $report_dir "drc_synth.rpt"]
# 【完整语句：原第60行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
close_design

# 【完整语句：原第62行】
# 【整体作用】读取或设置引脚、电气标准、时钟与时序约束。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
set_property strategy Performance_ExplorePostRoutePhysOpt [get_runs impl_1]
# 【完整语句：原第63行】
# 【整体作用】启动或等待Vivado综合、实现任务。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：-】减法或负号
# 【组成：4】不带显式位宽的整数常量
launch_runs impl_1 -to_step write_bitstream -jobs 4
# 【完整语句：原第64行】
# 【整体作用】启动或等待Vivado综合、实现任务。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
wait_on_run impl_1
# 【完整语句：原第65行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
set impl_status [get_property STATUS [get_runs impl_1]]
# 【完整语句：原第66行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：if】条件判断
# 【组成：first】复位相关信号或参数
# 【组成：0】不带显式位宽的整数常量
if {[string first "Complete" $impl_status] < 0} { error "Implementation failed: $impl_status" }
# 【完整语句：原第67行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
open_run impl_1
# 【完整语句：原第68行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：-】减法或负号
# 【组成：.】端口名连接或对象成员访问
report_utilization -file [file join $report_dir "utilization_routed.rpt"]
# 【完整语句：原第69行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：-】减法或负号
# 【组成：.】端口名连接或对象成员访问
report_timing_summary -report_unconstrained -file [file join $report_dir "timing_routed.rpt"]
# 【完整语句：原第70行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：-】减法或负号
# 【组成：.】端口名连接或对象成员访问
report_drc -file [file join $report_dir "drc_routed.rpt"]
# 【完整语句：原第71行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：.】端口名连接或对象成员访问
source [file join $version_root scripts check_timing.tcl]
# 【完整语句：原第72行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：-】减法或负号
set util_text [report_utilization -return_string]
# 【完整语句：原第73行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：if】条件判断
# 【组成：!】逻辑非
# 【组成：|】按位或或归约或
# 【组成：+】加法
# 【组成：0】不带显式位宽的整数常量
# 【组成：-】减法或负号
# 【组成：9】不带显式位宽的整数常量
if {![regexp {\| Slice LUTs\s+\|\s+([0-9]+)} $util_text -> used_lut]} { error "Could not read Slice LUT count" }
# 【完整语句：原第74行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：if】条件判断
# 【组成：!】逻辑非
# 【组成：|】按位或或归约或
# 【组成：+】加法
# 【组成：0】不带显式位宽的整数常量
# 【组成：-】减法或负号
# 【组成：9】不带显式位宽的整数常量
# 【组成：.】端口名连接或对象成员访问
if {![regexp {\| Block RAM Tile\s+\|\s+([0-9.]+)} $util_text -> used_bram]} { error "Could not read Block RAM count" }
# 【完整语句：原第75行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：if】条件判断
# 【组成：!】逻辑非
# 【组成：|】按位或或归约或
# 【组成：+】加法
# 【组成：0】不带显式位宽的整数常量
# 【组成：-】减法或负号
# 【组成：9】不带显式位宽的整数常量
if {![regexp {\| DSPs\s+\|\s+([0-9]+)} $util_text -> used_dsp]} { error "Could not read DSP count" }
# 【完整语句：原第76行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：203800】不带显式位宽的整数常量
set available_lut 203800
# 【完整语句：原第77行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：445】不带显式位宽的整数常量
set available_bram 445
# 【完整语句：原第78行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：840】不带显式位宽的整数常量
set available_dsp 840
# 【完整语句：原第79至81行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：if】条件判断
# 【组成：||】逻辑或
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：/】除法
if {$used_lut > $available_lut || $used_bram > $available_bram || $used_dsp > $available_dsp} {
    error "Device capacity exceeded: LUT=$used_lut/$available_lut BRAM=$used_bram/$available_bram DSP=$used_dsp/$available_dsp"
}
# 【完整语句：原第82行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：if】条件判断
# 【组成：400】不带显式位宽的整数常量
# 【组成：/】除法
if {$used_bram > 400} { puts "WARNING: BRAM usage $used_bram/$available_bram leaves limited growth margin" }

# 【完整语句：原第84行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：.】端口名连接或对象成员访问
set built_bit [file join $project_dir "${project_name}.runs" "impl_1" "tiny_barcode_mk7325fa_jtag_top.bit"]
# 【完整语句：原第85行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：if】条件判断
# 【组成：!】逻辑非
if {![file exists $built_bit]} { error "Bitstream not found: $built_bit" }
# 【完整语句：原第86行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：.】端口名连接或对象成员访问
set out_bit [file join $bit_dir "tiny_barcode_v11_qr_dm_60m.bit"]
# 【完整语句：原第87行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：.】端口名连接或对象成员访问
set out_ltx [file join $bit_dir "tiny_barcode_v11_qr_dm_60m.ltx"]
# 【完整语句：原第88行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：-】减法或负号
file copy -force $built_bit $out_bit
# 【完整语句：原第89行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：-】减法或负号
write_debug_probes -force $out_ltx
# 【完整语句：原第90行】
# 【整体作用】给Tcl变量赋值，后续使用美元符号读取。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：BOARD_READY】就绪标志，表示接收端当前能够接收数据
# 【组成：.】端口名连接或对象成员访问
set fh [open [file join $build_root "BOARD_READY.txt"] w]
# 【完整语句：原第91行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：=】阻塞赋值或Python/Tcl赋值
puts $fh "version=V11_QR_DM_TEXTURE_60M"
# 【完整语句：原第92行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：=】阻塞赋值或Python/Tcl赋值
puts $fh "version_magic=0x563B4C31"
# 【完整语句：原第93行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：=】阻塞赋值或Python/Tcl赋值
puts $fh "part=$part"
# 【完整语句：原第94行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：core_clock_hz】时钟相关信号或参数
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：60000000】不带显式位宽的整数常量
puts $fh "core_clock_hz=60000000"
# 【完整语句：原第95行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：=】阻塞赋值或Python/Tcl赋值
puts $fh "routed_wns_ns=$wns"
# 【完整语句：原第96行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：=】阻塞赋值或Python/Tcl赋值
puts $fh "routed_whs_ns=$whs"
# 【完整语句：原第97行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：=】阻塞赋值或Python/Tcl赋值
puts $fh "preferred_setup_margin_ns=$preferred_setup_margin_ns"
# 【完整语句：原第98行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：=】阻塞赋值或Python/Tcl赋值
puts $fh "lut=$used_lut bram=$used_bram dsp=$used_dsp"
# 【完整语句：原第99行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：=】阻塞赋值或Python/Tcl赋值
puts $fh "bitstream=$out_bit"
# 【完整语句：原第100行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
close $fh
# 【完整语句：原第101行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：ns】nanosecond，纳秒
puts "BUILD PASS: BIT=$out_bit WNS=$wns ns"
# 【完整语句：原第102行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
close_project
# 【完整语句：原第103行】
# 【整体作用】执行这一条Tcl、XDC或Vivado控制命令。
# 【为什么在这里这样写】这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。
quit
