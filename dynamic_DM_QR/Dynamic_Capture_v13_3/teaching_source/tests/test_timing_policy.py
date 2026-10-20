# 【文件对应】runtime_source/tests/test_timing_policy.py
# 【完整语句：原第1行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
"""Exercise the Tcl gate with stub timing values, without running Vivado."""
# 【完整语句：原第2行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：import】导入Python模块
import unittest
# 【完整语句：原第3行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：from】指定Python导入来源
# 【组成：import】导入Python模块
from pathlib import Path
# 【完整语句：原第4行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：import】导入Python模块
import tkinter

# 【完整语句：原第6行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
# 【组成：1】不带显式位宽的整数常量
# 【组成：/】除法
SCRIPT = Path(__file__).resolve().parents[1] / 'hardware/scripts/check_timing.tcl'


# 【完整语句：原第9行】
# 【整体作用】定义Python函数 evaluate，括号中列出调用参数，缩进部分是函数主体。
# 【为什么在这里这样写】把一项独立职责封装成可测试、可复用的接口，让主流程只表达调度顺序。
# 【组成：def】Python函数定义
# 【组成：evaluate】当前定义的函数、任务或类名称
# 【组成：setup】当前定义的函数、任务或类名称
# 【组成：hold】当前定义的函数、任务或类名称
def evaluate(setup, hold):
# 【完整语句：原第10行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
    interpreter = tkinter.Tcl()
# 【完整语句：原第11行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
# 【组成：return】Python函数返回结果
# 【组成：1】不带显式位宽的整数常量
    interpreter.eval('proc get_timing_paths {args} {return [lindex $args 1]}')
# 【完整语句：原第12行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
# 【组成：if】条件判断
# 【组成：return】Python函数返回结果
    interpreter.eval(f'proc get_property {{property path}} {{if {{$path eq "max"}} {{return {setup}}}; return {hold}}}')
# 【完整语句：原第13行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：.】端口名连接或对象成员访问
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：-】减法或负号
# 【组成：8】不带显式位宽的整数常量
    interpreter.eval(SCRIPT.read_text(encoding='utf-8'))


# 【完整语句：原第16行】
# 【整体作用】定义一个Python类，把一组相关数据和操作组织成对象。
# 【组成：class】Python类定义
# 【组成：TimingPolicy】当前定义的函数、任务或类名称
# 【组成：unittest】当前定义的函数、任务或类名称
# 【组成：.】端口名连接或对象成员访问
# 【组成：TestCase】当前定义的函数、任务或类名称
class TimingPolicy(unittest.TestCase):
# 【完整语句：原第17行】
# 【整体作用】定义Python函数 test_previous_log_positive_margin，括号中列出调用参数，缩进部分是函数主体。
# 【为什么在这里这样写】把一项独立职责封装成可测试、可复用的接口，让主流程只表达调度顺序。
# 【组成：def】Python函数定义
# 【组成：test_previous_log_positive_margin】当前定义的函数、任务或类名称
# 【组成：self】当前定义的函数、任务或类名称
    def test_previous_log_positive_margin(self):
# 【完整语句：原第18行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：0】不带显式位宽的整数常量
# 【组成：.】端口名连接或对象成员访问
# 【组成：125】不带显式位宽的整数常量
# 【组成：055】不带显式位宽的整数常量
        evaluate(0.125, 0.055)

# 【完整语句：原第20行】
# 【整体作用】定义Python函数 test_setup_violation_stops，括号中列出调用参数，缩进部分是函数主体。
# 【为什么在这里这样写】把一项独立职责封装成可测试、可复用的接口，让主流程只表达调度顺序。
# 【组成：def】Python函数定义
# 【组成：test_setup_violation_stops】当前定义的函数、任务或类名称
# 【组成：self】当前定义的函数、任务或类名称
    def test_setup_violation_stops(self):
# 【完整语句：原第21行】
# 【整体作用】在受管理的上下文中使用文件或外部资源，结束后自动释放。
# 【组成：.】端口名连接或对象成员访问
        with self.assertRaises(tkinter.TclError):
# 【完整语句：原第22行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：-】减法或负号
# 【组成：0】不带显式位宽的整数常量
# 【组成：.】端口名连接或对象成员访问
# 【组成：01】不带显式位宽的整数常量
# 【组成：1】不带显式位宽的整数常量
            evaluate(-0.01, 0.1)

# 【完整语句：原第24行】
# 【整体作用】定义Python函数 test_hold_violation_stops，括号中列出调用参数，缩进部分是函数主体。
# 【为什么在这里这样写】把一项独立职责封装成可测试、可复用的接口，让主流程只表达调度顺序。
# 【组成：def】Python函数定义
# 【组成：test_hold_violation_stops】当前定义的函数、任务或类名称
# 【组成：self】当前定义的函数、任务或类名称
    def test_hold_violation_stops(self):
# 【完整语句：原第25行】
# 【整体作用】在受管理的上下文中使用文件或外部资源，结束后自动释放。
# 【组成：.】端口名连接或对象成员访问
        with self.assertRaises(tkinter.TclError):
# 【完整语句：原第26行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：0】不带显式位宽的整数常量
# 【组成：.】端口名连接或对象成员访问
# 【组成：5】不带显式位宽的整数常量
# 【组成：-】减法或负号
# 【组成：01】不带显式位宽的整数常量
            evaluate(0.5, -0.01)


# 【完整语句：原第29行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：==】相等比较
if __name__ == '__main__':
# 【完整语句：原第30行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：.】端口名连接或对象成员访问
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：2】不带显式位宽的整数常量
    unittest.main(verbosity=2)
