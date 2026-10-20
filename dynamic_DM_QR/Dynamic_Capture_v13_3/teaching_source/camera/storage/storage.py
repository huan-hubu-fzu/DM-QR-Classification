# 【文件对应】runtime_source/camera/storage/storage.py
# 【完整语句：原第1行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
"""Capture evidence and FPGA result under the same event id."""
# 【完整语句：原第2行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：import】导入Python模块
import json
# 【完整语句：原第3行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：from】指定Python导入来源
# 【组成：import】导入Python模块
from datetime import datetime
# 【完整语句：原第4行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：import】导入Python模块
import cv2
# 【完整语句：原第5行】
# 【整体作用】定义Python函数 save，括号中列出调用参数，缩进部分是函数主体。
# 【为什么在这里这样写】把一项独立职责封装成可测试、可复用的接口，让主流程只表达调度顺序。
# 【组成：def】Python函数定义
# 【组成：save】当前定义的函数、任务或类名称
# 【组成：session】当前定义的函数、任务或类名称
# 【组成：result】当前定义的函数、任务或类名称
# 【组成：frame】当前定义的函数、任务或类名称
# 【组成：crop】当前定义的函数、任务或类名称
def save(session,result,frame,crop):
# 【完整语句：原第6行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
    event=f"{result['frame_id']:08d}"
# 【完整语句：原第7行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：/】除法
    folder=session/'captures'/event
# 【完整语句：原第8行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：.】端口名连接或对象成员访问
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：True】Python布尔真
# 【组成：False】Python布尔假
    folder.mkdir(parents=True,exist_ok=False)
# 【完整语句：原第9行】
# 【整体作用】遍历一个序列，对每个元素执行相同处理。
# 【组成：for】固定规则循环
# 【组成：.】端口名连接或对象成员访问
# 【组成：input】输入方向
    for name,image in (('frame.png',frame),('input.png',crop)):
# 【完整语句：原第10行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
        if image is None: continue
# 【完整语句：原第11行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：.】端口名连接或对象成员访问
# 【组成：/】除法
        if not cv2.imwrite(str(folder/name),image):
# 【完整语句：原第12行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：+】加法
# 【组成：/】除法
            raise RuntimeError('Failed to save '+str(folder/name))
# 【完整语句：原第13至15行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：.】端口名连接或对象成员访问
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：/】除法
# 【组成：input】输入方向
# 【组成：if】条件判断
# 【组成：else】条件不成立分支
    result.update(saved_at=datetime.now().isoformat(),
        frame_file=str((folder/'frame.png').relative_to(session)),
        input_file=str((folder/'input.png').relative_to(session)) if crop is not None else None)
# 【完整语句：原第16行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：/】除法
# 【组成：.】端口名连接或对象成员访问
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：False】Python布尔假
# 【组成：2】不带显式位宽的整数常量
# 【组成：-】减法或负号
# 【组成：8】不带显式位宽的整数常量
    (folder/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
# 【完整语句：原第17行】
# 【整体作用】在受管理的上下文中使用文件或外部资源，结束后自动释放。
# 【组成：/】除法
# 【组成：.】端口名连接或对象成员访问
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：-】减法或负号
# 【组成：8】不带显式位宽的整数常量
# 【组成：as】给导入对象起别名
    with (session/'predictions.jsonl').open('a',encoding='utf-8') as f:
# 【完整语句：原第18行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：.】端口名连接或对象成员访问
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：False】Python布尔假
# 【组成：+】加法
        f.write(json.dumps(result,ensure_ascii=False)+'\n')
