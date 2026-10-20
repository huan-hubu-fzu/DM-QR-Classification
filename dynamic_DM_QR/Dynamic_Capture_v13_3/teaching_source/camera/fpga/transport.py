# 【文件对应】runtime_source/camera/fpga/transport.py
# 【为什么有这个文件】管理电脑与FPGA之间的JTAG服务进程和请求/响应文件。
# 【输入从哪里来】上层pipeline_fpga提交预处理图像和启动请求。
# 【输出到哪里去】从Tcl服务取得类别、logit、周期和定位结果。
# 【会生成或使用什么】运行在电脑CPU上，不属于FPGA逻辑。
# 【完整语句：原第1行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：import】导入Python模块
import os
# 【完整语句：原第2行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：import】导入Python模块
import subprocess
# 【完整语句：原第3行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：import】导入Python模块
import time
# 【完整语句：原第4行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：from】指定Python导入来源
# 【组成：import】导入Python模块
from pathlib import Path
# 【完整语句：原第5行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：from】指定Python导入来源
# 【组成：.】端口名连接或对象成员访问
# 【组成：import】导入Python模块
from camera.config import HARDWARE, VIVADO, STARTUP_TIMEOUT, REQUEST_TIMEOUT, JTAG_SCRIPT
# 【完整语句：原第6行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：from】指定Python导入来源
# 【组成：.】端口名连接或对象成员访问
# 【组成：import】导入Python模块
from camera.fpga.mailbox_io import retry_io


# 【完整语句：原第9行】
# 【整体作用】定义一个Python类，把一组相关数据和操作组织成对象。
# 【组成：class】Python类定义
# 【组成：JtagTransport】当前定义的函数、任务或类名称
class JtagTransport:
# 【完整语句：原第10行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
    """One persistent Vivado process; one request at a time, atomic mailbox."""
# 【完整语句：原第11行】
# 【整体作用】定义Python函数 __init__，括号中列出调用参数，缩进部分是函数主体。
# 【为什么在这里这样写】把一项独立职责封装成可测试、可复用的接口，让主流程只表达调度顺序。
# 【组成：def】Python函数定义
# 【组成：__init__】当前定义的函数、任务或类名称
# 【组成：self】当前定义的函数、任务或类名称
# 【组成：session】当前定义的函数、任务或类名称
    def __init__(self, session):
# 【完整语句：原第12行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：.】端口名连接或对象成员访问
# 【组成：=】阻塞赋值或Python/Tcl赋值
        self.session = session
# 【完整语句：原第13行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：.】端口名连接或对象成员访问
# 【组成：=】阻塞赋值或Python/Tcl赋值
        self.proc = None
# 【完整语句：原第14行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：.】端口名连接或对象成员访问
# 【组成：=】阻塞赋值或Python/Tcl赋值
        self.log = None

# 【完整语句：原第16行】
# 【整体作用】定义Python函数 start，括号中列出调用参数，缩进部分是函数主体。
# 【为什么在这里这样写】把一项独立职责封装成可测试、可复用的接口，让主流程只表达调度顺序。
# 【组成：def】Python函数定义
# 【组成：start】启动请求信号
# 【组成：self】当前定义的函数、任务或类名称
# 【组成：stopped】当前定义的函数、任务或类名称
    def start(self, stopped):
# 【完整语句：原第17行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：ready】接收方已经准备好
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：/】除法
# 【组成：BOARD_READY】就绪标志，表示接收端当前能够接收数据
# 【组成：.】端口名连接或对象成员访问
        ready = HARDWARE / 'build/BOARD_READY.txt'
# 【完整语句：原第18行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：ready】接收方已经准备好
# 【组成：.】端口名连接或对象成员访问
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：-】减法或负号
# 【组成：8】不带显式位宽的整数常量
        if not ready.exists() or 'version_magic=0x563B4C31' not in ready.read_text(encoding='utf-8'):
# 【完整语句：原第19行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：/】除法
# 【组成：.】端口名连接或对象成员访问
            raise RuntimeError('V11 build has not passed verification/timing. Run RUN_ALL_SIM_VIVADO_FPGA.bat.')
# 【完整语句：原第20行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：/】除法
# 【组成：.】端口名连接或对象成员访问
        bit = HARDWARE / 'build/bitstream/tiny_barcode_v11_qr_dm_60m.bit'
# 【完整语句：原第21行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：.】端口名连接或对象成员访问
        if not bit.exists():
# 【完整语句：原第22行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
# 【组成：first】复位相关信号或参数
            raise RuntimeError('Bitstream missing. Run RUN_ALL_SIM_VIVADO_FPGA.bat first.')
# 【完整语句：原第23行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：.】端口名连接或对象成员访问
        if not Path(VIVADO).exists():
# 【完整语句：原第24行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：/】除法
# 【组成：.】端口名连接或对象成员访问
            raise RuntimeError('Vivado not found; edit camera/config.py VIVADO.')
# 【完整语句：原第25行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：.】端口名连接或对象成员访问
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：/】除法
# 【组成：-】减法或负号
# 【组成：8】不带显式位宽的整数常量
        self.log = (self.session / 'vivado.log').open('w', encoding='utf-8')
# 【完整语句：原第26行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
        env = os.environ.copy()
# 【完整语句：原第27行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
        env['CAMERA_MAILBOX'] = str(self.session)
# 【完整语句：原第28行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
        env['CAMERA_HARDWARE'] = str(HARDWARE)
# 【完整语句：原第29行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：-】减法或负号
        command = f'"{VIVADO}" -mode batch -source "{JTAG_SCRIPT}" -nolog -nojournal'
# 【完整语句：原第30至32行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：.】端口名连接或对象成员访问
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：True】Python布尔真
        self.proc = subprocess.Popen(command, shell=True, cwd=self.session, env=env,
                                     stdout=self.log, stderr=subprocess.STDOUT,
                                     creationflags=subprocess.CREATE_NO_WINDOW)
# 【完整语句：原第33行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
# 【组成：/】除法
# 【组成：ready】接收方已经准备好
        self._wait(self.session / 'ready.txt', STARTUP_TIMEOUT, stopped)

# 【完整语句：原第35行】
# 【整体作用】定义Python函数 _wait，括号中列出调用参数，缩进部分是函数主体。
# 【为什么在这里这样写】把一项独立职责封装成可测试、可复用的接口，让主流程只表达调度顺序。
# 【组成：def】Python函数定义
# 【组成：_wait】当前定义的函数、任务或类名称
# 【组成：self】当前定义的函数、任务或类名称
# 【组成：path】当前定义的函数、任务或类名称
# 【组成：timeout】当前定义的函数、任务或类名称
# 【组成：stopped】当前定义的函数、任务或类名称
    def _wait(self, path, timeout, stopped):
# 【完整语句：原第36行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
# 【组成：+】加法
        deadline = time.monotonic() + timeout
# 【完整语句：原第37行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
        while not path.exists():
# 【完整语句：原第38行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
# 【组成：/】除法
            error = self.session / 'error.txt'
# 【完整语句：原第39行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：.】端口名连接或对象成员访问
            if error.exists():
# 【完整语句：原第40行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：.】端口名连接或对象成员访问
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：-】减法或负号
# 【组成：8】不带显式位宽的整数常量
                raise RuntimeError(error.read_text(encoding='utf-8'))
# 【完整语句：原第41行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：.】端口名连接或对象成员访问
            if stopped.is_set():
# 【完整语句：原第42行】
# 【整体作用】执行这一条Python调用或流程控制语句。
                raise RuntimeError('Stopped')
# 【完整语句：原第43行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：.】端口名连接或对象成员访问
            if self.proc.poll() is not None:
# 【完整语句：原第44行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
                raise RuntimeError('Vivado exited. See session vivado.log.')
# 【完整语句：原第45行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：.】端口名连接或对象成员访问
            if time.monotonic() > deadline:
# 【完整语句：原第46行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
                raise TimeoutError('JTAG timeout. See session vivado.log; no automatic retry.')
# 【完整语句：原第47行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
# 【组成：0】不带显式位宽的整数常量
# 【组成：01】不带显式位宽的整数常量
            time.sleep(0.01)

# 【完整语句：原第49行】
# 【整体作用】定义Python函数 infer，括号中列出调用参数，缩进部分是函数主体。
# 【为什么在这里这样写】把一项独立职责封装成可测试、可复用的接口，让主流程只表达调度顺序。
# 【组成：def】Python函数定义
# 【组成：infer】当前定义的函数、任务或类名称
# 【组成：self】当前定义的函数、任务或类名称
# 【组成：frame_id】当前定义的函数、任务或类名称
# 【组成：words】当前定义的函数、任务或类名称
# 【组成：stopped】当前定义的函数、任务或类名称
    def infer(self, frame_id, words, stopped):
# 【完整语句：原第50行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
# 【组成：/】除法
        tmp = self.session / 'request.tmp'
# 【完整语句：原第51行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：.】端口名连接或对象成员访问
# 【组成：+】加法
# 【组成：=】阻塞赋值或Python/Tcl赋值
        retry_io(lambda: tmp.write_text(str(frame_id)+'\n'+'\n'.join(words)+'\n', encoding='ascii'), stopped)
# 【完整语句：原第52行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
# 【组成：/】除法
        retry_io(lambda: tmp.replace(self.session / 'request.txt'), stopped)
# 【完整语句：原第53行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
# 【组成：/】除法
        response = self.session / 'response.txt'
# 【完整语句：原第54行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
        self._wait(response, REQUEST_TIMEOUT, stopped)
# 【完整语句：原第55行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
        fields = retry_io(lambda: response.read_text(encoding='ascii'), stopped).split()
# 【完整语句：原第56行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
        retry_io(lambda: response.unlink(), stopped)
# 【完整语句：原第57行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：x0】区域左边界坐标
# 【组成：y0】区域上边界坐标
# 【组成：x1】区域右边界坐标
# 【组成：y1】区域下边界坐标
# 【组成：score】候选结果评分
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：int】32位整数类型
        seq,pred,l0,l1,cycles,load_ms,e2e_ms,x0,y0,x1,y1,score,source=map(int,fields)
# 【完整语句：原第58行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：!=】不相等比较
# 【组成：0】不带显式位宽的整数常量
# 【组成：1】不带显式位宽的整数常量
# 【组成：2】不带显式位宽的整数常量
# 【组成：<=】小于等于比较：左侧数值不大于右侧时结果为1
        if seq != frame_id or pred not in (0,1,2) or (pred != 2 and cycles <= 0):
# 【完整语句：原第59行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：Invalid】有效标志，表示同一时刻的数据或结果可以被使用
# 【组成：/】除法
            raise RuntimeError('Invalid/stale FPGA response')
# 【完整语句：原第60至63行】
# 【整体作用】结束当前函数，并把计算结果返回给调用者。
# 【为什么在这里这样写】调用者需要拿到这一层处理后的结果，继续传给下一个模块。
# 【组成：return】Python函数返回结果
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：/】除法
# 【组成：1048576】不带显式位宽的整数常量
# 【组成：60000】不带显式位宽的整数常量
# 【组成：x0】区域左边界坐标
# 【组成：y0】区域上边界坐标
# 【组成：x1】区域右边界坐标
# 【组成：y1】区域下边界坐标
# 【组成：score】候选结果评分
# 【组成：0】不带显式位宽的整数常量
# 【组成：1】不带显式位宽的整数常量
# 【组成：2】不带显式位宽的整数常量
# 【组成：3】不带显式位宽的整数常量
# 【组成：.】端口名连接或对象成员访问
# 【组成：invalid】有效标志，表示同一时刻的数据或结果可以被使用
        return dict(frame_id=seq,prediction=('DM','QR','NONE')[pred],logit0=l0/1048576,
                    logit1=l1/1048576,core_ms=cycles/60000,load_ms=load_ms,e2e_ms=e2e_ms,
                    fpga_box_128=[x0,y0,x1,y1],locator_score=score,
                    locator_source={0:'none',1:'matrix_texture',2:'dm_l_border',3:'qr_three_finders'}.get(source,'invalid'))

# 【完整语句：原第65行】
# 【整体作用】定义Python函数 close，括号中列出调用参数，缩进部分是函数主体。
# 【为什么在这里这样写】把一项独立职责封装成可测试、可复用的接口，让主流程只表达调度顺序。
# 【组成：def】Python函数定义
# 【组成：close】当前定义的函数、任务或类名称
# 【组成：self】当前定义的函数、任务或类名称
    def close(self):
# 【完整语句：原第66行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
# 【组成：/】除法
        (self.session / 'stop.txt').touch()
# 【完整语句：原第67行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：.】端口名连接或对象成员访问
        if self.proc is not None:
# 【完整语句：原第68行】
# 【整体作用】执行这一条Python调用或流程控制语句。
            try:
# 【完整语句：原第69行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：.】端口名连接或对象成员访问
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：5】不带显式位宽的整数常量
                self.proc.wait(timeout=5)
# 【完整语句：原第70行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
            except subprocess.TimeoutExpired:
                # Terminate only the process tree launched for this session.
# 【完整语句：原第72至73行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：.】端口名连接或对象成员访问
# 【组成：/】除法
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：True】Python布尔真
                subprocess.run(['taskkill','/PID',str(self.proc.pid),'/T','/F'],
                               capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
# 【完整语句：原第74行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：.】端口名连接或对象成员访问
        if self.log:
# 【完整语句：原第75行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
            self.log.close()
