# 【文件对应】runtime_source/hardware/scripts/preflight.py
# 【完整语句：原第1行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：-】减法或负号
# 【组成：.】端口名连接或对象成员访问
"""Fast standard-library preflight; never runs synthesis or inference."""
# 【完整语句：原第2行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：import】导入Python模块
import ast
# 【完整语句：原第3行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：from】指定Python导入来源
# 【组成：import】导入Python模块
from datetime import datetime
# 【完整语句：原第4行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：from】指定Python导入来源
# 【组成：import】导入Python模块
from pathlib import Path

# 【完整语句：原第6行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
# 【组成：2】不带显式位宽的整数常量
root = Path(__file__).resolve().parents[2]
# 【完整语句：原第7行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：/】除法
hardware = root / 'hardware'
# 【完整语句：原第8行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：ready】接收方已经准备好
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：/】除法
# 【组成：BOARD_READY】就绪标志，表示接收端当前能够接收数据
# 【组成：.】端口名连接或对象成员访问
ready = hardware / 'build/BOARD_READY.txt'
# 【完整语句：原第9行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：ready】接收方已经准备好
# 【组成：.】端口名连接或对象成员访问
if ready.exists():
# 【完整语句：原第10行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：/】除法
    archive = hardware / 'results/temporary'
# 【完整语句：原第11行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：.】端口名连接或对象成员访问
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：True】Python布尔真
    archive.mkdir(parents=True, exist_ok=True)
# 【完整语句：原第12行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：ready】接收方已经准备好
# 【组成：.】端口名连接或对象成员访问
# 【组成：/】除法
# 【组成：BOARD_READY_previous_】就绪标志，表示接收端当前能够接收数据
# 【组成：+】加法
# 【组成：%】取余
    ready.replace(archive / ('BOARD_READY_previous_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f') + '.txt'))
# 【完整语句：原第13行】
# 【整体作用】遍历一个序列，对每个元素执行相同处理。
# 【组成：for】固定规则循环
# 【组成：/】除法
# 【组成：.】端口名连接或对象成员访问
# 【组成：*】乘法
for path in (root / 'camera').rglob('*.py'):
# 【完整语句：原第14行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：.】端口名连接或对象成员访问
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：-】减法或负号
# 【组成：8】不带显式位宽的整数常量
    ast.parse(path.read_text(encoding='utf-8-sig'), filename=str(path))
# 【完整语句：原第15至16行】
# 【整体作用】遍历一个序列，对每个元素执行相同处理。
# 【组成：for】固定规则循环
for name in ('qr_run_match', 'qr_finder_locator', 'candidate_selector', 'dm_l_finder',
             'matrix_candidate_locator', 'texture_components', 'multiscale_matrix_locator'):
# 【完整语句：原第17行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：/】除法
# 【组成：+】加法
# 【组成：.】端口名连接或对象成员访问
    assert (hardware / 'rtl/locator' / (name + '.sv')).is_file(), name
# 【完整语句：原第18行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：/】除法
# 【组成：.】端口名连接或对象成员访问
top = (hardware / 'rtl/tiny_barcode_mk7325fa_jtag_top.sv').read_text()
# 【完整语句：原第19行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
# 【组成：qr_valid】有效标志，表示同一时刻的数据或结果可以被使用
# 【组成：qr_candidate_valid】有效标志，表示同一时刻的数据或结果可以被使用
assert '563B_4C31' in top and '.qr_valid(qr_candidate_valid)' in top
# 【完整语句：原第20行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：&&】逻辑与
assert 'texture_complete && dm_complete && qr_complete' in top
# 【完整语句：原第21行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：/】除法
# 【组成：.】端口名连接或对象成员访问
assert (hardware / 'model/fpga_mem').is_dir()
# 【完整语句：原第22行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
print('PASS: Python syntax, QR wiring tokens, V11 identity and source presence.')
# 【完整语句：原第23行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
print('This preflight is not RTL simulation or timing verification.')
