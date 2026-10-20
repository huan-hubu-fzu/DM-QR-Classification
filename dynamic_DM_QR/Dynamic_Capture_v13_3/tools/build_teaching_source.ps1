param(
    [string]$RuntimeRoot=(Join-Path $PSScriptRoot '..\runtime_source'),
    [string]$TeachingRoot=(Join-Path $PSScriptRoot '..\teaching_source')
)
$ErrorActionPreference='Stop'
$RuntimeRoot=[IO.Path]::GetFullPath($RuntimeRoot)
$TeachingRoot=[IO.Path]::GetFullPath($TeachingRoot)
$extensions=@('.sv','.v','.py','.tcl','.bat','.xdc')

# Curated engineering context. These descriptions explain why each important
# hardware file exists and how it participates in the complete data path.
$fileContext=@{
 'hardware/rtl/locator/qr_run_match.sv'=@('判断五段黑白条纹是否接近QR定位符的1:1:3:1:1比例。','上游qr_finder_locator统计连续条纹长度并调用本模块。','match返回qr_finder_locator，作为QR候选点证据。','纯组合比较器和加法器；没有时钟、RAM和状态。')
 'hardware/rtl/locator/candidate_selector.sv'=@('把纹理、DM边框和QR定位符三条检测路径的结果合并为一个候选框。','三个定位模块在同一帧结束后提供valid、坐标和score。','选中的框送到顶层裁剪逻辑，决定CNN最终看到哪块图像。','组合比较与多路选择器；没有图像存储。')
 'hardware/rtl/locator/texture_components.sv'=@('在网格掩码中寻找连通的高纹理区域并计算外接框。','matrix_candidate_locator先把每个网格是否活跃写成mask。','输出候选框和分数给matrix_candidate_locator。','状态机逐格搜索，牺牲周期换取较少的并行逻辑。')
 'hardware/rtl/locator/matrix_candidate_locator.sv'=@('把逐像素灰度流压缩为网格纹理特征，用黑白变化频繁程度寻找二维码候选区域。','顶层按光栅顺序送入x、y、gray、pixel_valid。','网格mask交给texture_components，最终候选送到多尺度包装模块。','使用上一行像素缓存、网格计数器和少量寄存器阵列。')
 'hardware/rtl/locator/multiscale_matrix_locator.sv'=@('同时运行8像素网格和4像素网格定位器，让大码和小码都能产生候选。','同一份像素流同时广播到两个matrix_candidate_locator实例。','比较两路结果后输出较合适的纹理候选框。','展示一个控制流驱动多个并行数据通路的模块例化方式。')
 'hardware/rtl/locator/dm_l_finder.sv'=@('根据Data Matrix常见的实线L形边界和另一侧跳变特征生成DM候选框。','顶层逐像素发送完整灰度帧。','候选坐标、分数和完成信号送入candidate_selector与顶层。','流式计数和边界统计，不执行神经网络。')
 'hardware/rtl/locator/qr_finder_locator.sv'=@('根据QR角点定位符的1:1:3:1:1黑白比例寻找QR候选框。','顶层先把一帧128x128灰度像素写入本模块帧RAM。','扫描完成后把QR候选框和score送给candidate_selector。','包含一帧BRAM、同步读延迟状态机和qr_run_match组合模块。')
 'hardware/rtl/tiny_barcode_mk7325fa_jtag_top.sv'=@('这是整块FPGA设计的最高层，负责把板级引脚、Xilinx IP、共享RAM、定位器和CNN核心连接成完整系统。','板上200MHz差分时钟和电脑JTAG请求从这里进入；Python把图像写到地址0x0000开始的共享RAM。','它把像素送入定位器和CNN，再把类别、logit、定位框、周期数写回寄存器供电脑读取。','包含MMCM、复位同步、AXI互连、双口BRAM、模块例化和总控制状态机。')
 'hardware/rtl/tiny_barcode_int8_bnn_core.sv'=@('实现完整INT8+BNN分类网络，是被顶层通过start/busy/done控制的计算核心。','顶层使用input_we、input_addr、input_wdata逐像素装载128x128输入，然后给出start脉冲。','输出DM/QR类别、两个定点logit和每层周期计数。','使用激活BRAM、权重ROM、INT8乘加、XNOR-popcount、定点量化和单状态机调度。')
 'hardware/tb/tb_compare_v19_v20_layers.sv'=@('验证当前CNN核心各层结果与黄金RTL一致。','testbench产生时钟复位、装载相同输入并同时启动两个核心。','逐层比较探针、logit和分类结果，发现差异立即报错。','仅用于仿真，不会综合到FPGA。')
 'hardware/tb/tb_qr_finder_locator.sv'=@('给QR定位模块提供人工构造的像素帧，验证能够检测标准定位图案并拒绝干扰。','testbench自己产生时钟、复位、坐标和灰度像素流。','读取candidate_valid和坐标并自动判断PASS/FAIL。','仅用于仿真。')
 'hardware/tb/tb_dm_l_finder.sv'=@('验证DM专用L形边界检测模块。','构造带DM边界特征的灰度像素流。','检查候选有效、坐标和完成握手。','仅用于仿真。')
 'hardware/tb/tb_texture_components.sv'=@('验证纹理连通区域搜索状态机。','testbench直接写入人工网格mask并发出start。','检查done、外接框和score是否与预期一致。','学习时钟、复位、DUT例化、激励task和自动PASS/FAIL；不综合。')
 'hardware/tb/tb_matrix_candidate_locator.sv'=@('验证单尺度像素流定位器。','testbench按x/y光栅顺序生成灰度像素。','检查帧完成后的纹理候选框。','展示二维图像如何转换为逐拍valid+x+y+gray接口；不综合。')
 'hardware/tb/tb_multiscale_matrix_locator.sv'=@('验证两种网格尺度并行运行及结果合并。','同一像素流同时驱动两个内部定位器。','检查最终选中候选的valid、score和坐标。','用于理解硬件并行例化与多路结果仲裁；不综合。')
 'hardware/tb/tiny_barcode_v19_golden_core.sv'=@('保留优化前的参考CNN数据路径，作为位精确黄金标准。','与当前核装载同一图像和同一批权重。','中间层探针和logit被比对testbench读取。','仅作为仿真参考，不会被顶层例化到最终bitstream。')
 'hardware/scripts/build_fpga.tcl'=@('自动创建Vivado工程、加入RTL和约束、生成IP、综合、布局布线并导出bitstream。','由hardware/RUN_ALL_SIM_VIVADO_FPGA.bat调用。','输出报告、Vivado工程和下载文件到build与results。','这是工具控制脚本，不生成模型计算逻辑。')
 'hardware/scripts/verify_sim.bat'=@('按固定顺序编译并运行定位器与CNN的所有RTL仿真。','由完整流程BAT调用。','任何testbench失败都会返回非零错误码并停止后续实现。','它组织仿真命令，本身不成为FPGA电路。')
 'camera/fpga/transport.py'=@('管理电脑与FPGA之间的JTAG服务进程和请求/响应文件。','上层pipeline_fpga提交预处理图像和启动请求。','从Tcl服务取得类别、logit、周期和定位结果。','运行在电脑CPU上，不属于FPGA逻辑。')
 'camera/runtime/pipeline_fpga.py'=@('组织一帧摄像头图像从候选视图、FPGA推理到结果保存的完整软件流程。','main.py不断提供摄像头帧。','调用transport与FPGA交互，再把结构化结果交给界面和存储模块。','运行在电脑CPU上，用于当前JTAG演示。')
}

$functionWhy=@{
 'crc32_byte'='逐字节更新输入CRC，用来证明电脑发送的数据与CNN实际收到的数据完全一致；它是传输排错工具。'
 'gray_to_i8'='把0到255的无符号灰度值转换为CNN训练时使用的-128到127有符号INT8输入。'
 'selected_gray_byte'='一个32位RAM字包含4个灰度像素；该函数根据lane选择其中正确的8位。'
 'enhance_gray'='根据区域平均亮度做简单对比度增强，让清晰但偏暗的候选仍能进入分类器。'
 'popcount64'='统计64位XNOR结果中1的数量；这是BNN一次并行处理64个通道的核心运算。'
 'round_shift_right_i64'='对64位定点数进行带舍入的右移，避免直接截断带来系统性量化误差。'
 'requant_u8'='把宽位累加结果乘缩放系数、加偏置、右移并饱和到0至255，形成下一层UINT8激活。'
 'requant_s8_from_u8'='把UINT8中间值重新量化并饱和到-128至127的INT8范围。'
 'quantize_head_sum_u8'='把池化求和结果转换为Head后续计算使用的8位特征。'
 'fc_logit_q20'='把全连接累加值变换为Q20格式logit，并处理32位上下界饱和。'
 'launch_conv'='集中初始化一层INT8卷积所需的层号、坐标、通道计数器和累加器，避免状态机重复代码。'
 'launch_bnn'='集中初始化一层BNN卷积的计数器和累加器。'
 'advance_conv_request'='按照输入通道、卷积核x/y顺序推进下一次INT8卷积读请求。'
 'advance_bnn_request'='按照64位通道字和3x3卷积核顺序推进下一次BNN读请求。'
 'abs_i'='计算整数绝对值，使DM边界比较只关心差值大小而不关心正负方向。'
}

function Prefix([string]$ext) {
    if($ext -in @('.sv','.v')){return '//'}
    if($ext -eq '.bat'){return 'REM'}
    return '#'
}

function Overall([string]$ext,[string]$statement) {
    $s=($statement -replace '\s+',' ').Trim()
    if($ext -in @('.sv','.v')) {
        if($s -match '^`timescale'){return '规定仿真的时间单位与计算精度，不会生成实际电路。'}
        if($s -match '^module\s+([A-Za-z_]\w*)'){return "定义硬件模块 $($Matches[1])，并一次列出这个模块与外界连接的全部端口。"}
        if($s -match '^endmodule'){return '结束当前硬件模块。'}
        if($s -match '^typedef\s+enum'){return '定义状态机使用的枚举类型，并列出所有合法状态名称。'}
        if($s -match '^function\s+'){return '定义一个可重复调用的组合计算函数；输入参数进入函数，函数名承接返回值。'}
        if($s -match '^task\s+'){return '定义一个可重复调用的过程任务，用来集中书写一组寄存器控制操作。'}
        if($s -match '^always_ff'){return '定义时钟驱动的时序过程；寄存器只在指定时钟边沿更新。'}
        if($s -match '^always_comb'){return '定义组合过程；输出由当前输入直接计算，过程本身不保存跨时钟状态。'}
        if($s -match '^assign\s+'){return '使用连续赋值建立一条始终有效的组合连接。'}
        if($s -match '^[A-Za-z_]\w*\s*#\s*\('){return '例化一个带参数的子模块：先设置参数，再把父模块信号连接到子模块端口。'}
        if($s -match '^if\s*\('){return '判断完整条件表达式，条件为1时执行后面的分支。'}
        if($s -match '^else\s+if'){return '前一分支未执行时，继续判断这一组条件。'}
        if($s -match '^case\s*\('){return '根据一个选择信号进入多个互斥分支中的一个。'}
        if($s -match '^for\s*\('){return '按固定规则重复执行语句；综合工具根据上下文展开硬件或生成迭代控制。'}
        if($s -match '^input\s+'){return '声明一个或一组输入端口；这些信号由模块外部驱动。'}
        if($s -match '^output\s+'){return '声明一个或一组输出端口；这些信号由当前模块产生。'}
        if($s -match '^(logic|wire|integer|int)\s+'){return '声明后续逻辑需要使用的内部信号、总线、数组或整数变量。'}
        if($s -match '^(localparam|parameter)\s+'){return '声明固定配置值；位宽、图像尺寸、地址或阈值由这些常量表达。'}
        if($s -match '^[A-Za-z_]\w*(\[[^]]+\])?\s*=\s*[^=]'){return '计算完整的右侧表达式，并用阻塞赋值把结果交给左侧信号。'}
        if($s -match '^[A-Za-z_]\w*(\[[^]]+\])?\s*<=\s*[^=]'){return '计算右侧表达式，并用非阻塞赋值安排左侧寄存器在本时钟拍末更新。'}
        return '完成这一条SystemVerilog声明、控制结构、表达式或模块连接。'
    }
    if($ext -eq '.py') {
        if($s -match '^(from|import)\s+'){return '导入本文件后续代码使用的Python模块、类或函数。'}
        if($s -match '^class\s+'){return '定义一个Python类，把一组相关数据和操作组织成对象。'}
        if($s -match '^def\s+([A-Za-z_]\w*)'){return "定义Python函数 $($Matches[1])，括号中列出调用参数，缩进部分是函数主体。"}
        if($s -match '^return\b'){return '结束当前函数，并把计算结果返回给调用者。'}
        if($s -match '^if\s+'){return '判断条件，条件成立时执行其缩进代码。'}
        if($s -match '^for\s+'){return '遍历一个序列，对每个元素执行相同处理。'}
        if($s -match '^with\s+'){return '在受管理的上下文中使用文件或外部资源，结束后自动释放。'}
        if($s -match '='){return '计算右侧Python对象或函数结果，并保存到左侧变量。'}
        return '执行这一条Python调用或流程控制语句。'
    }
    if($ext -eq '.bat') {
        if($s -match '^@echo off'){return '关闭批处理命令回显，使窗口主要显示流程信息。'}
        if($s -match '^setlocal'){return '建立局部环境变量作用域，脚本结束时自动恢复。'}
        if($s -match '^set\s+'){return '定义或修改本批处理使用的环境变量。'}
        if($s -match '^cd\s+'){return '切换工作目录，使后续相对路径指向正确工程。'}
        if($s -match '^call\s+'){return '调用另一个批处理或程序，并在其结束后继续执行。'}
        if($s -match '^if\s+'){return '检查文件、变量或错误码，并据此选择流程。'}
        return '执行这一条Windows批处理流程命令。'
    }
    if($s -match '^set\s+'){return '给Tcl变量赋值，后续使用美元符号读取。'}
    if($s -match '^create_project'){return '创建Vivado工程，并指定工程位置和目标器件。'}
    if($s -match '^(add_files|read_verilog)'){return '把指定RTL源码加入Vivado设计。'}
    if($s -match '^(read_xdc|set_property|create_clock)'){return '读取或设置引脚、电气标准、时钟与时序约束。'}
    if($s -match '^(launch_runs|wait_on_run)'){return '启动或等待Vivado综合、实现任务。'}
    return '执行这一条Tcl、XDC或Vivado控制命令。'
}

# Unlike Overall (which explains syntax), this function explains the engineering
# reason for using the statement at its exact location.  The file key is set by
# the generation loop, so the same keyword receives a different explanation in
# a locator, CNN core, testbench, Vivado script, or PC program.
function Why-Here([string]$ext,[string]$statement) {
    $s=($statement -replace '\s+',' ').Trim()
    $k=$script:CurrentFileKey
    if($ext -in @('.sv','.v')) {
        if($k -like '*qr_run_match.sv' -and $s -match '^total\s*=') {return 'QR可能离镜头远近不同，不能用固定像素宽度判断；先求五段总宽度，后面才能用各段占总宽度的相对比例完成尺度无关匹配。每个9位段长前补0扩成12位，是为防止五项相加时溢出。'}
        if($k -like '*qr_run_match.sv' -and $s -match '^match\s*=') {return '这里不要求精硤的1:1:3:1:1，而给每段留容差，因为摄像头的模糊、倾斜和采样会使条纹宽度偏离理论值；所有条件同时成立才输出QR证据。'}
        if($s -match '^`timescale') { return '仿真器必须知道#延时的尺度；它只影响仿真，不影响FPGA实际时钟。' }
        if($s -match '^module\s+') {
            if($fileContext.ContainsKey($k)){return "这是该文件对外的硬件边界：$($fileContext[$k][0])"}
            if($k -match '/tb/') {return '把被测模块、时钟/复位激励和自动检查包装成一个可直接运行的仿真顶层。'}
            return '把本文件的内部电路封装起来，让上层只通过端口与它交互。'
        }
        if($s -match '^always_comb') {
            switch -Wildcard ($k) {
              '*qr_run_match.sv' {return 'r0～r4任意一段改变都必须立即更新total和match；这里不保存历史，所以用组合逻辑而不是带时钟的always_ff。'}
              '*candidate_selector.sv' {return '三条定位路径的valid/score/坐标变化后，选中框应立即跟随；不需要再增加一拍延时和寄存器。'}
              '*tiny_barcode_int8_bnn_core.sv' {return '根据当前层号、通道号和坐标即时生成RAM地址或运算选择信号，不在此处额外保存状态。'}
              default {return '这些输出是当前输入的直接函数，需要随输入同步变化，不应该记住上一拍。'}
            }
        }
        if($s -match '^always_ff') {
            switch -Wildcard ($k) {
              '*texture_components.sv' {return '连通区域搜索要跨越多个时钟周期依次访问网格，因此必须用寄存器保存当前状态、索引和边界。'}
              '*qr_finder_locator.sv' {return 'QR扫描需要记住上一个像素、当前黑白段长度和帧RAM读取阶段，这些都是跨时钟状态。'}
              '*tiny_barcode_int8_bnn_core.sv' {return 'CNN计算需要在多拍中累加并推进层/坐标/通道计数器，所以必须由时钟驱动寄存器。'}
              '*tiny_barcode_mk7325fa_jtag_top.sv' {return '顶层要跨多拍保存AXI交易、扫描、裁剪、CNN等待和结果回写进度，因此使用同步状态机。'}
              default {return '这里的数值要在时钟之间保留，所以需要触发器/寄存器，不能只用组合逻辑。'}
            }
        }
        if($s -match '^(logic|wire|integer|int)\s+') {return '后续数据路径或状态机需要一个有明确位宽的载体传递或保存该数值；位宽也直接决定资源和溢出范围。'}
        if($s -match '^(localparam|parameter)\s+') {return '把会同时影响位宽、地址或循环边界的固定值只定义一次，避免修改一处却遗漏其他逻辑。'}
        if($s -match '^assign\s+') {return '此连线需要始终成立，不需要启动条件和时钟；综合后是导线或组合逻辑。'}
        if($s -match '^if\s*\(') {return '只在该硬件条件为1时才允许后续操作，用来防止无效像素、未就绪RAM数据或错误状态被消费。'}
        if($s -match '^case\s*\(') {return '当前状态/层号只能选择一条处理路径，case将其综合成译码和多路选择逻辑。'}
        if($s -match '^for\s*\(') {return '需要对固定数量的位、通道或数组元素执行同一规则；边界必须明确，才能让综合工具展开或实现循环。'}
        if($s -match '^[A-Za-z_]\w*(\[[^]]+\])?\s*=') {return '这是当前组合计算的中间/输出结果，需要在本次过程执行时立即供后续语句使用。'}
        if($s -match '^[A-Za-z_]\w*(\[[^]]+\])?\s*<=') {return '该值属于下一时钟拍的状态；用非阻塞赋值可保证同一拍内各寄存器仍读到旧值，符合真实触发器行为。'}
    }
    if($ext -eq '.py') {
        if($s -match '^(from|import)\s+') {return '复用已分层的公共功能，避免在本文件再写一份相同实现。'}
        if($s -match '^def\s+') {return '把一项独立职责封装成可测试、可复用的接口，让主流程只表达调度顺序。'}
        if($s -match '^if\s+') {return '运行时只在当前条件成立时执行该分支，用于拦截错误、无效帧或未就绪硬件。'}
        if($s -match '^return\b') {return '调用者需要拿到这一层处理后的结果，继续传给下一个模块。'}
    }
    if($ext -eq '.bat') {return '把开发环境、工作目录和子脚本调用固定下来，让用户不需要每次手工输入长命令。'}
    if($ext -in @('.tcl','.xdc')) {return '这条语句用来把RTL之外的Vivado工程、器件、引脚或时序要求显式告诉工具。'}
    return $null
}

function TokenMeaning([string]$token,[string]$ext,[string]$statement) {
    if($token -eq '<=') {
        if(($statement -replace '\s+',' ').Trim() -match '^[A-Za-z_]\w*(\[[^]]+\])?\s*<=\s*[^=]') {
            return '非阻塞赋值：时序寄存器在当前时钟拍末更新'
        }
        return '小于等于比较：左侧数值不大于右侧时结果为1'
    }
    if($token -eq '/' -and $statement -match '^\s*`timescale') { return '分隔仿真时间单位与仿真精度' }
    $map=@{
      'module'='定义模块的关键字'; 'endmodule'='结束模块的关键字'; 'input'='输入方向'; 'output'='输出方向';
      'inout'='双向端口方向'; 'logic'='SystemVerilog逻辑类型'; 'wire'='由其他逻辑持续驱动的连线类型';
      'signed'='按有符号二进制解释'; 'unsigned'='按无符号数解释'; 'parameter'='例化时可覆盖的参数';
      'localparam'='模块内部不可覆盖常量'; 'integer'='整数变量类型'; 'int'='32位整数类型';
      'always_ff'='时序逻辑过程'; 'always_comb'='组合逻辑过程'; 'posedge'='时钟上升沿'; 'negedge'='时钟下降沿';
      'begin'='多语句代码块开始'; 'end'='代码块结束'; 'if'='条件判断'; 'else'='条件不成立分支';
      'case'='多分支选择'; 'endcase'='多分支结束'; 'default'='没有其他分支匹配时采用'; 'for'='固定规则循环';
      'function'='有返回值的可复用计算'; 'endfunction'='函数结束'; 'task'='可复用过程'; 'endtask'='任务结束';
      'assign'='连续组合赋值'; 'return'='Python函数返回结果'; 'def'='Python函数定义'; 'class'='Python类定义';
      'import'='导入Python模块'; 'from'='指定Python导入来源'; 'as'='给导入对象起别名'; 'True'='Python布尔真'; 'False'='Python布尔假';
      'set'='Tcl或批处理中的变量设置命令'; 'clk'='时钟信号，规定同步电路更新时刻'; 'rst_n'='低电平有效复位信号';
      'start'='启动请求信号'; 'busy'='模块正在工作标志'; 'done'='一次任务完成脉冲或标志'; 'valid'='当前数据有效';
      'ready'='接收方已经准备好'; 'addr'='存储器或寄存器地址'; 'data'='承载信息的数据总线'; 'we'='write enable，写使能';
      'state'='状态机当前状态'; 'score'='候选结果评分'; 'gray'='灰度像素值'; 'x0'='区域左边界坐标'; 'y0'='区域上边界坐标';
      'x1'='区域右边界坐标'; 'y1'='区域下边界坐标'; 'r0'='五段黑白条纹中的第一段长度';
      'r1'='五段黑白条纹中的第二段长度'; 'r2'='五段黑白条纹的中间宽段长度'; 'r3'='五段黑白条纹中的第四段长度';
      'r4'='五段黑白条纹中的第五段长度'; 'match'='比例是否满足要求的1位判断结果'; 'total'='五段条纹长度相加得到的总长度';
      'timescale'='SystemVerilog仿真时间尺度编译指令'; 'ns'='nanosecond，纳秒'; 'ps'='picosecond，皮秒'
      'sysclk_p'='开发板200MHz差分系统时钟的正端输入'; 'sysclk_n'='开发板200MHz差分系统时钟的负端输入';
      'key1_n'='开发板按键输入，低电平表示按下；当前版本仅保留引脚兼容，没有参与控制';
      'led1'='板载指示灯1，显示MMCM是否锁定、内部时钟是否稳定';
      'led2'='板载指示灯2，显示总控制状态机是否处于任务处理阶段';
      'led3'='板载指示灯3，有有效结果且类别为0时点亮'; 'led4'='板载指示灯4，有有效结果且类别为1时点亮';
      'core_start'='顶层发给CNN核心的单拍启动脉冲'; 'core_busy'='CNN核心正在推理的状态'; 'core_done'='CNN核心完成一次推理的完成信号';
      'pixel_valid'='当前坐标和灰度像素有效，定位模块只在它为1时消费像素';
      'frame_start'='一帧第一个有效像素的边界标志'; 'frame_end'='一帧最后一个有效像素的边界标志'
    }
    if($map.ContainsKey($token)){return $map[$token]}
    if($token -match "^(\d+)'([sS]?)([bBdDhH])([0-9a-fA-F_xXzZ]+)$") {
        $base=@{'b'='二进制';'d'='十进制';'h'='十六进制'}[$Matches[3].ToLower()]
        $sign=if($Matches[2]){'有符号'}else{'无符号'}
        return "$($Matches[1])位$sign$base常量，数值部分为$($Matches[4])"
    }
    if($token -match '^\d+$'){return '不带显式位宽的整数常量'}
    if($token -match '^\[(\d+):(\d+)\]$'){return "位范围声明：最高位$($Matches[1])，最低位$($Matches[2])，总位宽为$([int]$Matches[1]-[int]$Matches[2]+1)位"}
    if($token -match '^[A-Za-z_]\w*$') {
        if($statement -match "\bmodule\s+$([regex]::Escape($token))\b"){return '当前定义的模块名称'}
        if($statement -match "\b(function|task|def|class)\b[^;\n]*\b$([regex]::Escape($token))\b"){return '当前定义的函数、任务或类名称'}
        if($token -match 'addr'){return '工程地址信号或地址变量，用来选择存储位置或寄存器'}
        if($token -match '(^|_)we($|_)'){return '写使能信号，置1时允许把数据写入存储器'}
        if($token -match 'valid'){return '有效标志，表示同一时刻的数据或结果可以被使用'}
        if($token -match 'ready'){return '就绪标志，表示接收端当前能够接收数据'}
        if($token -match 'data|wdata|rdata'){return '工程数据总线或数据变量'}
        if($token -match 'clk|clock'){return '时钟相关信号或参数'}
        if($token -match 'rst|reset'){return '复位相关信号或参数'}
        return $null
    }
    $ops=@{'>='='大于等于比较';'=='='相等比较';'!='='不相等比较';
      '&&'='逻辑与';'||'='逻辑或';'!'='逻辑非';'&'='按位与或归约与';'|'='按位或或归约或';'^'='按位异或';
      '+'='加法';'-'='减法或负号';'*'='乘法';'/'='除法';'%'='取余';'<<'='左移';'>>'='右移';
      '='='阻塞赋值或Python/Tcl赋值';'#'='参数覆盖标记或延时标记';'@'='事件控制标记';'.'='端口名连接或对象成员访问'}
    if($ops.ContainsKey($token)){return $ops[$token]}
    return '构成这条语句的语法符号'
}

function Tokens([string]$statement) {
    $pattern="\[[0-9]+:[0-9]+\]|\d+'[sS]?[bBdDhH][0-9a-fA-F_xXzZ]+|\b\d+\b|always_ff|always_comb|endmodule|endfunction|endtask|endcase|localparam|parameter|[A-Za-z_]\w*|<=|>=|==|!=|&&|\|\||<<|>>|[=+\-*/%&|^!#@.]"
    $seen=@{}; $result=[Collections.Generic.List[string]]::new()
    foreach($m in [regex]::Matches($statement,$pattern)) {
        $t=$m.Value
        if(!$seen.ContainsKey($t)){ $seen[$t]=$true; $result.Add($t) }
    }
    return $result
}

function Is-OriginalComment([string]$ext,[string]$trim) {
    if($ext -in @('.sv','.v')){return $trim.StartsWith('//')}
    if($ext -eq '.bat'){return $trim -match '^(REM\b|::)'}
    return $trim.StartsWith('#')
}

function Statement-Complete([string]$ext,[string]$text,[int]$paren,[int]$brace,[string]$last) {
    $t=$last.Trim()
    if($ext -in @('.sv','.v')) {
        if($t -match '^`'){return $true}
        if($paren -gt 0 -or $brace -gt 0){return $false}
        if($t -match '(;|\bbegin|\bend|\bendcase|\bendmodule|\bendfunction|\bendtask)$'){return $true}
        if($t -match '^\w+\s*:\s*$'){return $true}
        return $false
    }
    if($ext -eq '.py') { return ($paren -le 0 -and $brace -le 0 -and !$t.EndsWith('\')) }
    if($ext -in @('.tcl','.xdc')) { return ($paren -le 0 -and $brace -le 0 -and !$t.EndsWith('\')) }
    return $true
}

function Emit-Statement($out,[string]$prefix,[string]$ext,[int]$start,[int]$finish,$buffer) {
    $statement=($buffer -join "`n")
    $range=if($start -eq $finish){"原第${start}行"}else{"原第${start}至${finish}行"}
    $out.Add("$prefix 【完整语句：$range】")
    $out.Add("$prefix 【整体作用】$(Overall $ext $statement)")
    $why=Why-Here $ext $statement
    if($null -ne $why -and $why -ne ''){$out.Add("$prefix 【为什么在这里这样写】$why")}
    if($statement -match '\b(function|task)\s+(automatic\s+)?([^\s(]+\s+)?([A-Za-z_]\w*)\s*\(') {
        $functionName=$Matches[4]
        if($functionWhy.ContainsKey($functionName)) {
            $out.Add("$prefix 【为什么需要它】$($functionWhy[$functionName])")
        } else {
            $out.Add("$prefix 【为什么写成函数/任务】这段操作会被调用或重复使用，集中定义能保证所有调用点采用同一套计算与控制规则。")
        }
    }
    $tokenList=Tokens $statement
    foreach($token in $tokenList) {
        $meaning=TokenMeaning $token $ext $statement
        if($null -ne $meaning -and $meaning -ne ''){$out.Add("$prefix 【组成：$token】$meaning")}
    }
    foreach($line in $buffer){$out.Add($line)}
}

if(Test-Path -LiteralPath $TeachingRoot){Remove-Item -LiteralPath $TeachingRoot -Recurse -Force}
New-Item -ItemType Directory -Path $TeachingRoot | Out-Null
$files=Get-ChildItem -LiteralPath $RuntimeRoot -Recurse -File | Where-Object {
  $_.Extension.ToLowerInvariant() -in $extensions -and $_.FullName -notmatch '[\\/](build|results|\.Xil|__pycache__)[\\/]'
}

foreach($file in $files) {
    $ext=$file.Extension.ToLowerInvariant(); $prefix=Prefix $ext
    $relative=[IO.Path]::GetRelativePath($RuntimeRoot,$file.FullName)
    $destination=Join-Path $TeachingRoot $relative
    New-Item -ItemType Directory -Path (Split-Path $destination -Parent) -Force | Out-Null
    $out=[Collections.Generic.List[string]]::new()
    $out.Add("$prefix 【文件对应】runtime_source/$($relative.Replace('\','/'))")
    $key=$relative.Replace('\','/')
    $script:CurrentFileKey=$key
    if($fileContext.ContainsKey($key)) {
        $ctx=$fileContext[$key]
        $out.Add("$prefix 【为什么有这个文件】$($ctx[0])")
        $out.Add("$prefix 【输入从哪里来】$($ctx[1])")
        $out.Add("$prefix 【输出到哪里去】$($ctx[2])")
        $out.Add("$prefix 【会生成或使用什么】$($ctx[3])")
    }
    $buffer=[Collections.Generic.List[string]]::new(); $start=0; $paren=0; $brace=0; $lineNo=0
    foreach($line in Get-Content -LiteralPath $file.FullName) {
        $lineNo++; $trim=$line.Trim()
        if($buffer.Count -eq 0 -and ([string]::IsNullOrWhiteSpace($line) -or (Is-OriginalComment $ext $trim))) {
            $out.Add($line); continue
        }
        if($buffer.Count -eq 0){$start=$lineNo}
        $buffer.Add($line)
        if(!(Is-OriginalComment $ext $trim)) {
            $paren+=([regex]::Matches($line,'\(')).Count-([regex]::Matches($line,'\)')).Count
            $brace+=([regex]::Matches($line,'\{')).Count-([regex]::Matches($line,'\}')).Count
        }
        if(Statement-Complete $ext ($buffer -join "`n") $paren $brace $line) {
            Emit-Statement $out $prefix $ext $start $lineNo $buffer
            $buffer=[Collections.Generic.List[string]]::new(); $paren=0; $brace=0
        }
    }
    if($buffer.Count){Emit-Statement $out $prefix $ext $start $lineNo $buffer}
    [IO.File]::WriteAllLines($destination,$out,[Text.UTF8Encoding]::new($false))
}
Write-Host "Statement-aware teaching files generated: $($files.Count)"
