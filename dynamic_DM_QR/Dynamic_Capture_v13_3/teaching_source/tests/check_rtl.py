# 【文件对应】runtime_source/tests/check_rtl.py
# 【完整语句：原第1行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
"""Optional offline SystemVerilog semantic check. No Vivado is launched.

# 【完整语句：原第3行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
Install pyslang into the chosen Python environment, or supply its parent path.
# 【完整语句：原第4行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
This checks compilation semantics, not synthesis, timing or board correctness.
# 【完整语句：原第5行】
# 【整体作用】执行这一条Python调用或流程控制语句。
"""
# 【完整语句：原第6行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：import】导入Python模块
import sys
# 【完整语句：原第7行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：from】指定Python导入来源
# 【组成：import】导入Python模块
from pathlib import Path

# 【完整语句：原第9行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：.】端口名连接或对象成员访问
# 【组成：1】不带显式位宽的整数常量
if len(sys.argv) > 1:
# 【完整语句：原第10行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
# 【组成：0】不带显式位宽的整数常量
# 【组成：1】不带显式位宽的整数常量
    sys.path.insert(0, sys.argv[1])
# 【完整语句：原第11行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：import】导入Python模块
import pyslang

# 【完整语句：原第13行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
# 【组成：1】不带显式位宽的整数常量
root = Path(__file__).resolve().parents[1]
# 【完整语句：原第14行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
compilation = pyslang.ast.Compilation()
# 【完整语句：原第15行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：/】除法
# 【组成：.】端口名连接或对象成员访问
# 【组成：*】乘法
sources = sorted((root / 'hardware/rtl/locator').glob('*.sv'))
# 【完整语句：原第16行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：+】加法
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：/】除法
# 【组成：.】端口名连接或对象成员访问
# 【组成：*】乘法
sources += sorted((root / 'hardware/tb').glob('tb_*locator.sv'))
# 【完整语句：原第17行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：+】加法
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：/】除法
# 【组成：.】端口名连接或对象成员访问
sources += [root / 'hardware/tb/tb_dm_l_finder.sv', root / 'hardware/tb/tb_texture_components.sv']
# 【完整语句：原第18行】
# 【整体作用】遍历一个序列，对每个元素执行相同处理。
# 【组成：for】固定规则循环
for source in sources:
# 【完整语句：原第19行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
    compilation.addSyntaxTree(pyslang.syntax.SyntaxTree.fromFile(str(source)))
# 【完整语句：原第20行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
diagnostics = compilation.getAllDiagnostics()
# 【完整语句：原第21行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：for】固定规则循环
# 【组成：if】条件判断
# 【组成：.】端口名连接或对象成员访问
errors = [d for d in diagnostics if d.isError()]
# 【完整语句：原第22行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
print(pyslang.DiagnosticEngine.reportAll(compilation.sourceManager, errors))
# 【完整语句：原第23行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：total】五段条纹长度相加得到的总长度
print(f'RTL semantic errors: {len(errors)}; total diagnostics: {len(diagnostics)}')
# 【完整语句：原第24行】
# 【整体作用】执行这一条Python调用或流程控制语句。
raise SystemExit(bool(errors))
