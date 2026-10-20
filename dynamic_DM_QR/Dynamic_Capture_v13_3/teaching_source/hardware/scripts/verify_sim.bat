REM 【文件对应】runtime_source/hardware/scripts/verify_sim.bat
REM 【为什么有这个文件】按固定顺序编译并运行定位器与CNN的所有RTL仿真。
REM 【输入从哪里来】由完整流程BAT调用。
REM 【输出到哪里去】任何testbench失败都会返回非零错误码并停止后续实现。
REM 【会生成或使用什么】它组织仿真命令，本身不成为FPGA电路。
REM 【完整语句：原第1行】
REM 【整体作用】关闭批处理命令回显，使窗口主要显示流程信息。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：@】事件控制标记
@echo off
REM 【完整语句：原第2行】
REM 【整体作用】建立局部环境变量作用域，脚本结束时自动恢复。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
setlocal EnableExtensions
REM 【完整语句：原第3行】
REM 【整体作用】切换工作目录，使后续相对路径指向正确工程。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：/】除法
REM 【组成：%】取余
REM 【组成：.】端口名连接或对象成员访问
cd /d "%~dp0.."
REM 【完整语句：原第4行】
REM 【整体作用】定义或修改本批处理使用的环境变量。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：set】Tcl或批处理中的变量设置命令
REM 【组成：=】阻塞赋值或Python/Tcl赋值
REM 【组成：%】取余
set "VERSION_ROOT=%CD%"
REM 【完整语句：原第5行】
REM 【整体作用】定义或修改本批处理使用的环境变量。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：set】Tcl或批处理中的变量设置命令
REM 【组成：=】阻塞赋值或Python/Tcl赋值
set "VIVADO_BIN="
REM 【完整语句：原第6行】
REM 【整体作用】检查文件、变量或错误码，并据此选择流程。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：if】条件判断
REM 【组成：2019】不带显式位宽的整数常量
REM 【组成：.】端口名连接或对象成员访问
REM 【组成：2】不带显式位宽的整数常量
REM 【组成：set】Tcl或批处理中的变量设置命令
REM 【组成：=】阻塞赋值或Python/Tcl赋值
if exist "D:\Xilinx\Vivado\2019.2\bin" set "VIVADO_BIN=D:\Xilinx\Vivado\2019.2\bin"
REM 【完整语句：原第7行】
REM 【整体作用】检查文件、变量或错误码，并据此选择流程。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：if】条件判断
REM 【组成：2019】不带显式位宽的整数常量
REM 【组成：.】端口名连接或对象成员访问
REM 【组成：2】不带显式位宽的整数常量
REM 【组成：set】Tcl或批处理中的变量设置命令
REM 【组成：=】阻塞赋值或Python/Tcl赋值
if not defined VIVADO_BIN if exist "C:\Xilinx\Vivado\2019.2\bin" set "VIVADO_BIN=C:\Xilinx\Vivado\2019.2\bin"
REM 【完整语句：原第8行】
REM 【整体作用】检查文件、变量或错误码，并据此选择流程。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：if】条件判断
if not defined VIVADO_BIN goto :FAIL
REM 【完整语句：原第9行】
REM 【整体作用】检查文件、变量或错误码，并据此选择流程。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：if】条件判断
if not exist "results\logs" mkdir "results\logs"
REM 【完整语句：原第10行】
REM 【整体作用】定义或修改本批处理使用的环境变量。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：set】Tcl或批处理中的变量设置命令
REM 【组成：=】阻塞赋值或Python/Tcl赋值
REM 【组成：%】取余
set "SIM_WORK=%VERSION_ROOT%\results\temporary\sim_%RANDOM%_%RANDOM%"
REM 【完整语句：原第11行】
REM 【整体作用】执行这一条Windows批处理流程命令。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：%】取余
mkdir "%SIM_WORK%"
REM 【完整语句：原第12行】
REM 【整体作用】切换工作目录，使后续相对路径指向正确工程。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：/】除法
REM 【组成：%】取余
cd /d "%SIM_WORK%"
REM 【完整语句：原第13行】
REM 【整体作用】定义或修改本批处理使用的环境变量。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：set】Tcl或批处理中的变量设置命令
REM 【组成：=】阻塞赋值或Python/Tcl赋值
REM 【组成：%】取余
set "LR=%VERSION_ROOT%\rtl\locator"
REM 【完整语句：原第14行】
REM 【整体作用】定义或修改本批处理使用的环境变量。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：set】Tcl或批处理中的变量设置命令
REM 【组成：=】阻塞赋值或Python/Tcl赋值
REM 【组成：%】取余
set "TB=%VERSION_ROOT%\tb"
REM 【完整语句：原第15行】
REM 【整体作用】调用另一个批处理或程序，并在其结束后继续执行。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：%】取余
REM 【组成：.】端口名连接或对象成员访问
REM 【组成：-】减法或负号
call "%VIVADO_BIN%\xvlog.bat" -sv "%LR%\qr_run_match.sv" "%LR%\qr_finder_locator.sv" "%LR%\candidate_selector.sv" "%LR%\texture_components.sv" "%LR%\matrix_candidate_locator.sv" "%LR%\multiscale_matrix_locator.sv" "%LR%\dm_l_finder.sv" "%TB%\tb_qr_finder_locator.sv" "%TB%\tb_texture_components.sv" "%TB%\tb_matrix_candidate_locator.sv" "%TB%\tb_multiscale_matrix_locator.sv" "%TB%\tb_dm_l_finder.sv" -log "%VERSION_ROOT%\results\logs\xvlog_locators.log"
REM 【完整语句：原第16行】
REM 【整体作用】检查文件、变量或错误码，并据此选择流程。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：if】条件判断
REM 【组成：1】不带显式位宽的整数常量
if errorlevel 1 goto :FAIL
REM 【完整语句：原第17行】
REM 【整体作用】调用另一个批处理或程序，并在其结束后继续执行。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
call :RUN_TEST tb_qr_finder_locator qr_path "[QR PATH PASS]"
REM 【完整语句：原第18行】
REM 【整体作用】检查文件、变量或错误码，并据此选择流程。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：if】条件判断
REM 【组成：1】不带显式位宽的整数常量
if errorlevel 1 goto :FAIL
REM 【完整语句：原第19行】
REM 【整体作用】调用另一个批处理或程序，并在其结束后继续执行。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
call :RUN_TEST tb_texture_components components "[COMPONENT PASS]"
REM 【完整语句：原第20行】
REM 【整体作用】检查文件、变量或错误码，并据此选择流程。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：if】条件判断
REM 【组成：1】不带显式位宽的整数常量
if errorlevel 1 goto :FAIL
REM 【完整语句：原第21行】
REM 【整体作用】调用另一个批处理或程序，并在其结束后继续执行。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
call :RUN_TEST tb_matrix_candidate_locator matrix "[LOCATOR PASS] uniform background rejected"
REM 【完整语句：原第22行】
REM 【整体作用】检查文件、变量或错误码，并据此选择流程。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：if】条件判断
REM 【组成：1】不带显式位宽的整数常量
if errorlevel 1 goto :FAIL
REM 【完整语句：原第23行】
REM 【整体作用】调用另一个批处理或程序，并在其结束后继续执行。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
call :RUN_TEST tb_multiscale_matrix_locator multiscale "[MULTISCALE PASS]"
REM 【完整语句：原第24行】
REM 【整体作用】检查文件、变量或错误码，并据此选择流程。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：if】条件判断
REM 【组成：1】不带显式位宽的整数常量
if errorlevel 1 goto :FAIL
REM 【完整语句：原第25行】
REM 【整体作用】调用另一个批处理或程序，并在其结束后继续执行。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
call :RUN_TEST tb_dm_l_finder dm "[DM LOCATOR PASS] uniform background rejected"
REM 【完整语句：原第26行】
REM 【整体作用】检查文件、变量或错误码，并据此选择流程。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：if】条件判断
REM 【组成：1】不带显式位宽的整数常量
if errorlevel 1 goto :FAIL
REM 【完整语句：原第27行】
REM 【整体作用】执行这一条Windows批处理流程命令。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：.】端口名连接或对象成员访问
echo Locator regressions passed. Starting slower classifier comparison...
REM 【完整语句：原第28行】
REM 【整体作用】调用另一个批处理或程序，并在其结束后继续执行。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：%】取余
REM 【组成：.】端口名连接或对象成员访问
REM 【组成：-】减法或负号
REM 【组成：=】阻塞赋值或Python/Tcl赋值
REM 【组成：/】除法
call "%VIVADO_BIN%\xvlog.bat" -sv -d "TB_MEM_ROOT=\"%VERSION_ROOT:\=/%/model/fpga_mem/\"" "%TB%\tiny_barcode_v19_golden_core.sv" "%VERSION_ROOT%\rtl\tiny_barcode_int8_bnn_core.sv" "%TB%\tb_compare_v19_v20_layers.sv" -log "%VERSION_ROOT%\results\logs\xvlog_classifier.log"
REM 【完整语句：原第29行】
REM 【整体作用】检查文件、变量或错误码，并据此选择流程。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：if】条件判断
REM 【组成：1】不带显式位宽的整数常量
if errorlevel 1 goto :FAIL
REM 【完整语句：原第30行】
REM 【整体作用】调用另一个批处理或程序，并在其结束后继续执行。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
call :RUN_TEST tb_compare_v19_v20_layers classifier "[COMPARE PASS]"
REM 【完整语句：原第31行】
REM 【整体作用】检查文件、变量或错误码，并据此选择流程。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：if】条件判断
REM 【组成：1】不带显式位宽的整数常量
if errorlevel 1 goto :FAIL
REM 【完整语句：原第32行】
REM 【整体作用】执行这一条Windows批处理流程命令。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：.】端口名连接或对象成员访问
echo [PASS] V11 simulation checks finished.
REM 【完整语句：原第33行】
REM 【整体作用】执行这一条Windows批处理流程命令。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：/】除法
REM 【组成：0】不带显式位宽的整数常量
exit /b 0
REM 【完整语句：原第34行】
REM 【整体作用】执行这一条Windows批处理流程命令。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
:RUN_TEST
REM 【完整语句：原第35行】
REM 【整体作用】调用另一个批处理或程序，并在其结束后继续执行。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：%】取余
REM 【组成：.】端口名连接或对象成员访问
REM 【组成：-】减法或负号
REM 【组成：1】不带显式位宽的整数常量
REM 【组成：2】不带显式位宽的整数常量
call "%VIVADO_BIN%\xelab.bat" -debug typical %~1 -s v11_%~2 -log "%VERSION_ROOT%\results\logs\xelab_%~2.log"
REM 【完整语句：原第36行】
REM 【整体作用】检查文件、变量或错误码，并据此选择流程。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：if】条件判断
REM 【组成：1】不带显式位宽的整数常量
REM 【组成：/】除法
if errorlevel 1 exit /b 1
REM 【完整语句：原第37行】
REM 【整体作用】调用另一个批处理或程序，并在其结束后继续执行。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：%】取余
REM 【组成：.】端口名连接或对象成员访问
REM 【组成：2】不带显式位宽的整数常量
REM 【组成：-】减法或负号
call "%VIVADO_BIN%\xsim.bat" v11_%~2 -runall -log "%VERSION_ROOT%\results\logs\xsim_%~2.log"
REM 【完整语句：原第38行】
REM 【整体作用】检查文件、变量或错误码，并据此选择流程。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：if】条件判断
REM 【组成：1】不带显式位宽的整数常量
REM 【组成：/】除法
if errorlevel 1 exit /b 1
REM 【完整语句：原第39行】
REM 【整体作用】执行这一条Windows批处理流程命令。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：/】除法
REM 【组成：%】取余
REM 【组成：3】不带显式位宽的整数常量
REM 【组成：2】不带显式位宽的整数常量
REM 【组成：.】端口名连接或对象成员访问
findstr /L /C:"%~3" "%VERSION_ROOT%\results\logs\xsim_%~2.log" >nul
REM 【完整语句：原第40行】
REM 【整体作用】执行这一条Windows批处理流程命令。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：/】除法
REM 【组成：%】取余
exit /b %ERRORLEVEL%
REM 【完整语句：原第41行】
REM 【整体作用】执行这一条Windows批处理流程命令。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
:FAIL
REM 【完整语句：原第42行】
REM 【整体作用】执行这一条Windows批处理流程命令。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：/】除法
REM 【组成：.】端口名连接或对象成员访问
echo [FAIL] Simulation/preparation failed. See hardware\results\logs.
REM 【完整语句：原第43行】
REM 【整体作用】执行这一条Windows批处理流程命令。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：/】除法
REM 【组成：1】不带显式位宽的整数常量
exit /b 1
