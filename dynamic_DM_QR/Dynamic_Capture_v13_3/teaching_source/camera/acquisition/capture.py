# 【文件对应】runtime_source/camera/acquisition/capture.py
# 【完整语句：原第1行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：import】导入Python模块
import cv2
# 【完整语句：原第2行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：from】指定Python导入来源
# 【组成：.】端口名连接或对象成员访问
# 【组成：import】导入Python模块
from camera.config import CAMERA_INDEX, CAMERA_WIDTH, CAMERA_HEIGHT


# 【完整语句：原第5行】
# 【整体作用】定义Python函数 open_camera，括号中列出调用参数，缩进部分是函数主体。
# 【为什么在这里这样写】把一项独立职责封装成可测试、可复用的接口，让主流程只表达调度顺序。
# 【组成：def】Python函数定义
# 【组成：open_camera】当前定义的函数、任务或类名称
def open_camera():
# 【完整语句：原第6行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
    cap = cv2.VideoCapture(CAMERA_INDEX, cv2.CAP_DSHOW)
# 【完整语句：原第7行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：.】端口名连接或对象成员访问
    if not cap.isOpened():
# 【完整语句：原第8行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
        cap.release()
# 【完整语句：原第9行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
        cap = cv2.VideoCapture(CAMERA_INDEX)
# 【完整语句：原第10行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：.】端口名连接或对象成员访问
    if not cap.isOpened():
# 【完整语句：原第11行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
        raise RuntimeError('Cannot open camera. Close other camera applications or edit CAMERA_INDEX.')
# 【完整语句：原第12行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
# 【组成：set】Tcl或批处理中的变量设置命令
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_WIDTH)
# 【完整语句：原第13行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
# 【组成：set】Tcl或批处理中的变量设置命令
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_HEIGHT)
    # Request continuous autofocus when the webcam/backend supports it.
    # Unsupported controls are ignored; this never fabricates lost detail.
# 【完整语句：原第16行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
    if hasattr(cv2, 'CAP_PROP_AUTOFOCUS'):
# 【完整语句：原第17行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：1】不带显式位宽的整数常量
        cap.set(cv2.CAP_PROP_AUTOFOCUS, 1)
    # Avoid processing stale buffered frames. Unsupported properties are
    # silently ignored by OpenCV camera backends.
# 【完整语句：原第20行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
# 【组成：set】Tcl或批处理中的变量设置命令
# 【组成：1】不带显式位宽的整数常量
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
# 【完整语句：原第21行】
# 【整体作用】结束当前函数，并把计算结果返回给调用者。
# 【为什么在这里这样写】调用者需要拿到这一层处理后的结果，继续传给下一个模块。
# 【组成：return】Python函数返回结果
    return cap
