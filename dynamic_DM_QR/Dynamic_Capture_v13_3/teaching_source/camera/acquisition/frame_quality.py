# 【文件对应】runtime_source/camera/acquisition/frame_quality.py
# 【完整语句：原第1行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：-】减法或负号
# 【组成：.】端口名连接或对象成员访问
"""Camera-frame quality scoring and short-window best-frame selection."""
# 【完整语句：原第2行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：from】指定Python导入来源
# 【组成：import】导入Python模块
from collections import deque
# 【完整语句：原第3行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：import】导入Python模块
import cv2
# 【完整语句：原第4行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：import】导入Python模块
# 【组成：as】给导入对象起别名
import numpy as np


# 【完整语句：原第7行】
# 【整体作用】定义Python函数 measure，括号中列出调用参数，缩进部分是函数主体。
# 【为什么在这里这样写】把一项独立职责封装成可测试、可复用的接口，让主流程只表达调度顺序。
# 【组成：def】Python函数定义
# 【组成：measure】当前定义的函数、任务或类名称
# 【组成：frame】当前定义的函数、任务或类名称
# 【组成：previous_gray】当前定义的函数、任务或类名称
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：None】当前定义的函数、任务或类名称
def measure(frame,previous_gray=None):
# 【完整语句：原第8行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：gray】灰度像素值
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
    gray=cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY)
# 【完整语句：原第9行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：gray】灰度像素值
# 【组成：.】端口名连接或对象成员访问
    mean=float(gray.mean()); contrast=float(gray.std())
# 【完整语句：原第10行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
# 【组成：gray】灰度像素值
# 【组成：35】不带显式位宽的整数常量
# 【组成：245】不带显式位宽的整数常量
    dark=float(np.mean(gray<35)); clipped=float(np.mean(gray>245))
# 【完整语句：原第11行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
# 【组成：gray】灰度像素值
    sharp=float(cv2.Laplacian(gray,cv2.CV_32F).var())
# 【完整语句：原第12行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：0】不带显式位宽的整数常量
# 【组成：.】端口名连接或对象成员访问
# 【组成：if】条件判断
# 【组成：else】条件不成立分支
# 【组成：gray】灰度像素值
    motion=0.0 if previous_gray is None else float(cv2.absdiff(gray,previous_gray).mean())
# 【完整语句：原第13行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
    problems=[]
# 【完整语句：原第14行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：.】端口名连接或对象成员访问
# 【组成：42】不带显式位宽的整数常量
# 【组成：55】不带显式位宽的整数常量
    if dark>.42 or mean<55: problems.append('TOO DARK')
# 【完整语句：原第15行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：.】端口名连接或对象成员访问
# 【组成：24】不带显式位宽的整数常量
# 【组成：205】不带显式位宽的整数常量
    if clipped>.24 or mean>205: problems.append('OVEREXPOSED')
# 【完整语句：原第16行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：75】不带显式位宽的整数常量
# 【组成：.】端口名连接或对象成员访问
    if sharp<75: problems.append('OUT OF FOCUS')
# 【完整语句：原第17行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：20】不带显式位宽的整数常量
# 【组成：.】端口名连接或对象成员访问
    if motion>20: problems.append('HOLD STILL')
# 【完整语句：原第18行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：score】候选结果评分
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：600】不带显式位宽的整数常量
# 【组成：+】加法
# 【组成：2】不带显式位宽的整数常量
# 【组成：.】端口名连接或对象成员访问
# 【组成：0】不带显式位宽的整数常量
# 【组成：*】乘法
# 【组成：-】减法或负号
# 【组成：450】不带显式位宽的整数常量
# 【组成：260】不带显式位宽的整数常量
    score=min(sharp,600)+2.0*contrast-450*clipped-260*dark-motion
# 【完整语句：原第19至21行】
# 【整体作用】结束当前函数，并把计算结果返回给调用者。
# 【为什么在这里这样写】调用者需要拿到这一层处理后的结果，继续传给下一个模块。
# 【组成：return】Python函数返回结果
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：/】除法
# 【组成：.】端口名连接或对象成员访问
# 【组成：if】条件判断
# 【组成：else】条件不成立分支
# 【组成：score】候选结果评分
# 【组成：gray】灰度像素值
    return dict(label=' / '.join(problems) if problems else 'QUALITY OK',score=float(score),
        mean=mean,contrast=contrast,dark_ratio=dark,clipped_ratio=clipped,
        sharpness=sharp,motion=motion),gray


# 【完整语句：原第24行】
# 【整体作用】定义一个Python类，把一组相关数据和操作组织成对象。
# 【组成：class】Python类定义
# 【组成：BestFrameWindow】当前定义的函数、任务或类名称
class BestFrameWindow:
# 【完整语句：原第25行】
# 【整体作用】定义Python函数 __init__，括号中列出调用参数，缩进部分是函数主体。
# 【为什么在这里这样写】把一项独立职责封装成可测试、可复用的接口，让主流程只表达调度顺序。
# 【组成：def】Python函数定义
# 【组成：__init__】当前定义的函数、任务或类名称
# 【组成：self】当前定义的函数、任务或类名称
# 【组成：length】当前定义的函数、任务或类名称
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：6】不带显式位宽的整数常量
    def __init__(self,length=6):
# 【完整语句：原第26行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：.】端口名连接或对象成员访问
# 【组成：=】阻塞赋值或Python/Tcl赋值
        self.items=deque(maxlen=length)
# 【完整语句：原第27行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：.】端口名连接或对象成员访问
# 【组成：=】阻塞赋值或Python/Tcl赋值
        self.previous_gray=None

# 【完整语句：原第29行】
# 【整体作用】定义Python函数 push，括号中列出调用参数，缩进部分是函数主体。
# 【为什么在这里这样写】把一项独立职责封装成可测试、可复用的接口，让主流程只表达调度顺序。
# 【组成：def】Python函数定义
# 【组成：push】当前定义的函数、任务或类名称
# 【组成：self】当前定义的函数、任务或类名称
# 【组成：seq】当前定义的函数、任务或类名称
# 【组成：frame】当前定义的函数、任务或类名称
# 【组成：captured】当前定义的函数、任务或类名称
    def push(self,seq,frame,captured):
# 【完整语句：原第30行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：gray】灰度像素值
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
        quality,gray=measure(frame,self.previous_gray)
# 【完整语句：原第31行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：.】端口名连接或对象成员访问
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：gray】灰度像素值
        self.previous_gray=gray
# 【完整语句：原第32行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
# 【组成：score】候选结果评分
        self.items.append((quality['score'],seq,frame.copy(),captured,quality))
# 【完整语句：原第33行】
# 【整体作用】结束当前函数，并把计算结果返回给调用者。
# 【为什么在这里这样写】调用者需要拿到这一层处理后的结果，继续传给下一个模块。
# 【组成：return】Python函数返回结果
        return quality

# 【完整语句：原第35行】
# 【整体作用】定义Python函数 best，括号中列出调用参数，缩进部分是函数主体。
# 【为什么在这里这样写】把一项独立职责封装成可测试、可复用的接口，让主流程只表达调度顺序。
# 【组成：def】Python函数定义
# 【组成：best】当前定义的函数、任务或类名称
# 【组成：self】当前定义的函数、任务或类名称
    def best(self):
# 【完整语句：原第36行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
# 【组成：0】不带显式位宽的整数常量
        _,seq,frame,captured,quality=max(self.items,key=lambda item:item[0])
# 【完整语句：原第37行】
# 【整体作用】结束当前函数，并把计算结果返回给调用者。
# 【为什么在这里这样写】调用者需要拿到这一层处理后的结果，继续传给下一个模块。
# 【组成：return】Python函数返回结果
        return seq,frame,captured,quality

# 【完整语句：原第39行】
# 【整体作用】定义Python函数 ranked，括号中列出调用参数，缩进部分是函数主体。
# 【为什么在这里这样写】把一项独立职责封装成可测试、可复用的接口，让主流程只表达调度顺序。
# 【组成：def】Python函数定义
# 【组成：ranked】当前定义的函数、任务或类名称
# 【组成：self】当前定义的函数、任务或类名称
# 【组成：limit】当前定义的函数、任务或类名称
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：3】不带显式位宽的整数常量
    def ranked(self,limit=3):
# 【完整语句：原第40行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：Return】Python函数返回结果
# 【组成：first】复位相关信号或参数
# 【组成：.】端口名连接或对象成员访问
        """Return independent frame copies, best camera quality first."""
# 【完整语句：原第41行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
# 【组成：0】不带显式位宽的整数常量
# 【组成：True】Python布尔真
        ordered=sorted(self.items,key=lambda item:item[0],reverse=True)[:limit]
# 【完整语句：原第42行】
# 【整体作用】结束当前函数，并把计算结果返回给调用者。
# 【为什么在这里这样写】调用者需要拿到这一层处理后的结果，继续传给下一个模块。
# 【组成：return】Python函数返回结果
# 【组成：for】固定规则循环
        return [(seq,frame,captured,quality) for _,seq,frame,captured,quality in ordered]
