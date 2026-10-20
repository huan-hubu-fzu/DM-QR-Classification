# 【文件对应】runtime_source/camera/runtime/startup.py
# 【完整语句：原第1行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：-】减法或负号
# 【组成：.】端口名连接或对象成员访问
"""Terminal-only readiness gate, before acquiring the webcam."""
# 【完整语句：原第2行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：import】导入Python模块
import queue
# 【完整语句：原第3行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：import】导入Python模块
import time
# 【完整语句：原第4行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：from】指定Python导入来源
# 【组成：.】端口名连接或对象成员访问
# 【组成：import】导入Python模块
from camera.config import STARTUP_TIMEOUT

# 【完整语句：原第6行】
# 【整体作用】定义Python函数 await_ready，括号中列出调用参数，缩进部分是函数主体。
# 【为什么在这里这样写】把一项独立职责封装成可测试、可复用的接口，让主流程只表达调度顺序。
# 【组成：def】Python函数定义
# 【组成：await_ready】当前定义的函数、任务或类名称
# 【组成：replies】当前定义的函数、任务或类名称
# 【组成：thread】当前定义的函数、任务或类名称
def await_ready(replies, thread):
# 【完整语句：原第7行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：start】启动请求信号
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
    start = time.monotonic()
# 【完整语句：原第8行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：start】启动请求信号
    next_report = start
# 【完整语句：原第9行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：1】不带显式位宽的整数常量
# 【组成：/】除法
# 【组成：2】不带显式位宽的整数常量
# 【组成：.】端口名连接或对象成员访问
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：True】Python布尔真
    print('[1/2] Connecting/programming FPGA and checking JTAG. Camera opens after success.', flush=True)
# 【完整语句：原第10行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：True】Python布尔真
    while True:
# 【完整语句：原第11行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
        now = time.monotonic()
# 【完整语句：原第12行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：>=】大于等于比较
        if now >= next_report:
# 【完整语句：原第13行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：.】端口名连接或对象成员访问
# 【组成：-】减法或负号
# 【组成：start】启动请求信号
# 【组成：/】除法
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：True】Python布尔真
            print(f'  Initializing FPGA... {now-start:.0f}s (details: session/vivado.log)', flush=True)
# 【完整语句：原第14行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：+】加法
# 【组成：5】不带显式位宽的整数常量
            next_report = now + 5
# 【完整语句：原第15行】
# 【整体作用】执行这一条Python调用或流程控制语句。
        try:
# 【完整语句：原第16行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：data】承载信息的数据总线
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
# 【组成：0】不带显式位宽的整数常量
# 【组成：2】不带显式位宽的整数常量
            kind,data = replies.get(timeout=0.2)
# 【完整语句：原第17行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
        except queue.Empty:
# 【完整语句：原第18行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：.】端口名连接或对象成员访问
            if not thread.is_alive():
# 【完整语句：原第19行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
                raise RuntimeError('FPGA worker exited during initialization. See session logs.')
# 【完整语句：原第20行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：.】端口名连接或对象成员访问
# 【组成：-】减法或负号
# 【组成：start】启动请求信号
# 【组成：+】加法
# 【组成：10】不带显式位宽的整数常量
            if time.monotonic()-start > STARTUP_TIMEOUT+10:
# 【完整语句：原第21行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
                raise TimeoutError('FPGA initialization timed out. Camera was not opened.')
# 【完整语句：原第22行】
# 【整体作用】执行这一条Python调用或流程控制语句。
            continue
# 【完整语句：原第23行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：==】相等比较
# 【组成：ready】接收方已经准备好
        if kind == 'ready':
# 【完整语句：原第24行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
# 【组成：-】减法或负号
# 【组成：start】启动请求信号
            elapsed = time.monotonic()-start
# 【完整语句：原第25行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：2】不带显式位宽的整数常量
# 【组成：/】除法
# 【组成：READY】接收方已经准备好
# 【组成：.】端口名连接或对象成员访问
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：True】Python布尔真
            print(f'[2/2] FPGA READY ({elapsed:.1f}s). Opening camera; automatic scanning starts now.', flush=True)
# 【完整语句：原第26行】
# 【整体作用】结束当前函数，并把计算结果返回给调用者。
# 【为什么在这里这样写】调用者需要拿到这一层处理后的结果，继续传给下一个模块。
# 【组成：return】Python函数返回结果
            return elapsed
# 【完整语句：原第27行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：==】相等比较
        if kind == 'error':
# 【完整语句：原第28行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：data】承载信息的数据总线
            raise RuntimeError(f'FPGA initialization failed: {data}')
# 【完整语句：原第29行】
# 【整体作用】执行这一条Python调用或流程控制语句。
        raise RuntimeError(f'Unexpected startup event: {kind}')
