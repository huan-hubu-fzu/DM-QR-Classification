# 【文件对应】runtime_source/camera/fpga/preprocessing.py
# 【完整语句：原第1行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：import】导入Python模块
# 【组成：as】给导入对象起别名
import numpy as np
# 【完整语句：原第2行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：from】指定Python导入来源
# 【组成：import】导入Python模块
from PIL import Image


# 【完整语句：原第5行】
# 【整体作用】定义Python函数 encode_rgb，括号中列出调用参数，缩进部分是函数主体。
# 【为什么在这里这样写】把一项独立职责封装成可测试、可复用的接口，让主流程只表达调度顺序。
# 【组成：def】Python函数定义
# 【组成：encode_rgb】当前定义的函数、任务或类名称
# 【组成：rgb】当前定义的函数、任务或类名称
def encode_rgb(rgb):
# 【完整语句：原第6行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：Match】比例是否满足要求的1位判断结果
# 【组成：/】除法
# 【组成：.】端口名连接或对象成员访问
    """Match the locked V25 Pillow grayscale/resize and INT8 rounding."""
# 【完整语句：原第7行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：gray】灰度像素值
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
# 【组成：128】不带显式位宽的整数常量
    gray = Image.fromarray(rgb).convert('L').resize((128, 128), Image.Resampling.BILINEAR)
# 【完整语句：原第8行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
# 【组成：gray】灰度像素值
    arr = np.asarray(gray, dtype=np.float32)
# 【完整语句：原第9行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
# 【组成：/】除法
# 【组成：127】不带显式位宽的整数常量
# 【组成：5】不带显式位宽的整数常量
# 【组成：-】减法或负号
# 【组成：1】不带显式位宽的整数常量
# 【组成：0】不带显式位宽的整数常量
# 【组成：*】乘法
# 【组成：128】不带显式位宽的整数常量
    q = np.clip(np.rint((arr / 127.5 - 1.0) * 128.0), -128, 127).astype(np.int8)
# 【完整语句：原第10行】
# 【整体作用】结束当前函数，并把计算结果返回给调用者。
# 【为什么在这里这样写】调用者需要拿到这一层处理后的结果，继续传给下一个模块。
# 【组成：return】Python函数返回结果
# 【组成：for】固定规则循环
# 【组成：.】端口名连接或对象成员访问
# 【组成：=】阻塞赋值或Python/Tcl赋值
    return [f'{w:08X}' for w in np.frombuffer(q.tobytes(), dtype='<u4')]


# 【完整语句：原第13行】
# 【整体作用】定义Python函数 encode_full_frame_rgb，括号中列出调用参数，缩进部分是函数主体。
# 【为什么在这里这样写】把一项独立职责封装成可测试、可复用的接口，让主流程只表达调度顺序。
# 【组成：def】Python函数定义
# 【组成：encode_full_frame_rgb】当前定义的函数、任务或类名称
# 【组成：rgb】当前定义的函数、任务或类名称
def encode_full_frame_rgb(rgb):
# 【完整语句：原第14行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：for】固定规则循环
# 【组成：.】端口名连接或对象成员访问
    """Pack a 128x128 raw grayscale frame for the FPGA locator.

# 【完整语句：原第16行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：-】减法或负号
    This temporary PC-camera adapter makes no candidate decision and performs
# 【完整语句：原第17行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
# 【组成：gray】灰度像素值
    no ROI crop. The future OV5640 adapter will provide the same gray stream.
# 【完整语句：原第18行】
# 【整体作用】执行这一条Python调用或流程控制语句。
    """
# 【完整语句：原第19行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：gray】灰度像素值
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
# 【组成：128】不带显式位宽的整数常量
    gray = Image.fromarray(rgb).convert('L').resize((128, 128), Image.Resampling.BILINEAR)
# 【完整语句：原第20行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
# 【组成：gray】灰度像素值
    raw = np.asarray(gray, dtype=np.uint8)
# 【完整语句：原第21行】
# 【整体作用】结束当前函数，并把计算结果返回给调用者。
# 【为什么在这里这样写】调用者需要拿到这一层处理后的结果，继续传给下一个模块。
# 【组成：return】Python函数返回结果
# 【组成：for】固定规则循环
# 【组成：.】端口名连接或对象成员访问
# 【组成：=】阻塞赋值或Python/Tcl赋值
    return [f'{w:08X}' for w in np.frombuffer(raw.tobytes(), dtype='<u4')]
