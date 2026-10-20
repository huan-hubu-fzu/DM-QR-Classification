REM 【文件对应】runtime_source/hardware/RUN_ALL_SIM_VIVADO_FPGA.bat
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
cd /d "%~dp0"
REM 【完整语句：原第4行】
REM 【整体作用】定义或修改本批处理使用的环境变量。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：set】Tcl或批处理中的变量设置命令
REM 【组成：=】阻塞赋值或Python/Tcl赋值
set "PYEXE=python"
REM 【完整语句：原第5行】
REM 【整体作用】检查文件、变量或错误码，并据此选择流程。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：if】条件判断
REM 【组成：.】端口名连接或对象成员访问
REM 【组成：set】Tcl或批处理中的变量设置命令
REM 【组成：=】阻塞赋值或Python/Tcl赋值
if exist "D:\anaconda\envs\shixi\python.exe" set "PYEXE=D:\anaconda\envs\shixi\python.exe"
REM 【完整语句：原第6行】
REM 【整体作用】定义或修改本批处理使用的环境变量。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：set】Tcl或批处理中的变量设置命令
REM 【组成：=】阻塞赋值或Python/Tcl赋值
set "VIVADO="
REM 【完整语句：原第7行】
REM 【整体作用】检查文件、变量或错误码，并据此选择流程。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：if】条件判断
REM 【组成：2019】不带显式位宽的整数常量
REM 【组成：.】端口名连接或对象成员访问
REM 【组成：2】不带显式位宽的整数常量
REM 【组成：set】Tcl或批处理中的变量设置命令
REM 【组成：=】阻塞赋值或Python/Tcl赋值
if exist "D:\Xilinx\Vivado\2019.2\bin\vivado.bat" set "VIVADO=D:\Xilinx\Vivado\2019.2\bin\vivado.bat"
REM 【完整语句：原第8行】
REM 【整体作用】检查文件、变量或错误码，并据此选择流程。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：if】条件判断
REM 【组成：2019】不带显式位宽的整数常量
REM 【组成：.】端口名连接或对象成员访问
REM 【组成：2】不带显式位宽的整数常量
REM 【组成：set】Tcl或批处理中的变量设置命令
REM 【组成：=】阻塞赋值或Python/Tcl赋值
if not defined VIVADO if exist "C:\Xilinx\Vivado\2019.2\bin\vivado.bat" set "VIVADO=C:\Xilinx\Vivado\2019.2\bin\vivado.bat"
REM 【完整语句：原第9行】
REM 【整体作用】检查文件、变量或错误码，并据此选择流程。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：if】条件判断
if not defined VIVADO goto :NO_VIVADO
REM 【完整语句：原第10行】
REM 【整体作用】检查文件、变量或错误码，并据此选择流程。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：if】条件判断
if not exist "results\logs" mkdir "results\logs"
REM 【完整语句：原第11行】
REM 【整体作用】执行这一条Windows批处理流程命令。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：==】相等比较
echo ============================================================
REM 【完整语句：原第12行】
REM 【整体作用】执行这一条Windows批处理流程命令。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：-】减法或负号
REM 【组成：+】加法
REM 【组成：60】不带显式位宽的整数常量
echo V13 TEACHING EDITION - QR + DM + TEXTURE - 60 MHz
REM 【完整语句：原第13行】
REM 【整体作用】执行这一条Windows批处理流程命令。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：1】不带显式位宽的整数常量
REM 【组成：/】除法
REM 【组成：3】不带显式位宽的整数常量
REM 【组成：invalidation】有效标志，表示同一时刻的数据或结果可以被使用
echo [1/3] Source preflight and old readiness invalidation
REM 【完整语句：原第14行】
REM 【整体作用】执行这一条Windows批处理流程命令。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：%】取余
REM 【组成：.】端口名连接或对象成员访问
REM 【组成：2】不带显式位宽的整数常量
REM 【组成：&】按位与或归约与
REM 【组成：1】不带显式位宽的整数常量
"%PYEXE%" "scripts\preflight.py" >"results\logs\preflight.log" 2>&1
REM 【完整语句：原第15行】
REM 【整体作用】检查文件、变量或错误码，并据此选择流程。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：if】条件判断
REM 【组成：1】不带显式位宽的整数常量
if errorlevel 1 goto :FAIL
REM 【完整语句：原第16行】
REM 【整体作用】执行这一条Windows批处理流程命令。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：2】不带显式位宽的整数常量
REM 【组成：/】除法
REM 【组成：3】不带显式位宽的整数常量
REM 【组成：-】减法或负号
echo [2/3] Locator regressions then locked-classifier RTL simulation
REM 【完整语句：原第17行】
REM 【整体作用】调用另一个批处理或程序，并在其结束后继续执行。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：.】端口名连接或对象成员访问
call "scripts\verify_sim.bat"
REM 【完整语句：原第18行】
REM 【整体作用】检查文件、变量或错误码，并据此选择流程。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：if】条件判断
REM 【组成：1】不带显式位宽的整数常量
if errorlevel 1 goto :FAIL
REM 【完整语句：原第19行】
REM 【整体作用】切换工作目录，使后续相对路径指向正确工程。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：/】除法
REM 【组成：%】取余
cd /d "%~dp0"
REM 【完整语句：原第20行】
REM 【整体作用】执行这一条Windows批处理流程命令。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：3】不带显式位宽的整数常量
REM 【组成：/】除法
echo [3/3] Vivado synthesis, route, setup/hold checks and bitstream
REM 【完整语句：原第21行】
REM 【整体作用】调用另一个批处理或程序，并在其结束后继续执行。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：%】取余
REM 【组成：-】减法或负号
REM 【组成：.】端口名连接或对象成员访问
call "%VIVADO%" -mode batch -source "scripts\build_fpga.tcl" -log "results\logs\vivado_build.log" -journal "results\logs\vivado_build.jou"
REM 【完整语句：原第22行】
REM 【整体作用】检查文件、变量或错误码，并据此选择流程。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：if】条件判断
REM 【组成：1】不带显式位宽的整数常量
if errorlevel 1 goto :FAIL
REM 【完整语句：原第23行】
REM 【整体作用】检查文件、变量或错误码，并据此选择流程。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：if】条件判断
REM 【组成：BOARD_READY】就绪标志，表示接收端当前能够接收数据
REM 【组成：.】端口名连接或对象成员访问
if not exist "build\BOARD_READY.txt" goto :FAIL
REM 【完整语句：原第24行】
REM 【整体作用】执行这一条Windows批处理流程命令。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：.】端口名连接或对象成员访问
echo [PASS] Build complete. The root BAT now starts the camera and programs FPGA.
REM 【完整语句：原第25行】
REM 【整体作用】执行这一条Windows批处理流程命令。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：/】除法
REM 【组成：0】不带显式位宽的整数常量
exit /b 0
REM 【完整语句：原第26行】
REM 【整体作用】执行这一条Windows批处理流程命令。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
:NO_VIVADO
REM 【完整语句：原第27行】
REM 【整体作用】执行这一条Windows批处理流程命令。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：2019】不带显式位宽的整数常量
REM 【组成：.】端口名连接或对象成员访问
REM 【组成：2】不带显式位宽的整数常量
echo [FAIL] Vivado 2019.2 not found in D:\Xilinx or C:\Xilinx.
REM 【完整语句：原第28行】
REM 【整体作用】执行这一条Windows批处理流程命令。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
:FAIL
REM 【完整语句：原第29行】
REM 【整体作用】执行这一条Windows批处理流程命令。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：.】端口名连接或对象成员访问
echo [FAIL] Stopped. Read hardware\results\logs. No old bitstream is accepted.
REM 【完整语句：原第30行】
REM 【整体作用】执行这一条Windows批处理流程命令。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
pause
REM 【完整语句：原第31行】
REM 【整体作用】执行这一条Windows批处理流程命令。
REM 【为什么在这里这样写】把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。
REM 【组成：/】除法
REM 【组成：1】不带显式位宽的整数常量
exit /b 1
