# 【文件对应】runtime_source/camera/main.py
# 【完整语句：原第1行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
"""Live preview with one FPGA transaction per accepted SPACE key press."""
# 【完整语句：原第2行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：import】导入Python模块
import queue
# 【完整语句：原第3行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：import】导入Python模块
import threading
# 【完整语句：原第4行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：import】导入Python模块
import time
# 【完整语句：原第5行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：from】指定Python导入来源
# 【组成：import】导入Python模块
from datetime import datetime
# 【完整语句：原第6行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：import】导入Python模块
import cv2
# 【完整语句：原第7行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：from】指定Python导入来源
# 【组成：.】端口名连接或对象成员访问
# 【组成：import】导入Python模块
from camera.acquisition.capture import open_camera
# 【完整语句：原第8行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：from】指定Python导入来源
# 【组成：.】端口名连接或对象成员访问
# 【组成：import】导入Python模块
from camera.config import RESULTS,FRAME_BUFFER_SIZE,MAX_FRAME_ATTEMPTS
# 【完整语句：原第9行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：from】指定Python导入来源
# 【组成：.】端口名连接或对象成员访问
# 【组成：import】导入Python模块
# 【组成：await_ready】就绪标志，表示接收端当前能够接收数据
from camera.runtime.startup import await_ready
# 【完整语句：原第10行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：from】指定Python导入来源
# 【组成：.】端口名连接或对象成员访问
# 【组成：import】导入Python模块
from camera.runtime.pipeline_fpga import worker
# 【完整语句：原第11行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：from】指定Python导入来源
# 【组成：.】端口名连接或对象成员访问
# 【组成：import】导入Python模块
from camera.ui.display import dashboard
# 【完整语句：原第12行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：from】指定Python导入来源
# 【组成：.】端口名连接或对象成员访问
# 【组成：import】导入Python模块
from camera.acquisition.frame_quality import BestFrameWindow

# 【完整语句：原第14行】
# 【整体作用】定义Python函数 main，括号中列出调用参数，缩进部分是函数主体。
# 【为什么在这里这样写】把一项独立职责封装成可测试、可复用的接口，让主流程只表达调度顺序。
# 【组成：def】Python函数定义
# 【组成：main】当前定义的函数、任务或类名称
def main():
# 【完整语句：原第15行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：/】除法
# 【组成：.】端口名连接或对象成员访问
# 【组成：%】取余
    session=RESULTS/'camera'/datetime.now().strftime('%Y%m%d_%H%M%S_%f')
# 【完整语句：原第16行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：.】端口名连接或对象成员访问
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：True】Python布尔真
    session.mkdir(parents=True)
# 【完整语句：原第17行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：True】Python布尔真
    print('Session:',session,flush=True)
# 【完整语句：原第18行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
# 【组成：1】不带显式位宽的整数常量
    requests,replies=queue.Queue(maxsize=1),queue.Queue()
# 【完整语句：原第19行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
    stopped=threading.Event()
# 【完整语句：原第20行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
    thread=threading.Thread(target=worker,args=(requests,replies,stopped,session))
# 【完整语句：原第21行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
# 【组成：start】启动请求信号
    thread.start()
# 【完整语句：原第22行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：False】Python布尔假
    cap=None; pending=failed=False
# 【完整语句：原第23行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：0】不带显式位宽的整数常量
    last=shown=None; seq=0
# 【完整语句：原第24行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
    selector=BestFrameWindow(FRAME_BUFFER_SIZE)
# 【完整语句：原第25行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：0】不带显式位宽的整数常量
    quality={'label':'MEASURING CAMERA','sharpness':0,'clipped_ratio':0,'dark_ratio':0}
# 【完整语句：原第26行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：-】减法或负号
    title='Dynamic Capture v12 - FPGA multiview long-range search'
# 【完整语句：原第27行】
# 【整体作用】执行这一条Python调用或流程控制语句。
    try:
# 【完整语句：原第28行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：await_ready】就绪标志，表示接收端当前能够接收数据
        elapsed=await_ready(replies,thread)
# 【完整语句：原第29行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：/】除法
# 【组成：.】端口名连接或对象成员访问
# 【组成：=】阻塞赋值或Python/Tcl赋值
        (session/'startup_seconds.txt').write_text(str(elapsed),encoding='ascii')
# 【完整语句：原第30行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
        cap=open_camera()
# 【完整语句：原第31行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
# 【组成：1130】不带显式位宽的整数常量
# 【组成：700】不带显式位宽的整数常量
        cv2.namedWindow(title,cv2.WINDOW_NORMAL); cv2.resizeWindow(title,1130,700)
# 【完整语句：原第32行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：READY】接收方已经准备好
# 【组成：-】减法或负号
        status='READY - press SPACE once'
# 【完整语句：原第33行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：True】Python布尔真
        while True:
# 【完整语句：原第34行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
            ok,frame=cap.read(); now=time.perf_counter()
# 【完整语句：原第35行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
            if not ok: raise RuntimeError('Camera capture failed')
# 【完整语句：原第36行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：+】加法
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：1】不带显式位宽的整数常量
            seq+=1
# 【完整语句：原第37行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
            quality=selector.push(seq,frame,now)
# 【完整语句：原第38行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
            while not replies.empty():
# 【完整语句：原第39行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：data】承载信息的数据总线
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
                kind,data=replies.get_nowait()
# 【完整语句：原第40行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：==】相等比较
                if kind=='error':
# 【完整语句：原第41行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：True】Python布尔真
# 【组成：False】Python布尔假
                    failed=True; pending=False; last=shown=None
# 【完整语句：原第42行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：-】减法或负号
# 【组成：.】端口名连接或对象成员访问
# 【组成：data】承载信息的数据总线
# 【组成：True】Python布尔真
                    status='ERROR - see python_error.txt'; print(data,flush=True)
# 【完整语句：原第43行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：==】相等比较
                elif kind=='preview':
# 【完整语句：原第44行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
# 【组成：-】减法或负号
# 【组成：data】承载信息的数据总线
                    cv2.imshow('Completed detection - source frame',data)
# 【完整语句：原第45行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：==】相等比较
                elif kind=='result':
# 【完整语句：原第46行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：data】承载信息的数据总线
                    last,shown=data
# 【完整语句：原第47行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
                    if shown is not None:
# 【完整语句：原第48行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
# 【组成：-】减法或负号
                        cv2.imshow('Localized ROI - completed test',shown)
# 【完整语句：原第49行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：else】条件不成立分支
                    else:
# 【完整语句：原第50行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
# 【组成：-】减法或负号
                        try: cv2.destroyWindow('Localized ROI - completed test')
# 【完整语句：原第51行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
                        except cv2.error: pass
# 【完整语句：原第52行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：True】Python布尔真
                    print(f"Saved capture {last['frame_id']}: {last['prediction']}",flush=True)
# 【完整语句：原第53行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：==】相等比较
                elif kind=='scan':
# 【完整语句：原第54行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：False】Python布尔假
# 【组成：READY】接收方已经准备好
# 【组成：-】减法或负号
                    pending=False; status='READY - press SPACE once'
# 【完整语句：原第55行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：==】相等比较
                elif kind=='attempt':
# 【完整语句：原第56行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：data】承载信息的数据总线
                    status=data
# 【完整语句：原第57行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
# 【组成：1】不带显式位宽的整数常量
# 【组成：&】按位与或归约与
# 【组成：255】不带显式位宽的整数常量
            key=cv2.waitKey(1)&255
# 【完整语句：原第58行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：==】相等比较
# 【组成：32】不带显式位宽的整数常量
            if key==32 and not failed and not pending:
# 【完整语句：原第59行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
                requests.put(selector.ranked(MAX_FRAME_ATTEMPTS))
# 【完整语句：原第60行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：True】Python布尔真
# 【组成：+】加法
                pending=True; status='FPGA SEARCHING + CLASSIFYING'
# 【完整语句：原第61行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
            cv2.imshow(title,dashboard(frame,status,last,shown,now,quality))
# 【完整语句：原第62行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：27】不带显式位宽的整数常量
# 【组成：.】端口名连接或对象成员访问
# 【组成：1】不带显式位宽的整数常量
            if key in (27,ord('q')) or cv2.getWindowProperty(title,cv2.WND_PROP_VISIBLE)<1: break
# 【完整语句：原第63行】
# 【整体作用】执行这一条Python调用或流程控制语句。
    finally:
# 【完整语句：原第64行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
# 【组成：set】Tcl或批处理中的变量设置命令
        stopped.set()
# 【完整语句：原第65行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：.】端口名连接或对象成员访问
        if cap is not None: cap.release()
# 【完整语句：原第66行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
        cv2.destroyAllWindows()
# 【完整语句：原第67行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
        thread.join()
# 【完整语句：原第68行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：==】相等比较
if __name__=='__main__': main()
