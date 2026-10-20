# 【文件对应】runtime_source/camera/runtime/pipeline_fpga.py
# 【为什么有这个文件】组织一帧摄像头图像从候选视图、FPGA推理到结果保存的完整软件流程。
# 【输入从哪里来】main.py不断提供摄像头帧。
# 【输出到哪里去】调用transport与FPGA交互，再把结构化结果交给界面和存储模块。
# 【会生成或使用什么】运行在电脑CPU上，用于当前JTAG演示。
# 【完整语句：原第1行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：-】减法或负号
# 【组成：+】加法
# 【组成：.】端口名连接或对象成员访问
"""Full-frame FPGA localization and INT8+BNN classification worker."""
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
# 【组成：import】导入Python模块
import traceback
# 【完整语句：原第5行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：import】导入Python模块
import cv2
# 【完整语句：原第6行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：from】指定Python导入来源
# 【组成：.】端口名连接或对象成员访问
# 【组成：import】导入Python模块
from camera.fpga.transport import JtagTransport
# 【完整语句：原第7行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：from】指定Python导入来源
# 【组成：.】端口名连接或对象成员访问
# 【组成：import】导入Python模块
from camera.fpga.preprocessing import encode_full_frame_rgb
# 【完整语句：原第8行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：from】指定Python导入来源
# 【组成：.】端口名连接或对象成员访问
# 【组成：import】导入Python模块
from camera.fpga.scan_views import make_scan_plan,map_box_to_frame
# 【完整语句：原第9行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：from】指定Python导入来源
# 【组成：.】端口名连接或对象成员访问
# 【组成：import】导入Python模块
from camera.storage.storage import save
# 【完整语句：原第10行】
# 【整体作用】导入本文件后续代码使用的Python模块、类或函数。
# 【为什么在这里这样写】复用已分层的公共功能，避免在本文件再写一份相同实现。
# 【组成：from】指定Python导入来源
# 【组成：.】端口名连接或对象成员访问
# 【组成：import】导入Python模块
from camera.config import GENERIC_MIN_LOGIT_MARGIN

# 【完整语句：原第12行】
# 【整体作用】定义Python函数 _strong_result，括号中列出调用参数，缩进部分是函数主体。
# 【为什么在这里这样写】把一项独立职责封装成可测试、可复用的接口，让主流程只表达调度顺序。
# 【组成：def】Python函数定义
# 【组成：_strong_result】当前定义的函数、任务或类名称
# 【组成：result】当前定义的函数、任务或类名称
def _strong_result(result):
# 【完整语句：原第13行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：==】相等比较
# 【组成：return】Python函数返回结果
# 【组成：False】Python布尔假
    if result['prediction']=='NONE': return False
# 【完整语句：原第14行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：return】Python函数返回结果
# 【组成：True】Python布尔真
    if result['locator_source'] in ('qr_three_finders','dm_l_border'): return True
# 【完整语句：原第15行】
# 【整体作用】结束当前函数，并把计算结果返回给调用者。
# 【为什么在这里这样写】调用者需要拿到这一层处理后的结果，继续传给下一个模块。
# 【组成：return】Python函数返回结果
# 【组成：-】减法或负号
# 【组成：>=】大于等于比较
    return abs(result['logit0']-result['logit1']) >= GENERIC_MIN_LOGIT_MARGIN

# 【完整语句：原第17行】
# 【整体作用】定义Python函数 worker，括号中列出调用参数，缩进部分是函数主体。
# 【为什么在这里这样写】把一项独立职责封装成可测试、可复用的接口，让主流程只表达调度顺序。
# 【组成：def】Python函数定义
# 【组成：worker】当前定义的函数、任务或类名称
# 【组成：requests】当前定义的函数、任务或类名称
# 【组成：replies】当前定义的函数、任务或类名称
# 【组成：stopped】当前定义的函数、任务或类名称
# 【组成：session】当前定义的函数、任务或类名称
def worker(requests,replies,stopped,session):
# 【完整语句：原第18行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：0】不带显式位宽的整数常量
    link=JtagTransport(session); event=0
# 【完整语句：原第19行】
# 【整体作用】执行这一条Python调用或流程控制语句。
    try:
# 【完整语句：原第20行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
# 【组成：start】启动请求信号
# 【组成：ready】接收方已经准备好
        link.start(stopped); replies.put(('ready',None))
# 【完整语句：原第21行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
        while not stopped.is_set():
# 【完整语句：原第22行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
# 【组成：1】不带显式位宽的整数常量
            try: candidates=requests.get(timeout=.1)
# 【完整语句：原第23行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
            except queue.Empty: continue
# 【完整语句：原第24行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
            request_started=time.perf_counter(); attempted=[]
# 【完整语句：原第25行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：0】不带显式位宽的整数常量
            best_rejected=None;result=None;scan_load_ms=0;scan_jtag_ms=0
# 【完整语句：原第26行】
# 【整体作用】遍历一个序列，对每个元素执行相同处理。
# 【组成：for】固定规则循环
# 【组成：1】不带显式位宽的整数常量
            for frame_attempt,(seq,frame,captured,frame_quality) in enumerate(candidates,1):
# 【完整语句：原第27行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
                views=make_scan_plan(frame.shape)
# 【完整语句：原第28行】
# 【整体作用】遍历一个序列，对每个元素执行相同处理。
# 【组成：for】固定规则循环
# 【组成：1】不带显式位宽的整数常量
                for view_index,view in enumerate(views,1):
# 【完整语句：原第29行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
# 【组成：/】除法
# 【组成：-】减法或负号
                    replies.put(('attempt',f'FPGA VIEW {view_index}/{len(views)} - {view.name}'))
# 【完整语句：原第30行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：+】加法
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：1】不带显式位宽的整数常量
# 【组成：.】端口名连接或对象成员访问
                    event+=1;t=time.perf_counter()
                    # Crops are a fixed scan grid. They contain no PC-side detector decision.
# 【完整语句：原第32行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
                    view_frame=view.crop(frame)
# 【完整语句：原第33行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
                    words=encode_full_frame_rgb(cv2.cvtColor(view_frame,cv2.COLOR_BGR2RGB))
# 【完整语句：原第34行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
# 【组成：-】减法或负号
# 【组成：*】乘法
# 【组成：1000】不带显式位宽的整数常量
                    preprocess_ms=(time.perf_counter()-t)*1000
# 【完整语句：原第35行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
                    candidate=link.infer(event,words,stopped)
# 【完整语句：原第36行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：+】加法
# 【组成：=】阻塞赋值或Python/Tcl赋值
                    scan_load_ms+=candidate['load_ms'];scan_jtag_ms+=candidate['e2e_ms']
# 【完整语句：原第37行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
# 【组成：metadata】工程数据总线或数据变量
                    candidate['scan_view']=view.metadata()
# 【完整语句：原第38行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
                    candidate['fpga_box_in_view_128']=candidate['fpga_box_128']
# 【完整语句：原第39行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
                    candidate['fpga_box_128']=map_box_to_frame(candidate['fpga_box_128'],view,frame.shape)
# 【完整语句：原第40行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
                    candidate['accepted']=_strong_result(candidate)
# 【完整语句：原第41至46行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
# 【组成：-】减法或负号
                    attempted.append({'camera_frame':seq,'view':view.name,'scale':view.scale,
                                      'prediction':candidate['prediction'],
                                      'locator_source':candidate['locator_source'],
                                      'locator_score':candidate['locator_score'],
                                      'logit_margin':abs(candidate['logit0']-candidate['logit1']),
                                      'accepted':candidate['accepted']})
# 【完整语句：原第47行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：!=】不相等比较
                    if candidate['prediction']!='NONE':
# 【完整语句：原第48行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：-】减法或负号
                        margin=abs(candidate['logit0']-candidate['logit1'])
# 【完整语句：原第49行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：0】不带显式位宽的整数常量
                        if best_rejected is None or margin>best_rejected[0]:
# 【完整语句：原第50行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
                            best_rejected=(margin,candidate)
# 【完整语句：原第51行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
                    if candidate['accepted']:
# 【完整语句：原第52行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
                        result=candidate
# 【完整语句：原第53行】
# 【整体作用】执行这一条Python调用或流程控制语句。
                        break
# 【完整语句：原第54行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
                if result is not None: break
# 【完整语句：原第55行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
            if result is None:
# 【完整语句：原第56行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：1】不带显式位宽的整数常量
# 【组成：if】条件判断
# 【组成：else】条件不成立分支
                result = best_rejected[1] if best_rejected else candidate
# 【完整语句：原第57行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：.】端口名连接或对象成员访问
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：0】不带显式位宽的整数常量
                result.update(prediction='NONE',logit0=0.0,logit1=0.0,core_ms=0.0)
# 【完整语句：原第58至62行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：.】端口名连接或对象成员访问
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：-】减法或负号
# 【组成：*】乘法
# 【组成：1000】不带显式位宽的整数常量
            result.update(camera_frame=seq,frame_quality=frame_quality,
                preprocess_ms=preprocess_ms,total_ms=(time.perf_counter()-request_started)*1000,
                captured_at=captured,localization_engine='FPGA_V12_MULTIVIEW_V11_RTL',
                attempted_frames=attempted,attempt_count=len(attempted),
                scan_load_ms=scan_load_ms,scan_jtag_ms=scan_jtag_ms)
# 【完整语句：原第63行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：.】端口名连接或对象成员访问
            annotated=frame.copy(); crop=None
# 【完整语句：原第64行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：roi_valid】有效标志，表示同一时刻的数据或结果可以被使用
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：False】Python布尔假
            result['roi_valid']=False
# 【完整语句：原第65行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：!=】不相等比较
            if result['prediction']!='NONE':
# 【完整语句：原第66行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：x0】区域左边界坐标
# 【组成：y0】区域上边界坐标
# 【组成：x1】区域右边界坐标
# 【组成：y1】区域下边界坐标
# 【组成：=】阻塞赋值或Python/Tcl赋值
                x0,y0,x1,y1=result['fpga_box_128']
# 【完整语句：原第67行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：x0】区域左边界坐标
# 【组成：y0】区域上边界坐标
# 【组成：x1】区域右边界坐标
# 【组成：y1】区域下边界坐标
                result['points']=[[x0,y0],[x1,y0],[x1,y1],[x0,y1]]
# 【完整语句：原第68行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
# 【组成：x0】区域左边界坐标
# 【组成：y0】区域上边界坐标
# 【组成：x1】区域右边界坐标
# 【组成：y1】区域下边界坐标
# 【组成：0】不带显式位宽的整数常量
# 【组成：220】不带显式位宽的整数常量
# 【组成：2】不带显式位宽的整数常量
                cv2.rectangle(annotated,(x0,y0),(x1,y1),(0,220,0),2)
# 【完整语句：原第69行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：y0】区域上边界坐标
# 【组成：y1】区域下边界坐标
# 【组成：+】加法
# 【组成：1】不带显式位宽的整数常量
# 【组成：x0】区域左边界坐标
# 【组成：x1】区域右边界坐标
# 【组成：.】端口名连接或对象成员访问
                crop=frame[y0:y1+1,x0:x1+1].copy()
# 【完整语句：原第70行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：.】端口名连接或对象成员访问
# 【组成：==】相等比较
# 【组成：0】不带显式位宽的整数常量
# 【组成：Invalid】有效标志，表示同一时刻的数据或结果可以被使用
                if crop.size==0: raise RuntimeError('Invalid FPGA ROI coordinates')
# 【完整语句：原第71行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：roi_valid】有效标志，表示同一时刻的数据或结果可以被使用
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：True】Python布尔真
                result['roi_valid']=True
# 【完整语句：原第72行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
            replies.put(('preview',annotated))
# 【完整语句：原第73行】
# 【整体作用】执行这一条Python调用或流程控制语句。
            save(session,result,frame,crop)
# 【完整语句：原第74行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
            replies.put(('result',(result,crop)))
# 【完整语句：原第75行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
# 【组成：done】一次任务完成脉冲或标志
            replies.put(('scan','done'))
# 【完整语句：原第76行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：as】给导入对象起别名
    except Exception as exc:
# 【完整语句：原第77行】
# 【整体作用】判断条件，条件成立时执行其缩进代码。
# 【为什么在这里这样写】运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。
# 【组成：if】条件判断
# 【组成：.】端口名连接或对象成员访问
        if not stopped.is_set():
# 【完整语句：原第78行】
# 【整体作用】计算右侧Python对象或函数结果，并保存到左侧变量。
# 【组成：/】除法
# 【组成：.】端口名连接或对象成员访问
# 【组成：=】阻塞赋值或Python/Tcl赋值
# 【组成：-】减法或负号
# 【组成：8】不带显式位宽的整数常量
            (session/'python_error.txt').write_text(traceback.format_exc(),encoding='utf-8')
# 【完整语句：原第79行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
            replies.put(('error',str(exc)))
# 【完整语句：原第80行】
# 【整体作用】执行这一条Python调用或流程控制语句。
# 【组成：.】端口名连接或对象成员访问
    finally: link.close()
