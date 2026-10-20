# 【文件对应】runtime_source/camera/config.py
# 【完整语句：原第1行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：from】指定Python导入来源
# 【组成：import】导入Python模块
from pathlib import Path
# 【完整语句：原第2行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
CAMERA_ROOT=Path(__file__).resolve().parent
# 【完整语句：原第3行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
PROJECT_ROOT=CAMERA_ROOT.parent
# 【完整语句：原第4行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：/】除法
HARDWARE=PROJECT_ROOT/'hardware'
# 【完整语句：原第5行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：/】除法
RESULTS=CAMERA_ROOT/'results'
# 【完整语句：原第6行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：/】除法
# 【组成：.】端口名连接或对象成员访问
JTAG_SCRIPT=CAMERA_ROOT/'fpga'/'tcl'/'jtag_server.tcl'
# 【完整语句：原第7行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：0】不带显式位宽的整数常量
CAMERA_INDEX=0
# 【完整语句：原第8行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：640】不带显式位宽的整数常量
CAMERA_WIDTH=640
# 【完整语句：原第9行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：480】不带显式位宽的整数常量
CAMERA_HEIGHT=480
# 【完整语句：原第10行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：20】不带显式位宽的整数常量
# 【组成：.】端口名连接或对象成员访问
# 【组成：0】不带显式位宽的整数常量
REQUEST_TIMEOUT=20.0
# 【完整语句：原第11行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：180】不带显式位宽的整数常量
# 【组成：.】端口名连接或对象成员访问
# 【组成：0】不带显式位宽的整数常量
STARTUP_TIMEOUT=180.0
# 【完整语句：原第12行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：2019】不带显式位宽的整数常量
# 【组成：.】端口名连接或对象成员访问
# 【组成：2】不带显式位宽的整数常量
VIVADO=r'D:\Xilinx\Vivado\2019.2\bin\vivado.bat'
# 【完整语句：原第13行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：8】不带显式位宽的整数常量
FRAME_BUFFER_SIZE=8
# 【完整语句：原第14行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：1】不带显式位宽的整数常量
MAX_FRAME_ATTEMPTS=1
# 【完整语句：原第15行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：0】不带显式位宽的整数常量
# 【组成：.】端口名连接或对象成员访问
CAPTURE_INTERVAL=0.0
# A specialized finder proposal is strong enough for immediate acceptance.
# Generic texture needs a clear binary-classifier margin because the locked
# model has no trained background class.
# 【完整语句：原第19行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：1】不带显式位宽的整数常量
# 【组成：.】端口名连接或对象成员访问
# 【组成：50】不带显式位宽的整数常量
GENERIC_MIN_LOGIT_MARGIN=1.50
